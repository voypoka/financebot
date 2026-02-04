from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List


def load_custom_categories(path: str) -> Dict[str, List[str]]:
    file_path = Path(path)
    if not file_path.exists():
        return {}
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    normalized: Dict[str, List[str]] = {}
    for key, value in data.items():
        if not isinstance(key, str) or not isinstance(value, list):
            continue
        keywords = [str(v).lower() for v in value if str(v).strip()]
        if keywords:
            normalized[key.strip()] = keywords
    return normalized


def save_custom_categories(path: str, data: Dict[str, List[str]]) -> None:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def add_custom_category(path: str, category: str, keywords: list[str]) -> Dict[str, List[str]]:
    data = load_custom_categories(path)
    normalized_category = category.strip()
    if not normalized_category:
        return data
    # Preserve original casing if category already exists (case-insensitive match).
    existing_key = None
    for key in data.keys():
        if key.lower() == normalized_category.lower():
            existing_key = key
            break
    category_key = existing_key or normalized_category
    normalized_keywords = [k.lower() for k in keywords if k.strip()]
    if not normalized_keywords:
        return data
    existing = data.get(category_key, [])
    merged = sorted(set(existing + normalized_keywords))
    data[category_key] = merged
    save_custom_categories(path, data)
    return data


def delete_custom_category(path: str, category: str) -> Dict[str, List[str]]:
    data = load_custom_categories(path)
    target = category.strip()
    if not target:
        return data
    key_to_delete = None
    for key in data.keys():
        if key.lower() == target.lower():
            key_to_delete = key
            break
    if key_to_delete:
        data.pop(key_to_delete)
        save_custom_categories(path, data)
    return data
