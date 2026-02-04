from __future__ import annotations

import json
import re
from typing import Iterable

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, ValidationError

from .models import PurchaseItem


class PurchaseItemModel(BaseModel):
    product: str = Field(..., description="Product name")
    price: float = Field(..., description="Price as number")
    store: str | None = Field(default=None, description="Store name, if present")


class PurchaseListModel(BaseModel):
    items: list[PurchaseItemModel]


SYSTEM_PROMPT = """
You extract purchases from Russian text.
Return only JSON that matches the schema.
Rules:
- A purchase always has a product and a price.
- Store is optional. If missing, set null.
- If multiple items in one message, return multiple objects.
- Prices are numbers (no currency symbols).
- Product should be the item name without price or store tokens.
""".strip()


def build_llm(api_key: str, base_url: str, model_name: str) -> ChatOpenAI:
    return ChatOpenAI(
        base_url=base_url,
        api_key=api_key,
        model=model_name,
        temperature=0.3,
    )


def _fallback_parse(text: str) -> list[PurchaseItem]:
    items: list[PurchaseItem] = []
    # Simple heuristic: split by comma or newline, then parse "<store?> <product> <price>"
    chunks = re.split(r"[\n,;]+", text)
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue
        match = re.search(r"(?P<price>\d+[\.,]?\d*)", chunk)
        if not match:
            continue
        price = float(match.group("price").replace(",", "."))
        before = chunk[: match.start()].strip()
        after = chunk[match.end() :].strip()
        # Assume store might be either first or last token if contains letters
        store = None
        product = before
        if after:
            # If extra tokens after price, they might be store
            store = after
        if not product and store:
            product = store
            store = None
        if product:
            items.append(PurchaseItem(product=product, price=price, store=store))
    return items


def parse_purchases(llm: ChatOpenAI, text: str) -> list[PurchaseItem]:
    # Try structured output first
    try:
        structured_llm = llm.with_structured_output(PurchaseListModel)
        result = structured_llm.invoke(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ]
        )
        if isinstance(result, PurchaseListModel):
            return [PurchaseItem(**item.model_dump()) for item in result.items]
        if isinstance(result, dict) and "items" in result:
            return [PurchaseItem(**item) for item in result["items"]]
    except Exception:
        pass

    # Try parsing raw JSON if model returned string
    try:
        raw = llm.invoke(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ]
        )
        parsed = json.loads(raw.content)
        model = PurchaseListModel.model_validate(parsed)
        return [PurchaseItem(**item.model_dump()) for item in model.items]
    except (json.JSONDecodeError, ValidationError, AttributeError):
        return _fallback_parse(text)


def format_preview(items: Iterable[PurchaseItem]) -> str:
    lines = ["Вот что я собираюсь внести в Excel:"]
    total = 0.0
    for idx, item in enumerate(items, start=1):
        store = f" ({item.store})" if item.store else ""
        lines.append(f"{idx}. {item.product} — {item.price:.2f}{store}")
        total += item.price
    lines.append(f"Итого: {total:.2f}")
    lines.append("\nОтветьте: 'да'/'согласен' чтобы подтвердить, или пришлите правки текстом.")
    return "\n".join(lines)
