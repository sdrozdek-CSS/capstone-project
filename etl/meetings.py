"""
Meetings table: loads info from the
related file.

Each dated meeting sheet becomes a set of rows with one per
organization that attended. Edge cases for attendance are assumed
by self joining on meeting_date, and a `co_attendance` view is
created for convenience.

This table is dependent on the 'partnerships' and 'assets' table.
Overall worth for data analysis seems minimal.

Usage:
  python etl/meetings.py
"""
import datetime
import re
import sqlite3
from pathlib import Path

import pandas as pd

from etl.clean import (
    clean_column_names,
    strip_excel_artifacts,
    normalize_email,
)


DB_PATH = Path("wild_rivers.db")
RAW_DIR = Path("data/raw")


# ---------- Table creation ----------

def create_meetings_table(conn):
    # Create the 'meetings' table and co_attendance view
    conn.execute("""
        CREATE TABLE IF NOT EXISTS meetings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            -- Meeting identity
            meeting_date TEXT,          -- ISO 'YYYY-MM-DD'
            meeting_name TEXT,          -- original sheet name
            location TEXT,              -- parsed from title row

            -- Attendee
            organization TEXT,
            contact_name TEXT,
            email TEXT,
            notes TEXT,

            -- Provenance
            source_file TEXT,
            source_sheet TEXT,
            loaded_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_meetings_date
        ON meetings(meeting_date)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_meetings_org
        ON meetings(organization)
    """)

    # Co-attendance view: one row per a pair of orgs at the same meeting
    conn.execute("""
        CREATE VIEW IF NOT EXISTS co_attendance AS
        SELECT
            a.meeting_date,
            a.organization AS org_a,
            b.organization AS org_b
        FROM meetings a
        JOIN meetings b
          ON a.meeting_date = b.meeting_date
         AND a.organization < b.organization
        WHERE a.organization IS NOT NULL
          AND b.organization IS NOT NULL
    """)

    conn.commit()
    print("Created meetings table and co_attendance view")


# ---------- Date parsing ----------

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}

_DATE_RE = re.compile(
    r"(?P<month>[A-Za-z]+)\s+(?P<day>\d{1,2})(?:,?\s*(?P<year>\d{4}))?",
    re.IGNORECASE,
)


def parse_meeting_date(sheet_name, default_year=2025):
    """
    Extract an ISO date from a sheet name.

    Examples:
      'June 16, 2026'          -> '2026-06-16'
      'Meeting Notes March 11' -> '2025-03-11' (year assumed)
      'Meeting Notes April 8'  -> '2025-04-08'
      'Presentation Sign Up'   -> None
    """
    m = _DATE_RE.search(sheet_name)
    if not m:
        return None

    month_name = m.group("month").lower()
    day = int(m.group("day"))
    year = int(m.group("year")) if m.group("year") else default_year

    month = _MONTHS.get(month_name)
    if month is None:
        return None

    try:
        return f"{year:04d}-{month:02d}-{day:02d}"
    except ValueError:
        return None


# ---------- Title-row location extraction ----------

def extract_location(df):
    """
    Pull the location from the first row of a meeting sheet.

    A title row can look like 'June 16, 2026 - Service Center - 8:30AM'

    Everything after the first '-' is the location.

    Returns None if the first cell is a datetime/time value or doesn't contain ' - '.
    """
    if df.empty:
        return None

    cell = df.iloc[0, 0]
    if pd.isna(cell):
        return None

    # Guard against datetime/time values that Excel might produce
    if isinstance(cell, (datetime.datetime, datetime.date, datetime.time)):
        return None

    s = str(cell)
    if " - " in s:
        return s.split(" - ", 1)[1].strip()
    return None


# ---------- Header detection ----------

def find_header_row(df, max_scan=6):
    # Scan the first `max_scan` rows for a cell containing 'organization'.
    for i in range(min(max_scan, len(df))):
        row_vals = [
            str(v).strip().lower()
            for v in df.iloc[i].tolist()
            if pd.notna(v)
        ]
        if any("organization" in v for v in row_vals):
            return i
    return None


def pick_column(df, *keywords):
    #Return the first column whose name contains any of the keywords. Returns None if no match.

    for col in df.columns:
        col_lower = str(col).lower()
        for kw in keywords:
            if kw in col_lower:
                return col
    return None


# ---------- Loader ----------

