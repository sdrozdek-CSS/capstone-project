"""
One-time migration: strip Excel junk from assets text columns.

Usage:
    python scripts/clean_assets_artifacts.py
"""
import sqlite3
import pandas as pd

from etl.clean import clean_text


COLUMNS = ["street", "notes", "city", "email", "phone", "company_name"]


def main():
    with sqlite3.connect("wild_rivers.db") as conn:
        df = pd.read_sql_query(f"SELECT rowid, {', '.join(COLUMNS)} FROM assets", conn)
        for col in COLUMNS:
            updates = [
                (clean_text(row[col]), row["rowid"])
                for _, row in df.iterrows()
                if clean_text(row[col]) != row[col]
            ]
            if updates:
                print(f"{col}: fixing {len(updates)} values")
                conn.executemany(
                    f"UPDATE assets SET {col} = ? WHERE rowid = ?", updates
                )
        conn.commit()


if __name__ == "__main__":
    main()