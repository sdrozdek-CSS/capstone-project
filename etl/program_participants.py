"""
Program participants table: loads event/program attendee data from
Wild Rivers Habitat spreadsheets.

Files handled:
  - Winter Weatherization Kits FINAL.xlsx (canonical weatherization data)
  - Girls Build Taskforce Nomination (Responses).xlsx
  - Raffle Entries.xlsx
  - Sign In Sheet Participants.xlsx

Sensitive files (ask client before loading):
  - Registration Log.xlsx (minors, medical info) -- NOT loaded here

Usage:
  python etl/program_participants.py

Issues:
    - Some column names are long and needed additional verification for translating to SQL database (11/11/2026 Looks resolved)
"""
import sqlite3
import re
from pathlib import Path

import pandas as pd

from etl.clean import (
    clean_column_names,
    strip_excel_artifacts,
    normalize_state,
    normalize_zip,
    normalize_email,
    normalize_phone,
)
from etl.normalize_city import clean_city_full


DB_PATH = Path("wild_rivers.db")
RAW_DIR = Path("data/raw")

# Match: <street>, <city>, <ST> <zip>
# Requires a comma before the state, and a 2-letter state code.
_ADDRESS_STRICT_RE = re.compile(
    r"^(?P<street>.+?),\s*(?P<city>[^,]+?),\s*(?P<state>[A-Z]{2})\s*(?P<zip>\d{5})?$",
    re.IGNORECASE,
)

# Match: <street>, <city>, <ST>   (no zip)
_ADDRESS_NO_ZIP_RE = re.compile(
    r"^(?P<street>.+?),\s*(?P<city>[^,]+?),\s*(?P<state>[A-Z]{2})$",
    re.IGNORECASE,
)


# ---------- Table creation ----------

def create_program_participants_table(conn):
    # Create the program_participants table if it doesn't exist
    conn.execute("""
        CREATE TABLE IF NOT EXISTS program_participants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            -- Identity
            name TEXT,
            first_name TEXT,
            last_name TEXT,
            role TEXT,                    -- 'participant' or 'nominee'

            -- Location
            street TEXT,
            city TEXT,
            state TEXT,
            zip TEXT,

            -- Contact
            phone TEXT,
            email TEXT,

            -- Program / event
            program TEXT,                 -- winter_weatherization, girls_build, raffle, sign_in
            event_name TEXT,
            event_date TEXT,
            location TEXT,                -- pickup location / school

            -- Demographic / eligibility
            newsletter_consent TEXT,
            veteran_household TEXT,
            disabled_household TEXT,
            income_bracket TEXT,
            own_or_rent TEXT,
            mobile_home TEXT,
            household_composition TEXT,

            -- Notes
            notes TEXT,

            -- Provenance
            source_file TEXT,
            source_sheet TEXT,
            loaded_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_pp_program
        ON program_participants(program)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_pp_zip
        ON program_participants(zip)
    """)
    conn.commit()
    print("Created program_participants table")


# ---------- Helpers ----------

def split_name(full_name):
    #Split 'First Last' into (first, last). Best-effort
    if pd.isna(full_name):
        return None, None
    parts = str(full_name).strip().split()
    if len(parts) == 0:
        return None, None
    if len(parts) == 1:
        return parts[0], None
    return parts[0], " ".join(parts[1:])


def normalize_yes_no(val):
    # Map Y/Yes/N/No to 'Yes'/'No', else return original
    if pd.isna(val):
        return None
    v = str(val).strip().lower()
    if v in ("y", "yes", "true", "1"):
        return "Yes"
    if v in ("n", "no", "false", "0"):
        return "No"
    return str(val).strip()

# ---------- Loaders ----------

def load_winter_weatherization(path):
    """
    Winter Weatherization Kits FINAL.xlsx

    Columns (from sample):
      Name?, Address?, Phone number?, Email address?,
      Monthly newsletter consent?, Race/Ethnicity?,
      Disabled household?, Veteran household?, # & Ages,
      Household income?, Own or Rent?, Mobile/Manufactured home?,
      Location, # of Kits Taken
    """
    df = pd.read_excel(path)
    df = clean_column_names(df)
    df = strip_excel_artifacts(df)

    out = pd.DataFrame({
        "name":                df.get("name"),
        "role":                "participant",
        "street":              df.get("address"),
        "phone":               df.get("phone_number").apply(normalize_phone),
        "email":               df.get("email_address").apply(normalize_email),
        "program":             "winter_weatherization",
        "event_name":          "Winter Weatherization Kit Distribution",
        "location":            df.get("location"),
        "newsletter_consent":  df.get("monthly_newsletter_consent").apply(normalize_yes_no),
        "veteran_household":   df.get("veteran_household").apply(normalize_yes_no),
        "disabled_household":  df.get("disabled_household").apply(normalize_yes_no),
        "income_bracket":      df.get("household_income"),
        "own_or_rent":         df.get("own_or_rent"),
        "mobile_home":         df.get("mobile_manufactured_home").apply(normalize_yes_no),
        "household_composition": df.get("_ages"),
        "source_file":         Path(path).name,
        "source_sheet":        "Sheet1",
    })

    # Split address into street/city/state/zip where possible
    out = _split_address(out)
    out = out.dropna(subset=["name"])
    return out


