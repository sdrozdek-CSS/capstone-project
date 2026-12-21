# Configuration
"""
Assets table: loaders for QuickBooks and LGL exports.

The file loading and database writing operations are located here. Pure cleaning functions
are imported from etl.clean and etl.normalize_city.
"""
import sqlite3
from pathlib import Path

import pandas as pd

from etl.clean import (
    clean_column_names, strip_excel_artifacts, drop_empty_columns,
    normalize_state, normalize_zip, normalize_phone, normalize_email,
)
from etl.normalize_city import clean_city_full


DATA_DIR = Path("data/sample") # public version directory
DB_PATH = "wild_rivers.db"


# ---------- Schemas (which the GUI also uses) ----------

# The standard schema the wild_river database expects.
# Maps DB columns to see if they are required
STANDARD_SCHEMA = {
    # --- Identity ---
    "name":           ("Name", True, "identity"),
    "company_name":   ("Company Name", False, "identity"),
    "constituent_type": ("Constituent Type", False, "identity"),
    "lgl_id":         ("LGL ID", False, "identity"),

    # --- Location ---
    "street":         ("Street Address", False, "location"),
    "city":           ("City", False, "location"),
    "state":          ("State", False, "location"),
    "zip":            ("ZIP", False, "location"),

    # --- Contact ---
    "phone":          ("Phone", False, "contact"),
    "email":          ("Email", False, "contact"),

    # --- Giving ---
    "giving_status":  ("Giving Status", False, "giving"),
    "total_giving":   ("Total Giving", False, "giving"),
    "last_gift_date": ("Last Gift Date", False, "giving"),

    # --- Activity ---
    "notes":          ("Notes", False, "activity"),
    "background_info":("Background Info", False, "activity"),
    "groups":         ("Groups", False, "activity"),
    "primary_group":  ("Primary Group", False, "activity"),
    "total_vol_hours":("Total Volunteer Hours", False, "activity"),
    "attended_events_list": ("Attended Events", False, "activity"),

    # --- Relationships ---
    "related_name":   ("Related Name", False, "relationships"),
    "related_relationship": ("Related Relationship", False, "relationships"),
}

# Excel column names that likely match what is in the database
AUTO_GUESS_HINTS = {
    "name":           ["sort name", "sort_name", "name", "vendor", "sort"],
    "company_name":   ["employer_organization", "company", "organization", "org"],
    "constituent_type": ["constituent type", "contact type"],
    "lgl_id":         ["lgl constituent id", "lgl id"],
    "street":         ["street", "address", "addr"],
    "city":           ["pref city", "city", "town"],
    "state":          ["state", "province"],
    "zip":            ["zip_postal_code", "zip", "postal", "postcode"],
    "phone":          ["phone", "tel", "cell", "mobile"],
    "email":          ["email", "e-mail", "mail"],
    "giving_status":  ["giving status", "donor status"],
    "total_giving":   ["tg amount", "total giving", "amount"],
    "last_gift_date": ["last gift date", "last gift"],
    "notes":          ["notes", "note"],
    "background_info":["background info", "background"],
    "groups":         ["groups", "group"],
    "primary_group":  ["primary group"],
    "total_vol_hours":["total vol", "volunteer hours", "vol hours"],
    "attended_events_list": ["attended events", "events"],
    "related_name":   ["related name", "related:"],
    "related_relationship": ["related relationship"],
}


# ---------- Per-file loaders ----------

def load_vendors(path):
    df = pd.read_excel(path)
    df = clean_column_names(df)
    df = strip_excel_artifacts(df)

    out = pd.DataFrame({
        "source_file": "QUICKBOOK_VEND",
        "record_type": "vendor",
        "name": df.get("vendor"),
        "company_name": df.get("company_name"),
        "street": df.get("street_address"),
        "city": df.get("city").apply(clean_city_full),
        "state": df.get("state").apply(normalize_state),
        "zip": df.get("zip").apply(normalize_zip),
        "phone": df.get("phone").apply(normalize_phone),
        "email": df.get("email").apply(normalize_email),
    })
    return out.dropna(subset=["name"])


def load_customers(path):
    # Quickbook customer file
    df = pd.read_excel(path)
    df = clean_column_names(df)
    df = strip_excel_artifacts(df)

    out = pd.DataFrame({
        "source_file": "QUICKBOOK_CUST",
        "record_type": "customer",
        "name": df.get("name"),
        "company_name": df.get("company_name"),
        "street": df.get("street_address"),
        "city": df.get("city"),
        "state": df.get("state").apply(normalize_state),
        "zip": df.get("zip").apply(normalize_zip),
        "phone": df.get("phone").apply(normalize_phone),
        "email": df.get("email").apply(normalize_email),
    })
    return out.dropna(subset=["name"])


