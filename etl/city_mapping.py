"""
Canonical city mapping: loads variant -> canonical pairs from CSV
and applies them to city names that are already normalized.

Separated from normalize_city.py so the mapping can grow through CSV edits
without touching normalization code.
"""
import pandas as pd
from pathlib import Path


DEFAULT_MAPPING_PATH = Path("data/reference/city_canonical.csv")

_CANONICAL_MAP = None


def load_canonical_mapping(path=DEFAULT_MAPPING_PATH):
    # Load variant -> canonical mapping from CSV
    path = Path(path)
    if not path.exists():
        return {}
    df = pd.read_csv(path)
    return dict(zip(df["variant"], df["canonical"]))


def get_canonical_map(path=DEFAULT_MAPPING_PATH):
    # Load the canonical map once then cache it
    global _CANONICAL_MAP
    if _CANONICAL_MAP is None:
        _CANONICAL_MAP = load_canonical_mapping(path)
    return _CANONICAL_MAP


def apply_canonical(val, mapping=None):
    # Apply the canonical mapping to an already-normalized city name.
    # Returns the mapped value, or the input unchanged if no mapping exists.

    if pd.isna(val):
        return None
    mapping = mapping if mapping is not None else get_canonical_map()
    return mapping.get(val, val)