def load_girls_build(path):
    """
    Girls Build Taskforce Nomination (Responses).xlsx

    Columns:
      Timestamp, Are you nominating a girl or a young adult woman?,
      What is her name?, What school/college does she go to or where
      does she work?, What is her or her parent's contact information?,
      Why did you choose to nominate this girl/young adult woman?
    """
    # (11/18/2026) Column names could be shorter for the sake of brevity
    df = pd.read_excel(path)
    df = clean_column_names(df)
    df = strip_excel_artifacts(df)

    out = pd.DataFrame({
        "name":        df.get("what_is_her_name"),
        "role":        "nominee",
        "program":     "girls_build",
        "event_name":  "Girls Build Taskforce Nomination",
        "location":    df.get("what_school_college_does_she_go_to_or_where_does_she_work"),
        "notes":       df.get("why_did_you_choose_to_nominate_this_girl_young_adult_woman"),
        "source_file": Path(path).name,
        "source_sheet": "Form Responses 1",
    })

    # Contact info field is free text; try to extract email/phone
    # Column name necessary helper function to get the correct spelling
    contact = df.get("what_is_her_or_her_parent_s_contact_information_email_or_phone")
    out["email"] = contact.apply(_extract_email)
    out["phone"] = contact.apply(lambda v: _extract_phone(v))

    out = out.dropna(subset=["name"])
    return out

# Helper function to get the column names in spreadsheet
def get_girls_build_columns():
    df = pd.read_excel("data/raw/Girls Build Taskforce Nomination (Responses).xlsx")
    df = clean_column_names(df)
    print(df.columns.tolist())


def load_raffle(path):
    """
    Raffle Entries.xlsx

    Columns: Name, Address, Phone Number, Email Address,
             newsletter consent, What event did they attend?
    """
    df = pd.read_excel(path)
    df = clean_column_names(df)
    df = strip_excel_artifacts(df)

    out = pd.DataFrame({
        "name":               df.get("name"),
        "role":               "participant",
        "phone":              df.get("phone_number").apply(normalize_phone),
        "email":              df.get("email_address").apply(normalize_email),
        "program":            "raffle",
        "event_name":         df.get("what_event_did_they_attend"),
        "newsletter_consent": df.get("do_you_consent_to_receiving_our_monthly_newsletter").apply(normalize_yes_no),
        "source_file":        Path(path).name,
        "source_sheet":       "Sheet1",
    })

    # Address is in a single column with embedded city/state/zip
    addr_col = df.get("address")
    if addr_col is not None:
        out = _split_address(out, combined_col=addr_col)

    out = out.dropna(subset=["name"])
    return out


def load_sign_in(path):
    """
    Sign In Sheet Participants.xlsx

    Columns: Name, Address, Phone Number, Email Address,
             newsletter consent, What event did they attend?,
             Winter Weatherization Kit Interest?
    """
    df = pd.read_excel(path)
    df = clean_column_names(df)
    df = strip_excel_artifacts(df)

    out = pd.DataFrame({
        "name":               df.get("name"),
        "role":               "participant",
        "phone":              df.get("phone_number").apply(normalize_phone),
        "email":              df.get("email_address").apply(normalize_email),
        "program":            "sign_in",
        "event_name":         df.get("what_event_did_they_attend"),
        "newsletter_consent": df.get("do_you_consent_to_receiving_our_monthly_newsletter").apply(normalize_yes_no),
        "notes":              df.get("winter_weatherization_kit_interest").apply(
                                  lambda v: f"Winter kit interest: {v}" if pd.notna(v) else None),
        "source_file":        Path(path).name,
        "source_sheet":       "Sheet1",
    })

    addr_col = df.get("address")
    if addr_col is not None:
        out = _split_address(out, combined_col=addr_col)

    out = out.dropna(subset=["name"])
    return out


# ---------- Address / contact extraction helpers ----------

def _split_address(df, combined_col=None):
    """
    Populate street/city/state/zip from either a combined address column or existing separate columns
    """
    if combined_col is not None:
        parsed = combined_col.apply(_parse_combined_address)
        df["street"] = parsed.apply(lambda p: p[0])
        df["city"]   = parsed.apply(lambda p: p[1])
        df["state"]  = parsed.apply(lambda p: p[2])
        df["zip"]    = parsed.apply(lambda p: p[3])
    else:
        # Use whatever columns exist
        for col in ("street", "city", "state", "zip"):
            if col not in df.columns:
                df[col] = None

    df["city"]  = df["city"].apply(clean_city_full)
    df["state"] = df["state"].apply(normalize_state)
    df["zip"]   = df["zip"].apply(normalize_zip)
    return df


