"""Aroma character in words: seasons, time of day, longevity and sillage.

One source for the aroma page, the JSON-LD properties and the Merchant feed,
so «понад 8 год» means the same everywhere (the reviews use the same scale).
"""
from __future__ import annotations

SEASONS = {"spring": "весна", "summer": "літо", "autumn": "осінь", "winter": "зима"}
DAY_TIMES = {"day": "день", "evening": "вечір"}
LONGEVITY = {1: "до 2 год", 2: "2–4 год", 3: "4–6 год", 4: "6–8 год", 5: "понад 8 год"}
SILLAGE = {1: "інтимний", 2: "легкий", 3: "помірний", 4: "сильний", 5: "дуже сильний"}


def _words(raw: str, names: dict) -> str:
    return ", ".join(names[item] for item in (raw or "").split(",") if item in names)


def describe(group) -> list[tuple[str, str]]:
    """[("Сезон", "осінь, зима"), ("Час доби", "вечір"), ("Стійкість", "6–8 год"), ("Шлейф", "помірний")]."""
    rows = [("Сезон", _words(group.get("seasons"), SEASONS)),
            ("Час доби", _words(group.get("day_time"), DAY_TIMES)),
            ("Стійкість", LONGEVITY.get(group.get("longevity"), "")),
            ("Шлейф", SILLAGE.get(group.get("sillage"), ""))]
    return [(label, value) for label, value in rows if value]


def gallery(group) -> list[str]:
    raw = group.get("gallery") or ""
    if isinstance(raw, list):
        return [item for item in raw if item]
    return [line.strip() for line in raw.splitlines() if line.strip()]
