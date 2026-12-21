"""
One-time migration: apply city normalization to the live assets table.

Usage:
    python scripts/clean_assets_cities.py
"""
import sqlite3
import pandas as pd

from etl.normalize_city import clean_city_full


def main():
    with sqlite3.connect("wild_rivers.db") as conn:
        df = pd.read_sql_query(
            "SELECT rowid, city FROM assets WHERE city IS NOT NULL", conn
        )
        updates = [
            (clean_city_full(row["city"]), row["rowid"])
            for _, row in df.iterrows()
            if clean_city_full(row["city"]) != row["city"]
        ]
        print(f"Updating {len(updates)} rows")
        conn.executemany("UPDATE assets SET city = ? WHERE rowid = ?", updates)
        conn.commit()


if __name__ == "__main__":
    main()