from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CategoryRule:
    category: str
    transaction_type: str
    keywords: tuple[str, ...]


STORE_RULES: tuple[CategoryRule, ...] = (
    CategoryRule("Продукты", "Еда", ("пятерочка", "пятёрочка", "магнит", "лента", "перекресток", "ашан", "metro", "дикси", "окей")),
    CategoryRule("Аптека", "Здоровье", ("аптека", "36.6", "ригла", "асна")),
    CategoryRule("Кафе", "Еда", ("кафе", "кофейня", "старбакс", "кофикс", "вкусно и точка")),
)

PRODUCT_RULES: tuple[CategoryRule, ...] = (
    CategoryRule("Продукты", "Еда", ("рыба", "горбуша", "мясо", "курица", "хлеб", "молоко", "овощи", "фрукты", "сыр", "колбаса")),
    CategoryRule("Дом", "Дом", ("мыло", "порошок", "шампунь", "бумага", "салфетки", "моющее")),
    CategoryRule("Транспорт", "Транспорт", ("такси", "метро", "проезд", "топливо", "бензин")),
)

DEFAULT_CATEGORY = "Другое"
DEFAULT_TRANSACTION = "Другое"

CATEGORY_ALIASES: dict[str, str] = {
    "продукты": "Продукты",
    "еда": "Продукты",
    "аптека": "Аптека",
    "здоровье": "Аптека",
    "кафе": "Кафе",
    "кофе": "Кафе",
    "транспорт": "Транспорт",
    "дом": "Дом",
    "быт": "Дом",
}


def classify(product: str, store: str | None, custom_categories: dict[str, list[str]] | None = None) -> tuple[str, str]:
    text = f"{product} {store or ''}".lower()

    if custom_categories:
        for category, keywords in custom_categories.items():
            if any(keyword in text for keyword in keywords):
                return category, category

    for rule in STORE_RULES:
        if any(keyword in text for keyword in rule.keywords):
            return rule.category, rule.transaction_type

    for rule in PRODUCT_RULES:
        if any(keyword in text for keyword in rule.keywords):
            return rule.category, rule.transaction_type

    return DEFAULT_CATEGORY, DEFAULT_TRANSACTION
