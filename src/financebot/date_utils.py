from __future__ import annotations

import re
from datetime import datetime
from typing import Tuple

from dateparser.search import search_dates
from zoneinfo import ZoneInfo


_MONTH_WORDS = (
    "январ",
    "феврал",
    "март",
    "апрел",
    "май",
    "июн",
    "июл",
    "август",
    "сентябр",
    "октябр",
    "ноябр",
    "декабр",
)


def _looks_like_date(text: str) -> bool:
    text = text.lower()
    if any(word in text for word in _MONTH_WORDS):
        return True
    if re.search(r"\b\d{1,2}[./-]\d{1,2}([./-]\d{2,4})?\b", text):
        return True
    if "вчера" in text or "позавчера" in text or "сегодня" in text:
        return True
    return False


def extract_date(text: str, tz: ZoneInfo, now: datetime) -> Tuple[datetime, str, bool]:
    """
    Returns (timestamp, cleaned_text, found).
    If no date found, timestamp=now and found=False.
    """
    settings = {
        "PREFER_DATES_FROM": "past",
        "RELATIVE_BASE": now,
        "TIMEZONE": tz.key,
        "RETURN_AS_TIMEZONE_AWARE": True,
    }

    results = search_dates(text, languages=["ru"], settings=settings)
    if not results:
        return now, text, False

    for matched_text, parsed in results:
        if not _looks_like_date(matched_text):
            continue
        cleaned = text.replace(matched_text, " ").strip()
        cleaned = re.sub(r"\s{2,}", " ", cleaned)
        return parsed, cleaned, True

    return now, text, False