_ADDRESS_RE = re.compile(
    r"^(?P<street>.*?)[,\s]+(?P<city>[A-Za-z .'-]+?)[,\s]+"
    r"(?P<state>[A-Z]{2})[,\s]*(?P<zip>\d{5})?",
    re.IGNORECASE,
)


def _parse_combined_address(val):
    """
    Parse a free-text address into (street, city, state, zip).

    Only splits when the structure is obvious while ignoring trailing:
      - '123 Main St, Spooner, WI 12345'
      - 'PO Box 123, Spooner, WI'
      - '123 Main St, Spooner, WI 12345, USA'

    Returns (raw, None, None, None) if it can't confidently parse.
    """
    if pd.isna(val):
        return (None, None, None, None)

    s = str(val).strip()

    # Try strict: street, city, ST zip
    m = _ADDRESS_STRICT_RE.match(s)
    if m:
        return (
            m.group("street").strip(),
            m.group("city").strip(),
            m.group("state").strip().upper(),
            m.group("zip"),
        )

    # Try: street, city, ST
    m = _ADDRESS_NO_ZIP_RE.match(s)
    if m:
        return (
            m.group("street").strip(),
            m.group("city").strip(),
            m.group("state").strip().upper(),
            None,
        )

    # Couldn't parse confidently so keep the whole string as street for the last resort
    return (s, None, None, None)


def _extract_email(val):
    if pd.isna(val):
        return None
    m = _EMAIL_RE.search(str(val))
    return m.group(0).lower() if m else None

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

_PHONE_RE = re.compile(r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}")


def _extract_phone(val):
    if pd.isna(val):
        return None
    m = _PHONE_RE.search(str(val))
    return normalize_phone(m.group(0)) if m else None


# ---------- Upsert ----------

def upsert_program_participants(df, conn):
    """
    Upsert participants, keyed on (name, program, event_name).
    Updates non-null incoming values; inserts new rows.
    """
    inserted = 0
    updated = 0

    existing = pd.read_sql_query(
        "SELECT id, name, program, event_name FROM program_participants",
        conn,
    )
    existing_keys = {
        (row["name"], row["program"], row["event_name"]): row["id"]
        for _, row in existing.iterrows()
    }

    for _, row in df.iterrows():
        key = (row.get("name"), row.get("program"), row.get("event_name"))

        if key in existing_keys:
            rowid = existing_keys[key]
            update_cols, params = [], []
            for col in df.columns:
                if col in ("name", "program", "event_name"):
                    continue
                val = row[col]
                if pd.notna(val) and val != "":
                    update_cols.append(f"{col} = ?")
                    params.append(val)
            if update_cols:
                params.append(rowid)
                conn.execute(
                    f"UPDATE program_participants SET {', '.join(update_cols)} WHERE id = ?",
                    params,
                )
                updated += 1
        else:
            cols = list(df.columns)
            placeholders = ",".join(["?"] * len(cols))
            conn.execute(
                f"INSERT INTO program_participants ({','.join(cols)}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
            inserted += 1

    conn.commit()
    return inserted, updated

# ---------- Initiate ----------

# Export the table to a CSV file
def export_program_participants_table_to_csv(table_name, csv_path, db_path="wild_rivers.db"):
    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    df.to_csv(csv_path, index=False)
    print(f"Exported {len(df)} rows to {csv_path}")

# Create the table from the spreadsheets
def initiate_program_participants_table():
    files = [
        (RAW_DIR / "Winter Weatherization Kits FINAL.xlsx", load_winter_weatherization),
        (RAW_DIR / "Girls Build Taskforce Nomination (Responses).xlsx", load_girls_build),
        (RAW_DIR / "Raffle Entries.xlsx", load_raffle),
        (RAW_DIR / "Sign In Sheet Participants.xlsx", load_sign_in),
    ]

    with sqlite3.connect(DB_PATH) as conn:
        create_program_participants_table(conn)

        for path, loader in files:
            if not path.exists():
                print(f"  Skipping missing file: {path.name}")
                continue
            print(f"Loading {path.name}...")
            df = loader(path)
            print(f"  Parsed {len(df)} rows")
            ins, upd = upsert_program_participants(df, conn)
            print(f"  Inserted {ins}, updated {upd}")

        total = conn.execute("SELECT COUNT(*) FROM program_participants").fetchone()[0]
        print(f"\nTotal program_participants rows: {total}")

# Redo the table to fix the address issues
def redo_program_participants_table():
    with sqlite3.connect("wild_rivers.db") as conn:
        conn.execute("DELETE FROM program_participants")
        conn.commit()
        print("Cleared program_participants")
        initiate_program_participants_table()
        export_program_participants_table_to_csv("program_participants", "program_participants.csv")
