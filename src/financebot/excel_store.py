from __future__ import annotations

from datetime import datetime, date
from pathlib import Path
from typing import Iterable

from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from .categories import classify
from .models import PurchaseItem, PurchaseRow


HEADERS = [
    "timestamp",
    "product",
    "price",
    "store",
    "category",
    "transaction_type",
]


class ExcelStore:
    def __init__(self, path: str):
        self.path = Path(path)

    def _get_sheet(self) -> tuple[Workbook, Worksheet]:
        if self.path.exists():
            wb = load_workbook(self.path)
            ws = wb.active
        else:
            wb = Workbook()
            ws = wb.active
            ws.title = "Purchases"
            ws.append(HEADERS)
        return wb, ws

    def append_items(self, items: Iterable[PurchaseItem], timestamp: datetime, classifier=classify) -> list[PurchaseRow]:
        wb, ws = self._get_sheet()
        rows: list[PurchaseRow] = []
        for item in items:
            category, transaction_type = classifier(item.product, item.store)
            row = PurchaseRow(
                timestamp=timestamp,
                product=item.product,
                price=float(item.price),
                store=item.store,
                category=category,
                transaction_type=transaction_type,
            )
            ws.append(
                [
                    row.timestamp.isoformat(sep=" ", timespec="minutes"),
                    row.product,
                    row.price,
                    row.store or "",
                    row.category,
                    row.transaction_type,
                ]
            )
            rows.append(row)
        wb.save(self.path)
        return rows

    def _load_rows_with_index_from_ws(self, ws: Worksheet) -> list[tuple[int, PurchaseRow]]:
        rows: list[tuple[int, PurchaseRow]] = []
        for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not row or not row[0]:
                continue
            timestamp = datetime.fromisoformat(str(row[0]))
            rows.append(
                (
                    row_idx,
                    PurchaseRow(
                        timestamp=timestamp,
                        product=str(row[1]),
                        price=float(row[2] or 0),
                        store=str(row[3]) if row[3] else None,
                        category=str(row[4]) if row[4] else "Other",
                        transaction_type=str(row[5]) if row[5] else "Other",
                    ),
                )
            )
        return rows

    def _load_rows_with_index(self) -> list[tuple[int, PurchaseRow]]:
        if not self.path.exists():
            return []
        wb = load_workbook(self.path)
        ws = wb.active
        return self._load_rows_with_index_from_ws(ws)

    def read_rows(self) -> list[PurchaseRow]:
        return [row for _, row in self._load_rows_with_index()]

    def delete_last(self, count: int) -> int:
        if count <= 0 or not self.path.exists():
            return 0
        wb = load_workbook(self.path)
        ws = wb.active
        max_row = ws.max_row
        # Keep header row
        deletable = max(0, max_row - 1)
        to_delete = min(count, deletable)
        if to_delete == 0:
            return 0
        start_row = max_row - to_delete + 1
        ws.delete_rows(start_row, to_delete)
        wb.save(self.path)
        return to_delete

    def delete_by_predicate(self, predicate) -> int:
        if not self.path.exists():
            return 0
        wb = load_workbook(self.path)
        ws = wb.active
        indexed_rows = self._load_rows_with_index_from_ws(ws)
        deleted = 0
        for row_idx, row in reversed(indexed_rows):
            if predicate(row):
                ws.delete_rows(row_idx, 1)
                deleted += 1
        if deleted:
            wb.save(self.path)
        return deleted

    def delete_by_rows(self, rows: Iterable[PurchaseRow]) -> int:
        targets = {
            (r.timestamp.isoformat(sep=" ", timespec="minutes"), r.product, float(r.price), r.store or "")
            for r in rows
        }

        def match(row: PurchaseRow) -> bool:
            key = (
                row.timestamp.isoformat(sep=" ", timespec="minutes"),
                row.product,
                float(row.price),
                row.store or "",
            )
            return key in targets

        return self.delete_by_predicate(match)

    def delete_by_date(self, target_date: date) -> int:
        def match(row: PurchaseRow) -> bool:
            return row.timestamp.date() == target_date

        return self.delete_by_predicate(match)
