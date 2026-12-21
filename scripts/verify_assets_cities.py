# Check that known problem cities are gone from assets.
import sqlite3
import pandas as pd

PROBLEM_CITIES = [
    'minneapolis','hopkins' # simplified for the public version
]

def main():
    with sqlite3.connect("wild_rivers.db") as conn:
        df = pd.read_sql_query(
            f"SELECT city, COUNT(*) AS n FROM assets "
            f"WHERE LOWER(city) IN ({','.join(['?']*len(PROBLEM_CITIES))}) "
            f"GROUP BY city",
            conn,
            params=PROBLEM_CITIES,
        )
    if df.empty:
        print("✅ No known problem cities remain.")
    else:
        print("❌ Remaining problem cities:")
        print(df)


if __name__ == "__main__":
    main()