def load_lgl(path):
    # LGL (Little Green Light) Excel file
    df = pd.read_excel(path)
    df = clean_column_names(df)
    df = strip_excel_artifacts(df)
    df = drop_empty_columns(df, threshold=0.95)

    out = pd.DataFrame({
        # Identity
        "source_file": "LGL1",
        "record_type": "constituent",
        "lgl_id": df.get("lgl_constituent_id"),
        "external_id": df.get("external_constituent_id"),
        "constituent_type": df.get("constituent_type"),
        "first_name": df.get("first_name"),
        "last_name": df.get("last_name"),
        "name": df.get("sort_name"),

        # Location
        "street": df.get("pref_street"),
        "city": df.get("pref_city"),
        "state": df.get("pref_state_province").apply(normalize_state),
        "zip": df.get("pref_zip_postal_code").apply(normalize_zip),
        "email": df.get("pref_email").apply(normalize_email),
        "phone": df.get("pref_phone").apply(normalize_phone),

        # Giving status
        "giving_status": df.get("giving_status"),
        "total_giving": df.get("tg_amount"),
        "first_gift_date": df.get("first_gift_date"),
        "last_gift_date": df.get("last_gift_date"),
        "largest_gift_amount": df.get("largest_gift_amount"),
        "consecutive_years_giving": df.get("consecutive_years_of_giving"),

        # Activity (answers "what did they do?")
        "notes": df.get("notes"),
        "background_info": df.get("background_info"),
        "contact_report_list": df.get("contact_report_list"),
        "last_contact": df.get("last_contact_rpt"),
        "contact_type": df.get("contact_type"),
        "primary_group": df.get("primary_group"),
        "groups": df.get("groups"),
        "total_vol_hours": df.get("total_vol_hours"),
        "committed_vol_hours": df.get("committed_vol_hours"),
        "completed_vol_hours": df.get("completed_vol_hours"),
        "attended_events_list": df.get("attended_events_list"),
        "event_name": df.get("event_name"),
        "event_rsvp": df.get("event_rsvp"),

        # Relationship metadata (for network analysis)
        "relationship_summary": df.get("relationship_s_summary"),
        "related_lgl_id": df.get("related_lgl_id"),
        "related_name": df.get("related_name"),
        "related_relationship": df.get("related_relationship"),

        # Relationship quality
        "interest": df.get("interest"),
        "capacity": df.get("capacity"),
        "stewards": df.get("stewards"),
    })

    out = out.dropna(subset=["lgl_id"])
    return out


def load_all(data_dir):
    loaders = {
        "lgl_example.xlsx": load_lgl,
    }
    frames = []
    for filename, loader in loaders.items():
        path = data_dir / filename
        if not path.exists():
            print(f"  Skipping missing file: {filename}")
            continue
        print(f"  Loading {filename}...")
        df = loader(path)
        print(f"    -> {len(df)} rows, {len(df.columns)} columns")
        frames.append(df)
    return pd.concat(frames, ignore_index=True, sort=False)


def write_to_sqlite(df, db_path):
    with sqlite3.connect(db_path) as conn:
        df.to_sql("assets", conn, if_exists="replace", index=False)
        conn.execute("""
            CREATE VIEW IF NOT EXISTS asset_locations AS
            SELECT source_file, record_type, name, company_name,
                   street, city, state, zip, phone, email
            FROM assets
            WHERE street IS NOT NULL OR city IS NOT NULL
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_assets_state ON assets(state)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_assets_zip ON assets(zip)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_assets_type ON assets(record_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_assets_name ON assets(name)")
        conn.commit()
    print(f"Wrote {len(df)} rows to {db_path}")


# ---------- Entry points ----------

def original_database_creator():
    print("Loading raw data...")
    df = load_all(DATA_DIR)
    print(f"\nTotal records: {len(df)}")
    print(df["record_type"].value_counts())
    write_to_sqlite(df, DB_PATH)
    print("\nDone.")


def export_assets_table_to_csv(table_name="assets", csv_path="assets.csv", db_path=DB_PATH):
    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    df.to_csv(csv_path, index=False, quoting=1)  # QUOTE_ALL
    print(f"Exported {len(df)} rows to {csv_path}")