def load_crc_meetings(path):
    # Load all dated meeting sheets from the CRC file.

    xls = pd.ExcelFile(path)
    frames = []

    for sheet_name in xls.sheet_names:
        meeting_date = parse_meeting_date(sheet_name)
        if meeting_date is None:
            # Skip 'Presentation Sign Up', 'Master Contact List', etc.
            continue

        # Read with no header to inspect the title row
        raw = pd.read_excel(xls, sheet_name=sheet_name, header=None)
        raw = strip_excel_artifacts(raw)

        location = extract_location(raw)

        # Find where the real header row is
        header_row = find_header_row(raw)
        if header_row is None:
            print(f"  Skipping {sheet_name}: no header row with 'Organization'")
            continue

        # Re-read with the correct header
        df = pd.read_excel(xls, sheet_name=sheet_name, header=header_row)
        df = clean_column_names(df)
        df = strip_excel_artifacts(df)

        org_col = pick_column(df, "organization")
        if org_col is None:
            print(f"  Skipping {sheet_name}: no organization column")
            continue

        contact_col = pick_column(df, "contact", "name")
        email_col = pick_column(df, "email")
        notes_col = pick_column(df, "note")

        out = pd.DataFrame({
            "meeting_date": meeting_date,
            "meeting_name": sheet_name,
            "location":     location,
            "organization": df.get(org_col),
            "contact_name": df.get(contact_col) if contact_col else None,
            "email":        df.get(email_col).apply(normalize_email) if email_col else None,
            "notes":        df.get(notes_col) if notes_col else None,
            "source_file":  Path(path).name,
            "source_sheet": sheet_name,
        })

        # Drop rows with no organization
        before = len(out)
        out = out.dropna(subset=["organization"])
        out = out[out["organization"].astype(str).str.strip() != ""]
        dropped = before - len(out)

        print(f"  {sheet_name} ({meeting_date}): {len(out)} attendees"
              + (f" ({dropped} blank rows dropped)" if dropped else ""))
        frames.append(out)

    if not frames:
        print("  No meeting sheets found.")
        return pd.DataFrame()

    return pd.concat(frames, ignore_index=True)


# ---------- Upsert ----------

def upsert_meetings(df, conn):
    # Updates non-null incoming values and inserts new rows.

    if df.empty:
        return 0, 0

    existing = pd.read_sql_query(
        "SELECT id, meeting_date, organization, contact_name FROM meetings",
        conn,
    )
    existing_keys = {
        (row["meeting_date"], row["organization"], row["contact_name"]): row["id"]
        for _, row in existing.iterrows()
    }

    inserted = updated = 0
    for _, row in df.iterrows():
        key = (row["meeting_date"], row["organization"], row["contact_name"])

        if key in existing_keys:
            rowid = existing_keys[key]
            update_cols, params = [], []
            for col in df.columns:
                if col in ("meeting_date", "organization", "contact_name"):
                    continue
                val = row[col]
                if pd.notna(val) and val != "":
                    update_cols.append(f"{col} = ?")
                    params.append(val)
            if update_cols:
                params.append(rowid)
                conn.execute(
                    f"UPDATE meetings SET {', '.join(update_cols)} WHERE id = ?",
                    params,
                )
                updated += 1
        else:
            cols = list(df.columns)
            placeholders = ",".join(["?"] * len(cols))
            conn.execute(
                f"INSERT INTO meetings ({','.join(cols)}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
            inserted += 1

    conn.commit()
    return inserted, updated


# ---------- Initiate ----------

def initiate_meetings_table():
    path = RAW_DIR / "CRC Contact List and meeting notes.xlsx"
    if not path.exists():
        print(f"Missing file: {path}")
        return

    with sqlite3.connect(DB_PATH) as conn:
        create_meetings_table(conn)

        print(f"Loading {path.name}...")
        df = load_crc_meetings(path)

        if df.empty:
            print("No meeting data parsed. Check the sheet names and headers to troubleshoot.")
            return

        n_meetings = df["meeting_name"].nunique()
        print(f"\nParsed {len(df)} attendee rows across {n_meetings} meetings")

        inserted, updated = upsert_meetings(df, conn)
        print(f"Inserted {inserted}, updated {updated}")

        total = conn.execute("SELECT COUNT(*) FROM meetings").fetchone()[0]
        print(f"Total meetings rows: {total}")


def export_meetings_table_to_csv(table_name="meetings", csv_path="data/clean/meetings.csv", db_path=DB_PATH):
    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    df.to_csv(csv_path, index=False, quoting=1)  # QUOTE_ALL
    print(f"Exported {len(df)} rows to {csv_path}")