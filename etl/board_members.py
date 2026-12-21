"""
Board members table: loads board and staff contact data.

Usage:
  python etl/board_members.py
"""
import sqlite3
from pathlib import Path

import pandas as pd

from etl.clean import (
    clean_column_names,
    strip_excel_artifacts,
    normalize_email,
    normalize_phone,
)

DB_PATH = Path("wild_rivers.db")
RAW_DIR = Path("data/raw")


# ---------- Table creation ----------

def create_board_members_table(conn):
    """Create board_members and board_committees tables."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS board_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            -- Identity
            name TEXT NOT NULL,
            board_class TEXT,          -- '2025', '2026', '2027' (term start year)
            job_title TEXT,

            -- Contact
            email TEXT,
            cell_phone TEXT,
            work_phone TEXT,

            -- Location
            home_address TEXT,
            work_address TEXT,

            -- Role
            officers TEXT,             -- titles like 'President' or 'Secretary'
            committees TEXT,           -- comma-separated summary
            orientation TEXT,          -- completed?

            -- Provenance
            source_file TEXT,
            source_sheet TEXT,
            loaded_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS board_committees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_name TEXT NOT NULL,
            committee TEXT NOT NULL,
            role TEXT,                 -- 'Chair', 'Member', 'Guest'
            term_year TEXT,
            source_file TEXT,
            source_sheet TEXT,
            loaded_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_board_members_name
        ON board_members(name)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_board_committees_member
        ON board_committees(member_name)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_board_committees_committee
        ON board_committees(committee)
    """)
    conn.commit()
    print("Created board_members and board_committees tables")


# ---------- Loaders ----------

def load_board_contact_info(path):
    """
    Load the 'Contact Info' sheet into a board_members DataFrame.

    Source columns:
      NAME, BOARD CLASS/JOB TITLE, Term End, Current Term,
      CELL PHONE, WORK PHONE, PREFERRED EMAIL ADDRESS,
      HOME ADDRESS, WORK ADDRESS, COMMITTEES (*CHAIRS),
      OFFICERS, Conflict of Interest Form ('25), Orientation
    """
    df = pd.read_excel(path, sheet_name="Contact Info")
    df = clean_column_names(df)
    df = strip_excel_artifacts(df)

    out = pd.DataFrame({
        "name":         df.get("name"),
        "board_class":  df.get("board_class_job_title"),
        "job_title":    df.get("board_class_job_title"),
        "email":        df.get("preferred_email_address").apply(normalize_email),
        "cell_phone":   df.get("cell_phone").apply(normalize_phone),
        "work_phone":   df.get("work_phone").apply(normalize_phone),
        "home_address": df.get("home_address"),
        "work_address": df.get("work_address"),
        "committees":   df.get("committees_chairs"),
        "officers":     df.get("officers"),
        "orientation":  df.get("orientation"),
        "source_file":  Path(path).name,
        "source_sheet": "Contact Info",
    })

    out = out.dropna(subset=["name"])
    return out


def load_board_committees(path):
    """
    Load the related sheet into board_committees.

    That sheet has a different layout: rows for board members, then a
    block at the bottom listing each committee and its members. The table uses
    the bottom block to build one row per (member, committee, role).
    """
    df = pd.read_excel(path, sheet_name="2025 Committee Assignments", header=None)
    df = strip_excel_artifacts(df)

    rows = []

    # Bottom block: committee headers in one row, members below
    # Find the row where the committee names appear
    committee_row = None
    for i in range(len(df)):
        row_vals = [str(v).strip() for v in df.iloc[i].tolist() if pd.notna(v)]
        if any("committee" in v.lower() or v in (
            "Resource Development", "Strategic Planning", "Finance",
            "Personnel", "Governance", "Executive Committee",
        ) for v in row_vals):
            committee_row = i
            break

    if committee_row is None:
        print("  Warning: could not locate committee header row")
        return pd.DataFrame()

    committee_names = [
        str(v).strip() for v in df.iloc[committee_row].tolist() if pd.notna(v)
    ]

    # Each column below the header is one committee; walk its members
    for col_idx, committee in enumerate(committee_names):
        for r in range(committee_row + 1, len(df)):
            val = df.iloc[r, col_idx]
            if pd.isna(val):
                continue
            s = str(val).strip()
            if not s or s.lower() in ("nan", "* chair of committee"):
                continue

            role = "Member"
            if s.endswith("*"):
                role = "Chair"
                s = s.rstrip("*").strip()
            elif " - guest" in s.lower():
                role = "Guest"
                s = s.replace(" - Guest", "").replace(" - guest", "").strip()
            elif s.lower().startswith("chair"):
                role = "Chair"
                # e.g. "Chair - Lisa Davis *"
                s = s.split("-", 1)[-1].strip().rstrip("*").strip()

            rows.append({
                "member_name": s,
                "committee":   committee,
                "role":        role,
                "term_year":   "2025",
                "source_file": Path(path).name,
                "source_sheet": "2025 Committee Assignments",
            })

    return pd.DataFrame(rows)


