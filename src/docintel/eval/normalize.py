"""Normalizers: turn messy gold answers and model outputs into comparable canonical values.

Each field type has its own normalizer. The scorer normalizes *both* the gold answer and the model's
prediction with the same function, then compares — so the matching rule lives in one place per type.

Special sentinels:
  - ``PERPETUAL`` for dates/durations that never end ("perpetual").
  - ``None`` means "no parseable value" (absent, or garbage like CUAD's ``[]/[]/[]``).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Final

PERPETUAL: Final = "PERPETUAL"

# Corporate suffixes stripped when comparing entity names.
_CORP_SUFFIXES: Final = {
    "inc",
    "incorporated",
    "llc",
    "ltd",
    "limited",
    "corp",
    "corporation",
    "co",
    "company",
    "lp",
    "llp",
    "plc",
    "gmbh",
    "sa",
    "ag",
    "nv",
    "bv",
    "pllc",
    "lllp",
}

# Minimal US state abbreviation -> canonical name map for Governing Law.
_US_STATE_ABBR: Final = {
    "al": "alabama",
    "ak": "alaska",
    "az": "arizona",
    "ar": "arkansas",
    "ca": "california",
    "co": "colorado",
    "ct": "connecticut",
    "de": "delaware",
    "fl": "florida",
    "ga": "georgia",
    "hi": "hawaii",
    "id": "idaho",
    "il": "illinois",
    "in": "indiana",
    "ia": "iowa",
    "ks": "kansas",
    "ky": "kentucky",
    "la": "louisiana",
    "me": "maine",
    "md": "maryland",
    "ma": "massachusetts",
    "mi": "michigan",
    "mn": "minnesota",
    "ms": "mississippi",
    "mo": "missouri",
    "mt": "montana",
    "ne": "nebraska",
    "nv": "nevada",
    "nh": "new hampshire",
    "nj": "new jersey",
    "nm": "new mexico",
    "ny": "new york",
    "nc": "north carolina",
    "nd": "north dakota",
    "oh": "ohio",
    "ok": "oklahoma",
    "or": "oregon",
    "pa": "pennsylvania",
    "ri": "rhode island",
    "sc": "south carolina",
    "sd": "south dakota",
    "tn": "tennessee",
    "tx": "texas",
    "ut": "utah",
    "vt": "vermont",
    "va": "virginia",
    "wa": "washington",
    "wv": "west virginia",
    "wi": "wisconsin",
    "wy": "wyoming",
    "dc": "district of columbia",
}

# Spelled-out cardinals, so a term written in prose ("two-year", "ninety days")
# reads the same as its numeral form. Contracts rarely exceed these; larger
# counts almost always appear as a digit echo, e.g. "one hundred eighty (180)".
_NUM_WORDS: Final = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}

_MONTHS: Final = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


def _ascii_fold(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text)
    return "".join(c for c in folded if not unicodedata.combining(c))


def _clean(text: str) -> str:
    """Lower-case, ASCII-fold, collapse whitespace (incl. non-breaking spaces)."""
    return re.sub(r"\s+", " ", _ascii_fold(text).replace("\xa0", " ")).strip().lower()


# --------------------------------------------------------------------------- dates
def normalize_date(raw: str | None) -> str | None:
    """Parse a date answer to ISO ``YYYY-MM-DD``, or the ``PERPETUAL`` sentinel, or ``None``.

    Handles CUAD's ``m/d/yy`` and ``m/d/yyyy``, ISO, and month-name forms; rejects garbage like ``[]/[]/[]``.
    """
    if raw is None:
        return None
    text = _clean(raw)
    if not text:
        return None
    if "perpetual" in text:
        return PERPETUAL
    if not any(ch.isdigit() for ch in text):
        return None

    # numeric m/d/y or y-m-d
    nums = re.findall(r"\d+", text)
    # ISO yyyy-mm-dd
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text)
    if m:
        return _iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    # month name form: "may 8, 2014" / "8 may 2014"
    mn = re.search(r"\b([a-z]{3,9})\b", text)
    if mn and mn.group(1)[:3] in _MONTHS and len(nums) >= 2:
        month = _MONTHS[mn.group(1)[:3]]
        day_year = [int(n) for n in nums]
        year = next((n for n in day_year if n > 31), None)
        day = next((n for n in day_year if n <= 31), None)
        if year is not None and day is not None:
            return _iso(year, month, day)
    # slash/dot/dash numeric: month-first (US) by default; swap to day-first when the first
    # component can't be a month (e.g. 31/01/2025).
    m = re.search(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})\b", text)
    if m:
        first, second, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if first > 12 and second <= 12:
            month, day = second, first
        else:
            month, day = first, second
        return _iso(_expand_year(year), month, day)
    return None


def _expand_year(year: int) -> int:
    if year >= 100:
        return year
    # 2-digit: 00-68 -> 2000-2068, 69-99 -> 1969-1999 (Python %y convention).
    return 2000 + year if year <= 68 else 1900 + year


def _iso(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


# --------------------------------------------------------------------------- durations
def normalize_duration(raw: str | None) -> int | str | None:
    """Parse a duration answer to a number of days (int), ``PERPETUAL``, or ``None``.

    Convention: 1 year = 365 days, 1 month = 30 days, 1 week = 7 days. Ignores words like 'successive'.
    Values CUAD sometimes stuffs in these columns that aren't durations (e.g. bare dates) return ``None``.
    """
    if raw is None:
        return None
    text = _clean(raw)
    if not text:
        return None
    if "perpetual" in text:
        return PERPETUAL
    # Fold punctuation to spaces so a number glued to its unit by ")" or "-"
    # ("one (1) year", "12-month") still exposes a "<number> <unit>" pair.
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    # Spell out cardinals, so "two year" reads as "2 year". A word that also has
    # a digit echo (one (1) year -> "1 1 year") is harmless: the unit's numeral wins.
    text = re.sub(r"\b[a-z]+\b", lambda m: str(_NUM_WORDS.get(m.group(0), m.group(0))), text)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(day|week|month|year|yr)s?\b", text)
    if not m:
        return None
    count = float(m.group(1))
    unit = m.group(2)
    per = {"day": 1, "week": 7, "month": 30, "year": 365, "yr": 365}[unit]
    return int(round(count * per))


# --------------------------------------------------------------------------- jurisdictions
def normalize_jurisdiction(raw: str | None) -> str | None:
    """Canonicalize a Governing Law answer (lower-case, strip boilerplate, expand US state abbreviations)."""
    if raw is None:
        return None
    text = _clean(raw)
    if not text:
        return None
    text = re.sub(r"\b(the )?(state|commonwealth|province) of\b", "", text)
    text = re.sub(r",?\s*(usa|u\.s\.a\.|united states( of america)?)\b", "", text)
    # Fold all punctuation (apostrophes, commas, dots) to spaces so "People's"/"Peoples" agree.
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return _US_STATE_ABBR.get(text, text) or None


# --------------------------------------------------------------------------- entities
def normalize_entity_names(raw: str | None) -> frozenset[str]:
    """Split a party/entity answer into a set of canonical names (aliases and corp suffixes removed)."""
    if raw is None:
        return frozenset()
    text = _ascii_fold(raw).replace("\xa0", " ")
    text = re.sub(r"[\u2018\u2019\u201c\u201d]", '"', text)
    # Drop parenthetical and quoted aliases, e.g. ("Company"), "MA".
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r'"[^"]*"', " ", text)
    names: set[str] = set()
    for part in re.split(r";|\band\b|/|\n", text):
        canon = _canon_name(part)
        if canon:
            names.add(canon)
    return frozenset(names)


def _canon_name(part: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", part.lower())
    kept = [t for t in tokens if t not in _CORP_SUFFIXES]
    return " ".join(kept).strip()


def normalize_text(raw: str | None) -> str:
    """Generic text normalization for evidence/quote comparison: lower-case, alnum tokens, single spaces."""
    if raw is None:
        return ""
    return " ".join(re.findall(r"[a-z0-9]+", _ascii_fold(raw).lower()))
