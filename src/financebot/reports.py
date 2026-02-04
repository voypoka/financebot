from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .excel_store import ExcelStore


def _format_money(value: float) -> str:
    return f"{value:.2f}"


def build_summary(store: ExcelStore, start: datetime, end: datetime, tz: ZoneInfo) -> str:
    rows = store.read_rows()
    in_range = [r for r in rows if start <= r.timestamp <= end]

    if not in_range:
        return "Нет покупок за выбранный период."

    total = sum(r.price for r in in_range)
    by_category: dict[str, float] = defaultdict(float)
    by_store: dict[str, float] = defaultdict(float)

    for r in in_range:
        by_category[r.category] += r.price
        if r.store:
            by_store[r.store] += r.price

    lines = []
    lines.append(
        f"Период: {start.astimezone(tz).strftime('%d.%m.%Y')} - {end.astimezone(tz).strftime('%d.%m.%Y')}"
    )
    lines.append(f"Итого: {_format_money(total)}")

    lines.append("\nПо категориям:")
    for category, amount in sorted(by_category.items(), key=lambda x: x[1], reverse=True):
        lines.append(f"- {category}: {_format_money(amount)}")

    if by_store:
        lines.append("\nПо магазинам:")
        for store_name, amount in sorted(by_store.items(), key=lambda x: x[1], reverse=True):
            lines.append(f"- {store_name}: {_format_money(amount)}")

    return "\n".join(lines)


def build_daily_summary(store: ExcelStore, now: datetime, tz: ZoneInfo) -> str:
    start = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    end = now.astimezone(tz).replace(hour=23, minute=59, second=59, microsecond=0)
    return build_summary(store, start, end, tz)


def build_weekly_summary(store: ExcelStore, now: datetime, tz: ZoneInfo) -> str:
    end = now.astimezone(tz).replace(hour=23, minute=59, second=59, microsecond=0)
    start = end - timedelta(days=6)
    return build_summary(store, start, end, tz)


def build_summary_for_date(store: ExcelStore, target: datetime, tz: ZoneInfo) -> str:
    start = target.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    end = target.astimezone(tz).replace(hour=23, minute=59, second=59, microsecond=0)
    return build_summary(store, start, end, tz)
