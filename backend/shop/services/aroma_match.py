"""Notes and fragrance families for choosing an aroma.

Perfume is chosen by its notes and family («something with pineapple and
birch», «like Aventus»), not only by brand. The data is already filled in
for every aroma (top/heart/base notes, fragrance family); this module makes
it searchable and finds similar aromas.
"""
from __future__ import annotations

import re
from collections import Counter

NOTE_FIELDS = ("top_notes", "heart_notes", "base_notes")
_SPLIT = re.compile(r"[,;/\n]+")


def _clean(text: str) -> str:
    return " ".join(text.split()).strip(" .").casefold()


def notes(group) -> set[str]:
    """Every note of an aroma, lowercase: {"ананас", "бергамот", "береза", …}."""
    found = set()
    for field in NOTE_FIELDS:
        for part in _SPLIT.split(group.get(field) or ""):
            note = _clean(part)
            if note:
                found.add(note)
    return found


def family(group) -> str:
    return _clean(group.get("fragrance_family") or "")


def matches(group, *, note: str = "", family_name: str = "") -> bool:
    if family_name and family(group) != _clean(family_name):
        return False
    if note:
        wanted = _clean(note)
        return any(wanted in item for item in notes(group))
    return True


def searchable(group) -> str:
    """Text the catalog search looks in: brand, name, family and notes."""
    return " ".join([group.get("brand") or "", group.get("name") or "", family(group), *sorted(notes(group))]).casefold()


def facets(groups, *, top_notes: int = 40) -> tuple[list[str], list[str]]:
    """(families, most common notes) for the catalog filters, in display form."""
    display_family: dict[str, str] = {}
    counted = Counter()
    for group in groups:
        raw = " ".join((group.get("fragrance_family") or "").split()).strip(" .")
        if raw:
            display_family.setdefault(raw.casefold(), raw[:1].upper() + raw[1:])
        counted.update(notes(group))
    families = sorted(display_family.values(), key=str.casefold)
    common = [note for note, _ in sorted(counted.items(), key=lambda item: (-item[1], item[0]))[:top_notes]]
    return families, sorted(common, key=str.casefold)


def similarity(a, b) -> float:
    """How alike two aromas smell: shared notes count most, then the family.

    Brand and gender only break ties: two Creed aromas are not similar just
    because they are Creed.
    """
    shared = len(notes(a) & notes(b))
    score = shared * 3.0
    if family(a) and family(a) == family(b):
        score += 4.0
    if not score:
        return 0.0
    if a.get("gender") == b.get("gender"):
        score += 0.5
    if a.get("brand") and a.get("brand") == b.get("brand"):
        score += 0.25
    return score


def similar(group, groups, *, limit: int = 8) -> list:
    """In-stock aromas most like ``group``; brand or gender only as a fallback."""
    others = [g for g in groups if g["key"] != group["key"] and g["stock"] > 0]
    scored = sorted(((similarity(group, g), g) for g in others), key=lambda item: -item[0])
    chosen = [g for score, g in scored if score > 0][:limit]
    if len(chosen) < limit:
        seen = {g["key"] for g in chosen}
        chosen += [g for g in others if g["key"] not in seen and (
            (group.get("brand") and g["brand"] == group["brand"]) or g["gender"] == group["gender"])][:limit - len(chosen)]
    return chosen
