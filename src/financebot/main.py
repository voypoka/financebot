from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import FSInputFile, Message
from dotenv import load_dotenv

from .config import load_config
from .date_utils import extract_date
from .categories import CATEGORY_ALIASES, PRODUCT_RULES, STORE_RULES, classify
from .custom_categories import add_custom_category, delete_custom_category, load_custom_categories
from .excel_store import ExcelStore
from .llm_parse import build_llm, format_preview, parse_purchases
from .reports import build_daily_summary, build_summary_for_date, build_weekly_summary
from .scheduler import setup_scheduler


@dataclass
class PendingBatch:
    original_text: str
    items: list
    timestamp: datetime


CONFIRM_WORDS = {"да", "согласен", "ок", "окей", "подтверждаю"}
REPORT_TODAY_TRIGGERS = {
    "пришли отчет за сегодня",
    "пришли отчёт за сегодня",
    "отчет за сегодня",
    "отчёт за сегодня",
}
REPORT_WEEK_TRIGGERS = {
    "пришли отчет за неделю",
    "пришли отчёт за неделю",
    "отчет за неделю",
    "отчёт за неделю",
}
REPORT_DATE_PREFIXES = (
    "пришли отчет за",
    "пришли отчёт за",
    "отчет за",
    "отчёт за",
)
DELETE_TRIGGERS = {
    "удали последнюю",
    "удали последнюю покупку",
    "удалить последнюю",
    "удалить последнюю покупку",
    "отмени",
    "отмена",
    "undo",
}

DELETE_VERBS = ("удали", "удалить", "убери", "отмени", "отмена")


def _normalize(text: str) -> str:
    return text.strip().lower()


