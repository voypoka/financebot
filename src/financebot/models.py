from dataclasses import dataclass
from datetime import datetime


@dataclass
class PurchaseItem:
    product: str
    price: float
    store: str | None = None


@dataclass
class PurchaseRow:
    timestamp: datetime
    product: str
    price: float
    store: str | None
    category: str
    transaction_type: str
