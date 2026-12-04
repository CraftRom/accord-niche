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


# Shoppers type brands the way they hear them: «крід», «том форд», «баккара».
# Both the query and the catalog text are reduced to one rough Latin «sound»
# key, so Cyrillic spelling finds Latin names and simple spelling variants
# (double letters, c/k, ee/i) do not matter. Exact search still comes first.
_CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e", "є": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "і": "i", "ї": "i", "й": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "shch", "ь": "", "ъ": "", "ы": "i", "э": "e", "ю": "iu", "я": "ia", "'": "", "’": "", "ʼ": "",
}
_LATIN_RULES = (
    ("ph", "f"), ("ck", "k"), ("ch", "\x00"), ("c", "k"), ("q", "k"), ("w", "v"), ("x", "ks"), ("j", "dzh"),
    ("ee", "i"), ("ea", "i"), ("ou", "u"), ("oo", "u"), ("y", "i"), ("g", "h"), ("\x00", "ch"),
)
_DOUBLE = re.compile(r"([a-z])\1+")
_NOT_WORD = re.compile(r"[^a-z0-9]+")


def sound_key(text: str) -> str:
    """«Крід Авентус» and «Creed Aventus» both become «krid aventus»."""
    value = "".join(_CYRILLIC.get(char, char) for char in (text or "").casefold())
    for old, new in _LATIN_RULES:
        value = value.replace(old, new)
    value = _DOUBLE.sub(r"\1", value)
    return " ".join(_NOT_WORD.sub(" ", value).split())


_VOWELS = re.compile(r"[aeiou]")


def _skeleton(word: str) -> str:
    # Vowels and the ж/дж/г/х family are where transliterations disagree most
    # («лейтон» / Layton, «джипсі» / Gypsy, «амуаж» / Amouage): keep the rest.
    for old in ("dzh", "zh", "kh"):
        word = word.replace(old, "h")
    return _VOWELS.sub("", word)


def search_matches(group, needle: str) -> bool:
    """Catalog search: plain substring, then by sound, then by consonants.

    The consonant pass compares word beginnings only (every query word must
    start some word of the aroma), so short skeletons do not match at random.
    """
    text = searchable(group)
    if needle in text:
        return True
    key = sound_key(needle)
    if len(key) < 3:
        return False
    target = sound_key(text)
    if key in target:
        return True
    wanted = [_skeleton(word) for word in key.split()]
    if any(len(word) < 2 for word in wanted) or sum(map(len, wanted)) < 3:
        return False
    words = [_skeleton(word) for word in target.split()]
    return all(any(word.startswith(part) for word in words) for part in wanted)


def characters(groups) -> tuple[list[str], list[str]]:
    """Seasons and times of day that at least one aroma has, in filter order."""
    seasons = {item for g in groups for item in (g.get("seasons") or "").split(",") if item}
    times = {item for g in groups for item in (g.get("day_time") or "").split(",") if item}
    return ([s for s in ("spring", "summer", "autumn", "winter") if s in seasons],
            [t for t in ("day", "evening") if t in times])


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
