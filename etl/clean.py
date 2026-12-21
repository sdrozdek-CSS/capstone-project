"""
Pure cleaning functions for Wild Rivers data. Ran into issues with other functions
creeping in.

Every function here takes a value or DataFrame and returns a cleaned
version. No file I/O, no database access, no side effects (except
optional warnings on dropped columns).

File-loading and database-writing live in etl/ and scripts/.
"""
import re
import pandas as pd


# ---------- Column-name normalization ----------

def clean_column_names(df):
    # Lowercase column names, replace non-word chars with underscores.
    df.columns = (
        df.columns
        .astype(str)
        .str.strip()
        .str.lower()
        .str.replace(r"[^\w]+", "_", regex=True)
        .str.strip("_")
    )
    return df


# ---------- Excel artifact removal ----------

_EXCEL_JUNK_RE = re.compile(
    r"_x[0-9A-Fa-f]{4}_"     # _x000D_, _x000A_, etc.
    r"|[\r\n\t]+"            # literal CR, LF, tab
)


import datetime
import decimal

def strip_excel_artifacts(df):
    # Remove Excel formula artifacts and control characters.
    def clean_cell(val):
        if pd.isna(val):
            return None

        # Convert non-string, non-primitive types to strings
        # (datetime, Decimal, etc. — anything that isn't str/int/float/bool)
        if not isinstance(val, (str, int, float, bool)):
            if isinstance(val, (datetime.datetime, datetime.date, datetime.time)):
                val = val.isoformat()
            elif isinstance(val, decimal.Decimal):
                val = str(val)
            else:
                val = str(val)

        if not isinstance(val, str):
            return val

        val = val.strip()

        # Formula artifacts
        m = re.match(r'^="?(.*?)"?$', val)
        if m:
            inner = m.group(1)
            val = inner if inner != "" else None
            if val is None:
                return None

        # XML entities and control chars
        val = _EXCEL_JUNK_RE.sub(" ", val)
        val = re.sub(r"\s+", " ", val).strip()
        return val if val else None

    return df.map(clean_cell)


def clean_text(val):
    # Strip Excel entities and control chars from a single value.
    if pd.isna(val):
        return None
    s = _EXCEL_JUNK_RE.sub(" ", str(val))
    s = re.sub(r"\s+", " ", s).strip()
    return s if s else None


def clean_notes(val):
    # Collapse newlines in notes to '|' and remove stray quotes.
    if pd.isna(val):
        return None
    val = str(val).strip()
    val = re.sub(r"\s*\n\s*", " | ", val)
    val = val.replace('"', "'")
    return val


# ---------- Field normalizers ----------

def normalize_phone(val):
    # Return XXX-XXX-XXXX or None.
    if pd.isna(val):
        return None
    digits = re.sub(r"\D", "", str(val))
    if len(digits) == 10:
        return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"{digits[1:4]}-{digits[4:7]}-{digits[7:]}"
    return None


def normalize_zip(val):
    # Extract 5-digit zip from any string, or None.
    if pd.isna(val):
        return None
    m = re.search(r"\b(\d{5})\b", str(val))
    return m.group(1) if m else None


def normalize_email(val):
    # Lowercase and validate email format.
    if pd.isna(val):
        return None
    val = str(val).strip().lower()
    return val if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", val) else None


def normalize_state(val):
    # Uppercase two-letter state codes, or None.
    if pd.isna(val):
        return None
    val = str(val).strip().upper()
    return val if re.match(r"^[A-Z]{2}$", val) else None


# ---------- DataFrame-level cleaning ----------

def drop_empty_columns(df, threshold=0.95):
    # Drop columns that are >= threshold empties.
    non_null_ratio = df.notna().mean()
    keep_cols = non_null_ratio[non_null_ratio >= (1 - threshold)].index
    dropped = set(df.columns) - set(keep_cols)
    if dropped:
        print(f"  Dropping {len(dropped)} mostly-empty columns")
    return df[keep_cols]


def clean_assets_dataframe(df):
    """
    Apply standard cleaning to an assets DataFrame that is already loaded.

    This only transforms it: takes a DataFrame, returns a cleaned
    DataFrame. No file or database I/O.
    """
    df = strip_excel_artifacts(df)

    if "notes" in df.columns:
        df["notes"] = df["notes"].apply(clean_notes)

    if "street" in df.columns:
        df["street"] = df["street"].apply(
            lambda v: re.sub(r"\s*\n\s*", ", ", str(v)).strip() if pd.notna(v) else None
        )

    if "city" in df.columns:
        # Deferred: city normalization is handled by normalize_city.py
        # to avoid the st -> saint collision bug.
        from etl.normalize_city import clean_city_full
        df["city"] = df["city"].apply(clean_city_full)

    return df