# ---------- Upsert ----------

def upsert_board_members(df, conn):
    # Upsert board members, keyed on name
    inserted = updated = 0
    existing = pd.read_sql_query(
        "SELECT id, name FROM board_members", conn
    )
    existing_keys = {row["name"]: row["id"] for _, row in existing.iterrows()}

    for _, row in df.iterrows():
        key = row["name"]
        if key in existing_keys:
            rowid = existing_keys[key]
            update_cols, params = [], []
            for col in df.columns:
                if col == "name":
                    continue
                val = row[col]
                if pd.notna(val) and val != "":
                    update_cols.append(f"{col} = ?")
                    params.append(val)
            if update_cols:
                params.append(rowid)
                conn.execute(
                    f"UPDATE board_members SET {', '.join(update_cols)} WHERE id = ?",
                    params,
                )
                updated += 1
        else:
            cols = list(df.columns)
            placeholders = ",".join(["?"] * len(cols))
            conn.execute(
                f"INSERT INTO board_members ({','.join(cols)}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
            inserted += 1

    conn.commit()
    return inserted, updated


def upsert_board_committees(df, conn):
    # Upsert committee assignments, keyed on (member_name, committee, term_year)
    if df.empty:
        return 0, 0

    inserted = updated = 0
    existing = pd.read_sql_query(
        "SELECT id, member_name, committee, term_year FROM board_committees", conn
    )
    existing_keys = {
        (row["member_name"], row["committee"], row["term_year"]): row["id"]
        for _, row in existing.iterrows()
    }

    for _, row in df.iterrows():
        key = (row["member_name"], row["committee"], row["term_year"])
        if key in existing_keys:
            rowid = existing_keys[key]
            conn.execute(
                "UPDATE board_committees SET role = ?, source_file = ?, source_sheet = ? WHERE id = ?",
                (row["role"], row["source_file"], row["source_sheet"], rowid),
            )
            updated += 1
        else:
            cols = list(df.columns)
            placeholders = ",".join(["?"] * len(cols))
            conn.execute(
                f"INSERT INTO board_committees ({','.join(cols)}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
            inserted += 1

    conn.commit()
    return inserted, updated


# ---------- Initiate ----------

def initiate_board_members_table():
    path = RAW_DIR / "Coalition for Home Repair Board & Staff Contact Info 2025.xlsx"

    if not path.exists():
        print(f"Missing file: {path}")
        return

    with sqlite3.connect(DB_PATH) as conn:
        create_board_members_table(conn)

        print(f"Loading {path.name} (Contact Info sheet)...")
        members = load_board_contact_info(path)
        print(f"  Parsed {len(members)} members")
        ins, upd = upsert_board_members(members, conn)
        print(f"  Inserted {ins}, updated {upd}")

        print(f"Loading {path.name} (Committee Assignments sheet)...")
        committees = load_board_committees(path)
        print(f"  Parsed {len(committees)} committee assignments")
        ins, upd = upsert_board_committees(committees, conn)
        print(f"  Inserted {ins}, updated {upd}")

        m_total = conn.execute("SELECT COUNT(*) FROM board_members").fetchone()[0]
        c_total = conn.execute("SELECT COUNT(*) FROM board_committees").fetchone()[0]
        print(f"\nTotal board_members: {m_total}")
        print(f"Total board_committees: {c_total}")

def export_board_members_table_to_csv(table_name, csv_path, db_path="wild_rivers.db"):
    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    df.to_csv(csv_path, index=False)
    print(f"Exported {len(df)} rows to {csv_path}")