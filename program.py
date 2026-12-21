"""
CIS 4109-Capstone Project
"""
from etl.assets_table import original_database_creator
from gui.add_file import *

def query_wild_rivers_database(table='assets'):
    with sqlite3.connect("wild_rivers.db") as conn:
        query = conn.execute(f"SELECT * FROM {table} WHERE state = 'MN'")
    conn.commit()
    rows = query.fetchall()
    for row in rows:
        print(row)

def count_all_table_rows():
    conn = sqlite3.connect("wild_rivers.db")
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%';")
    tables = [row[0] for row in cursor.fetchall()]
    total = 0

    for table in tables:
        cursor.execute(f'SELECT COUNT(*) FROM "{table}";')
        count = cursor.fetchone()[0]
        total += count
        print(f"{table}: {count}")

    print(f"Total number of rows in the database: {total}")

    conn.close()

def initiate_gui():
    count_all_table_rows()
    root = tk.Tk()
    app = AddFileApp(root)
    root.mainloop()

def main():
    initiate_gui()

if __name__ == "__main__":
    main()