async def main() -> None:
    load_dotenv()
    config = load_config()
    bot = Bot(token=config.telegram_token)
    dp = Dispatcher()

    store = ExcelStore(config.excel_path)
    llm = build_llm(config.openrouter_api_key, config.base_url, config.model_name)
    custom_categories = load_custom_categories(config.categories_path)

    pending: dict[int, PendingBatch] = {}
    last_saved: dict[int, int] = {}
    last_saved_rows: dict[int, list] = {}

    @dp.message(Command("start"))
    async def cmd_start(message: Message) -> None:
        await message.answer(
            "Привет! Пришлите список покупок текстом, например: 'рыба 200 пятерочка'."
        )

    @dp.message(Command("help"))
    async def cmd_help(message: Message) -> None:
        await message.answer(
            "Доступные возможности:\n"
            "- Ввод покупок: 'продукт цена [магазин]'. Можно несколько позиций: 'пятерочка хлеб 120 суп 230'.\n"
            "- Дата в тексте: 'вчера рыба 200', '31.12.2025 сыр 350', '31 января 2026 хлеб 120'.\n"
            "- Отчеты: 'пришли отчет за сегодня', 'пришли отчет за вчера', 'пришли отчет за 31.12.2025'.\n"
            "- Команды: /report_today, /report_week, /report_date <дата>, /categories, /undo.\n"
            "- Категории: 'добавь категорию Название: слово1, слово2', 'удали категорию Название'.\n"
            "- Удаление: 'удали 2', 'удали хлеб 120', 'удали покупки за вчера', 'удали пятерочка за вчера'."
        )

    async def send_report_with_excel(message: Message, report_text: str) -> None:
        await message.answer(report_text)
        if store.path.exists():
            await message.answer_document(FSInputFile(str(store.path)))

    @dp.message(Command("report_today"))
    async def cmd_report_today(message: Message) -> None:
        now = datetime.now(tz=config.tz)
        report = build_daily_summary(store, now, config.tz)
        await send_report_with_excel(message, f"Дневной отчет:\n{report}")

    @dp.message(Command("report_week"))
    async def cmd_report_week(message: Message) -> None:
        now = datetime.now(tz=config.tz)
        report = build_weekly_summary(store, now, config.tz)
        await send_report_with_excel(message, f"Недельный отчет:\n{report}")

    @dp.message(Command("categories"))
    async def cmd_categories(message: Message) -> None:
        base_categories = sorted({r.category for r in STORE_RULES} | {r.category for r in PRODUCT_RULES})
        base_examples: dict[str, set[str]] = {name: set() for name in base_categories}
        for rule in STORE_RULES:
            base_examples.setdefault(rule.category, set()).update(rule.keywords)
        for rule in PRODUCT_RULES:
            base_examples.setdefault(rule.category, set()).update(rule.keywords)

        custom = sorted(custom_categories.keys())
        lines = ["Категории и примеры:"]
        for name in base_categories:
            examples = sorted(base_examples.get(name, []))[:6]
            example_text = ", ".join(examples) if examples else "—"
            lines.append(f"- {name}: {example_text}")
        if custom:
            lines.append("\nКастомные категории:")
            for name in custom:
                examples = sorted(custom_categories.get(name, []))[:6]
                example_text = ", ".join(examples) if examples else "—"
                lines.append(f"- {name}: {example_text}")
        await message.answer("\n".join(lines))

    @dp.message(Command("report_date"))
    async def cmd_report_date(message: Message) -> None:
        now = datetime.now(tz=config.tz)
        text = message.text or ""
        parsed_date, _, date_found = extract_date(text, config.tz, now)
        if not date_found:
            await message.answer("Укажите дату, например: /report_date 31.12.2025")
            return
        report = build_summary_for_date(store, parsed_date, config.tz)
        await send_report_with_excel(message, f"Отчет за {parsed_date.strftime('%d.%m.%Y')}:\n{report}")

    @dp.message(Command("undo"))
    async def cmd_undo(message: Message) -> None:
        user_id = message.from_user.id if message.from_user else 0
        count = last_saved.get(user_id, 1)
        deleted = store.delete_last(count)
        if deleted and user_id in last_saved_rows:
            last_saved_rows[user_id] = last_saved_rows[user_id][:-deleted]
        if deleted:
            await message.answer(f"Удалил {deleted} последних записей.")
        else:
            await message.answer("Нечего удалять.")

    def _find_stores(text: str) -> set[str]:
        text = text.lower()
        stores: set[str] = set()
        for rule in STORE_RULES:
            for keyword in rule.keywords:
                if keyword in text:
                    stores.add(keyword)
        return stores

    def _find_categories(text: str) -> set[str]:
        text = text.lower()
        categories: set[str] = set()
        for alias, category in CATEGORY_ALIASES.items():
            if alias in text:
                categories.add(category)
        for custom_name in custom_categories.keys():
            if custom_name.lower() in text:
                categories.add(custom_name)
        return categories

    async def handle_delete(message: Message) -> bool:
        user_id = message.from_user.id if message.from_user else 0
        text = message.text or ""
        normalized = _normalize(text)

        if normalized in DELETE_TRIGGERS:
            count = last_saved.get(user_id, 1)
            deleted = store.delete_last(count)
            if deleted and user_id in last_saved_rows:
                last_saved_rows[user_id] = last_saved_rows[user_id][:-deleted]
            if deleted:
                await message.answer(f"Удалил {deleted} последних записей.")
            else:
                await message.answer("Нечего удалять.")
            return True

        if not normalized.startswith(DELETE_VERBS):
            return False

        now = datetime.now(tz=config.tz)
        parsed_date, cleaned_text, date_found = extract_date(text, config.tz, now)
        for verb in DELETE_VERBS:
            cleaned_text = cleaned_text.replace(verb, " ")
        cleaned_text = cleaned_text.replace("покупки", " ").replace("покупку", " ").replace("за", " ")
        cleaned_text = " ".join(cleaned_text.split())

        # 1) Delete by index: "удали 2"
        if cleaned_text.isdigit():
            idx = int(cleaned_text)
            rows = last_saved_rows.get(user_id, [])
            if 1 <= idx <= len(rows):
                target = rows[idx - 1]
                deleted = store.delete_by_rows([target])
                if deleted:
                    rows.pop(idx - 1)
                    last_saved_rows[user_id] = rows
                    await message.answer("Удалил выбранную покупку.")
                else:
                    await message.answer("Не нашел эту покупку в Excel.")
            else:
                await message.answer("Неверный номер покупки.")
            return True

        # 2) Delete by date: "удали покупки за 31.12.2025"
        if cleaned_text == "" and date_found:
            deleted = store.delete_by_date(parsed_date.date())
            await message.answer(f"Удалил {deleted} записей за {parsed_date.strftime('%d.%m.%Y')}.")
            return True

        # 3) Delete by parsed item (product/price/store)
        items = parse_purchases(llm, cleaned_text) if cleaned_text else []
        if items:
            target_date = parsed_date.date() if date_found else None

            def match_item(row):
                if target_date and row.timestamp.date() != target_date:
                    return False
                for item in items:
                    if row.product.lower() == item.product.lower() and float(row.price) == float(item.price):
                        if item.store and row.store and row.store.lower() != item.store.lower():
                            continue
                        return True
                return False

            deleted = store.delete_by_predicate(match_item)
            if deleted:
                await message.answer(f"Удалил {deleted} записей.")
            else:
                await message.answer("Не нашел совпадений для удаления.")
            return True

        # 4) Delete by store/category (optionally with date)
        stores = _find_stores(cleaned_text)
        categories = _find_categories(cleaned_text)
        if stores or categories:
            target_date = parsed_date.date() if date_found else None

            def match_filter(row):
                if target_date and row.timestamp.date() != target_date:
                    return False
                if stores and row.store and row.store.lower() in stores:
                    return True
                if categories and row.category in categories:
                    return True
                return False

            deleted = store.delete_by_predicate(match_filter)
            if deleted:
                await message.answer(f"Удалил {deleted} записей.")
            else:
                await message.answer("Не нашел совпадений для удаления.")
            return True

        await message.answer("Не понял, что именно удалить. Пример: 'удали 2' или 'удали хлеб 120'.")
        return True

    @dp.message(F.text.regexp(r"(?i)^добавь категорию"))
    async def handle_add_category(message: Message) -> None:
        nonlocal custom_categories
        text = message.text or ""
        payload = re.sub(r"(?i)^добавь категорию\\s*", "", text).strip()
        if ":" in payload:
            name_part, keywords_part = payload.split(":", 1)
        else:
            parts = payload.split()
            if not parts:
                await message.answer("Формат: добавь категорию <название>: <слово1>, <слово2>")
                return
            name_part = parts[0]
            keywords_part = " ".join(parts[1:])
        category = name_part.strip()
        keywords = [k.strip() for k in keywords_part.split(",") if k.strip()]
        if not category or not keywords:
            await message.answer("Формат: добавь категорию <название>: <слово1>, <слово2>")
            return
        custom_categories = add_custom_category(config.categories_path, category, keywords)
        await message.answer(f"Категория '{category}' обновлена. Ключевые слова: {', '.join(keywords)}")

    @dp.message(F.text.regexp(r"(?i)^удали категорию"))
    async def handle_delete_category(message: Message) -> None:
        nonlocal custom_categories
        text = message.text or ""
        category = re.sub(r"(?i)^удали категорию\\s*", "", text).strip()
        if not category:
            await message.answer("Формат: удали категорию <название>")
            return
        if category.lower() not in {k.lower() for k in custom_categories.keys()}:
            await message.answer("Такой кастомной категории нет.")
            return
        custom_categories = delete_custom_category(config.categories_path, category)
        await message.answer(f"Категория '{category}' удалена.")

    @dp.message(F.text)
    async def handle_text(message: Message) -> None:
        user_id = message.from_user.id if message.from_user else 0
        text = message.text or ""
        normalized = _normalize(text)

        if await handle_delete(message):
            return

        for prefix in REPORT_DATE_PREFIXES:
            if normalized.startswith(prefix):
                now = datetime.now(tz=config.tz)
                parsed_date, _, date_found = extract_date(text, config.tz, now)
                if date_found:
                    report = build_summary_for_date(store, parsed_date, config.tz)
                    await send_report_with_excel(
                        message, f"Отчет за {parsed_date.strftime('%d.%m.%Y')}:\n{report}"
                    )
                    return
                break

        if normalized in REPORT_TODAY_TRIGGERS:
            now = datetime.now(tz=config.tz)
            report = build_daily_summary(store, now, config.tz)
            await send_report_with_excel(message, f"Дневной отчет:\n{report}")
            return

        if normalized in REPORT_WEEK_TRIGGERS:
            now = datetime.now(tz=config.tz)
            report = build_weekly_summary(store, now, config.tz)
            await send_report_with_excel(message, f"Недельный отчет:\n{report}")
            return

        if user_id in pending and normalized in CONFIRM_WORDS:
            batch = pending.pop(user_id)
            rows = store.append_items(
                batch.items,
                timestamp=batch.timestamp,
                classifier=lambda product, store_name: classify(product, store_name, custom_categories),
            )
            total = sum(r.price for r in rows)
            last_saved[user_id] = len(rows)
            last_saved_rows[user_id] = rows
            await message.answer(f"Сохранил {len(rows)} покупок. Итого: {total:.2f}")
            return

        # If there is a pending batch and user writes anything else, treat it as corrections.
        now = datetime.now(tz=config.tz)
        parsed_date, cleaned_text, date_found = extract_date(text, config.tz, now)
        items = parse_purchases(llm, cleaned_text)
        if not items:
            await message.answer("Не смог распознать покупки. Попробуйте еще раз.")
            return

        pending[user_id] = PendingBatch(original_text=text, items=items, timestamp=parsed_date)
        preview = format_preview(items)
        if date_found and parsed_date.date() != now.date():
            preview = f"Дата: {parsed_date.strftime('%d.%m.%Y')}\n" + preview
        await message.answer(preview)

    scheduler = setup_scheduler(config, bot, store)
    scheduler.start()

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
