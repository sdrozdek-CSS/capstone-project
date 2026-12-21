"""
City name normalization.

What it does:
  - Abbreviation expansion (word-level only, never substring)
  - Punctuation and whitespace cleanup
  - Explicit typo fixes
  - Canonical mapping from data/reference/city_canonical.csv
  - Fuzzy matching for finding new variants (diagnostic only)

Tableau is picky with city names per teammate; it was crucial to get them correct for data analysis
"""
import re
from difflib import SequenceMatcher

import pandas as pd

from etl.city_mapping import apply_canonical


ABBREVIATIONS = {
    "st": "saint", "ste": "suite", "mt": "mount", "ft": "fort",
    "n": "north", "s": "south", "e": "east", "w": "west",
    "ne": "northeast", "nw": "northwest",
    "se": "southeast", "sw": "southwest",
    "twp": "township", "ave": "avenue", "rd": "road", "hwy": "highway",
}

CITY_TYPO_FIXES = {
    "placeholdre": "placeholder",
    "hellowordl": "helloworld",
}

CITY_ABBREVIATIONS = {
    "jct": "junction", "spgs": "springs", "hts": "heights",
    "hghts": "heights", "tp": "township", "twp": "township",
    "mplwd": "maplewood",
}

def normalize_city(val):
    # Lowercase, strip punctuation, expands abbreviations WORD-LEVEL
    if pd.isna(val):
        return None
    val = str(val).strip().lower()
    val = re.sub(r"[.,]", "", val)
    val = re.sub(r"\s+", " ", val)
    words = [ABBREVIATIONS.get(w, w) for w in val.split()]
    return " ".join(words).strip()


def apply_typo_fixes(city):
    if not city:
        return city
    return CITY_TYPO_FIXES.get(city, city)


def expand_city_abbreviations(city):
    if not city:
        return city
    return " ".join(CITY_ABBREVIATIONS.get(w, w) for w in city.split())


def clean_city_full(val):
    # Full pipeline: normalize -> typo fix -> abbreviation -> canonical.
    if pd.isna(val):
        return None
    city = normalize_city(val)
    city = apply_typo_fixes(city)
    city = expand_city_abbreviations(city)
    city = apply_canonical(city)
    return city


def clean_city_column(series):
    return series.apply(clean_city_full)


def similarity(a, b):
    return SequenceMatcher(None, a, b).ratio()


def find_similar_cities(city_series, threshold=0.85):
    # Find groups of likely the same city names for manual review.
    counts = city_series.dropna().value_counts()
    unique = list(counts.index)
    groups, used = [], set()
    for i, a in enumerate(unique):
        if a in used:
            continue
        group = [a]
        used.add(a)
        for b in unique[i + 1:]:
            if b in used:
                continue
            if similarity(a, b) >= threshold:
                group.append(b)
                used.add(b)
        groups.append((a, group))
    return groups
