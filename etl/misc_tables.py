# Creates the 'partnerships' table from spreadsheets with limited usabilty in Tableau
# File name leaves ambiguity for what it does; consider renaming or removing
import sqlite3
from pathlib import Path

from etl.clean import *
from etl.normalize_city import clean_city_column, ABBREVIATIONS
from gui.add_file import upsert_rows

DB_PATH = Path("wild_rivers.db")


def create_partnerships_table(conn):
    # Create the 'partnerships' table if it doesn't exist.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS partnerships (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            -- Who
            entity TEXT NOT NULL,
            contact_name TEXT,
            contact_position TEXT,
            stakeholder_group TEXT,
            stakeholder_subgroup TEXT,

            -- Where / when
            region TEXT,
            formed_date TEXT,

            -- Relationship quality
            relevance TEXT,
            relevance_description TEXT,
            current_engagement TEXT,
            desired_engagement TEXT,
            current_method TEXT,
            proposed_method TEXT,
            shared_groups TEXT,

            -- Notes
            achievements TEXT,
            notes TEXT,
            partner_status TEXT, 

            -- Provenance
            source_file TEXT,
            source_sheet TEXT,
            loaded_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_partnerships_entity
        ON partnerships(entity)
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_partnerships_region
        ON partnerships(region)
    """)
    conn.commit()
    print("Created partnerships table")

def load_partnership_matrix(path):
    # Load the Partnership Mapping Matrix into a single DataFrame.
    frames = []

    for sheet_name, partner_status in [
        ("Existing Partners", "existing"),
        ("New Partners", "new"),
    ]:
        # skip rows = 1 because row 1 is the instruction block
        df = pd.read_excel(path, sheet_name=sheet_name, skiprows=1)

        # Normalize column names
        df.columns = (
            df.columns.astype(str).str.strip().str.lower()
            .str.replace(r"[^\w]+", "_", regex=True).str.strip("_")
        )

        # Map to the schema
        out = pd.DataFrame({
            "entity":              df.get("entity_organization_business_name"),
            "contact_name":        df.get("point_of_contact_position"),
            "contact_position":    None,
            "stakeholder_group":   df.get("stakeholder_group"),
            "stakeholder_subgroup":df.get("specify_stakeholder_group_where_applicable"),
            "region":              df.get("region"),
            "formed_date":         df.get("when_partnership_was_formed"),
            "relevance":           df.get("level_of_relevance_of_partner_to_our_work"),
            "relevance_description": df.get("describe_relevance_to_our_work"),
            "current_engagement":  df.get("current_degree_of_engagement"),
            "desired_engagement":  df.get("desired_degree_of_engagement"),
            "current_method":      df.get("current_engagement_method_s"),
            "proposed_method":     df.get("proposed_enhanced_engagement_method_s"),
            "shared_groups":       df.get("known_groups_committees_etc_they_are_engaged_in"),
            "achievements":        df.get("notes_about_overall_results_and_achievements_of_partnership"),
            "notes":               df.get("additional_notes_about_this_partner_including_recommended_changes_to_the_relationship"),
            "source_file":         Path(path).name,
            "source_sheet":        sheet_name,
        })

        # Add partner status
        out["partner_status"] = partner_status
        frames.append(out)

    combined = pd.concat(frames, ignore_index=True)
    return combined.dropna(subset=["entity"])

def upsert_partnerships(df, conn):

    # Upsert partnership rows, keyed on (entity, source_sheet).
    # Updates non-null incoming values; inserts new entities.

    inserted = 0
    updated = 0

    existing = pd.read_sql_query(
        "SELECT id, entity, source_sheet FROM partnerships", conn
    )
    existing_keys = {
        (row["entity"], row["source_sheet"]): row["id"]
        for _, row in existing.iterrows()
    }

    for _, row in df.iterrows():
        key = (row["entity"], row["source_sheet"])

        if key in existing_keys:
            rowid = existing_keys[key]
            update_cols = []
            params = []
            for col in df.columns:
                if col in ("entity", "source_sheet"):
                    continue
                val = row[col]
                if pd.notna(val) and val != "":
                    update_cols.append(f"{col} = ?")
                    params.append(val)
            if update_cols:
                params.append(rowid)
                conn.execute(
                    f"UPDATE partnerships SET {', '.join(update_cols)} WHERE id = ?",
                    params,
                )
                updated += 1
        else:
            cols = list(df.columns)
            placeholders = ",".join(["?"] * len(cols))
            conn.execute(
                f"INSERT INTO partnerships ({','.join(cols)}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
            inserted += 1

    conn.commit()
    return inserted, updated

 # Quick function to test a completed database
def test_database_wild_rivers_partnerships_table():
    conn = sqlite3.connect("wild_rivers.db")
    cursor = conn.cursor()

    # Modify this SQL query if you want to test something else
    cursor.execute("SELECT * FROM partnerships")
    rows = cursor.fetchall()

    for row in rows:
        print(row)

    conn.commit()
    conn.close()

def export_partnerships_table_to_csv(table_name, csv_path, db_path="wild_rivers.db"):
    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    df.to_csv(csv_path, index=False)
    print(f"Exported {len(df)} rows to {csv_path}")

def initialize_partnerships_table():
    matrix_path = "data/raw/Partnership Mapping Matrix.xlsx"

    with sqlite3.connect(DB_PATH) as conn:
        # Command to drop table was used for troubleshooting
        conn.execute("DROP TABLE IF EXISTS partnerships")
        conn.commit()

        create_partnerships_table(conn)

        print(f"Loading {matrix_path}...")
        df = load_partnership_matrix(matrix_path)
        print(f"  Parsed {len(df)} rows")

        inserted, updated = upsert_partnerships(df, conn)
        print(f"  Inserted {inserted}, updated {updated}")

        total = conn.execute("SELECT COUNT(*) FROM partnerships").fetchone()[0]
        print(f"Total partnerships in table: {total}")

# Churches.xlsx — 5 sheets, same schema, sheet name = county
def load_churches():
    path = "data/raw/Churches.xlsx"
    with sqlite3.connect(DB_PATH) as conn:
        xls = pd.ExcelFile(path)
        frames = []
        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            df = clean_column_names(df)
            df = strip_excel_artifacts(df)
            out = pd.DataFrame({
                "source_file": Path(path).name,
                "record_type": "church",
                "name": df.get("organization_name"),
                "street": df.get("address"),
                "city": df.get("city"),
                "state": df.get("state").apply(normalize_state),
                "zip": df.get("zip_code").apply(normalize_zip),
                "email": df.get("email").apply(normalize_email),
                "notes": f"County: {sheet_name}",
            })
            frames.append(out)
        combined = pd.concat(frames, ignore_index=True).dropna(subset=["name"])
        combined["city"] = clean_city_column(combined["city"])
        return upsert_rows(combined, conn, df)

# Churches pt 2.xlsx — no headers, same layout as the other churches file otherwise
def load_churches_pt2():
    path = "data/raw/Churches2.xlsx"
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_excel(path, header=None)
        df.columns = ["name", "street", "city", "state", "zip"]
        out = pd.DataFrame({
            "source_file": Path(path).name,
            "record_type": "church",
            "name": df["name"],
            "street": df["street"],
            "city": clean_city_column(df["city"]),
            "state": df["state"].apply(normalize_state),
            "zip": df["zip"].apply(normalize_zip),
        }).dropna(subset=["name"])
        return upsert_rows(out, conn, df)
