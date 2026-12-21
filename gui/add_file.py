import sqlite3
import tkinter as tk
import csv
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

from etl.assets_table import AUTO_GUESS_HINTS, DB_PATH
from etl.clean import *
from etl.db import delete_by_source_file
from gui.table_schemas import TABLE_SCHEMAS

def upsert_rows(conn, table, df):
    """
    Generic upsert into the selected table, keyed on the first column of df
    (or on 'name'/'entity' if present).

    Updates non-null incoming values; inserts new rows.
    Moved out of class to module level to resolve scope issue
    Might move the function to etl folder with other helper functions
    (11/22/26) All tables are selectable in the GUI
    """
    # Determine the key column
    if "name" in df.columns:
        key_col = "name"
    elif "entity" in df.columns:
        key_col = "entity"
    else:
        key_col = df.columns[0]

    existing = pd.read_sql_query(
        f"SELECT rowid AS _rowid, {key_col} FROM {table}", conn
    )
    existing_keys = {
        row[key_col]: row["_rowid"]
        for _, row in existing.iterrows()
        if pd.notna(row[key_col])
    }

    inserted = updated = 0
    for _, row in df.iterrows():
        key = row.get(key_col)
        if pd.isna(key):
            continue

        if key in existing_keys:
            rowid = existing_keys[key]
            update_cols, params = [], []
            for col in df.columns:
                if col == key_col:
                    continue
                val = row[col]
                if pd.notna(val) and val != "":
                    update_cols.append(f"{col} = ?")
                    params.append(val)
            if update_cols:
                params.append(rowid)
                conn.execute(
                    f"UPDATE {table} SET {', '.join(update_cols)} WHERE rowid = ?",
                    params,
                )
                updated += 1
        else:
            cols = list(df.columns)
            placeholders = ",".join(["?"] * len(cols))
            conn.execute(
                f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})",
                [row[c] for c in cols],
            )
            inserted += 1

    conn.commit()
    return inserted, updated

# GUI to add another Excel file to the wild rivers DB
# Selecting a file loads a preview into the main window

def export_table_to_csv(table_name, db_path="wild_rivers.db"):
    #Export the given table to <table_name>.csv in the project root.
    csv_path = f"{table_name}.csv"

    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)

    df.to_csv(csv_path, index=False, quoting=csv.QUOTE_ALL)
    print(f"Exported {len(df)} rows from {table_name} to {csv_path}")
    return csv_path, len(df)


def open_about_menu():
    messagebox.showinfo(
        "About",
        "Wild Rivers Asset Manager\n"
        "Version 0.2\n\n"
        "Built for Wild Rivers Habitat for Humanity\n"
        "CIS 4109 Capstone — Stefan Drozdek & Aryanna DeWitt",
    )

# Uses 'table_schema.py' to match columns in the GUI
# 12/7/2026 - Noticed an issue where mapping was off
def _auto_guess(db_field, columns):
    #Guess which Excel column maps to a standard field
    hints = AUTO_GUESS_HINTS.get(db_field, [])
    if not hints or len(columns) == 0:
        return ""

    # 1. Exact match (case-insensitive) wins
    for col in columns:
        if str(col).lower().strip() == db_field:
            return col

    # 2. Exact match against any hint
    for col in columns:
        col_lower = str(col).lower().strip()
        for hint in hints:
            if col_lower == hint:
                return col

    # 3. Substring match — but only if the hint is at least 3 chars
    #    and the column name isn't much longer than the hint
    for col in columns:
        col_lower = str(col).lower()
        for hint in hints:
            if len(hint) >= 3 and hint in col_lower:
                # Avoid matching 'name' inside 'lgl_constituent_id' —
                # prefer columns whose length is close to the hint
                if len(col_lower) <= len(hint) + 8:
                    return col

    return ""

class AddFileApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Add Excel File to the Wild Rivers Database")
        self.root.geometry("900x600")

        self.df = None
        self.file_path = None
        self.mapping_vars = {}
        self.last_import = None  # For deleting the last entry: dict: {"table": ..., "source_file": ..., "count": ...}
        self._build_ui()

    def _build_ui(self):
        # --- Menu bar ---
        menubar = tk.Menu(self.root)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Add Row Manually...", command=self.open_add_row_dialog)
        file_menu.add_separator()
        file_menu.add_command(
            label="Undo Last Import",
            command=self._undo_last_import,
            state="disabled",  # enabled after first successful import
        )
        file_menu.add_separator()
        self.undo_menu_index = file_menu.index("end")
        file_menu.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=file_menu)
        self.file_menu = file_menu

        edit_menu = tk.Menu(menubar, tearoff=0)
        edit_menu.add_command(label="Refresh Preview", command=self._refresh_preview)
        menubar.add_cascade(label="Edit", menu=edit_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label='About', command=open_about_menu)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.root.config(menu=menubar)

        top = ttk.Frame(self.root, padding=10)
        top.pack(fill="x")

        # --- Table selector ---
        table_frame = ttk.Frame(self.root, padding=(10, 10, 10, 0))
        table_frame.pack(fill="x")

        ttk.Label(table_frame, text="Target table:").pack(side="left", padx=(0, 8))

        self.table_var = tk.StringVar(value="assets")
        table_combo = ttk.Combobox(
            table_frame,
            textvariable=self.table_var,
            values=list(TABLE_SCHEMAS.keys()),
            state="readonly",
            width=30,
        )
        table_combo.pack(side="left")
        table_combo.bind("<<ComboboxSelected>>", self._on_table_change)

        # --- Existing file picker (unchanged) ---
        ttk.Button(top, text="Choose an Excel File >>", command=self.pick_file).pack(side="left")
        self.file_label = ttk.Label(top, text="No file selected", foreground="gray")
        self.file_label.pack(side="left", padx=10)

        # Middle: preview
        preview_frame = ttk.LabelFrame(self.root, text="Preview (first 10 rows)", padding=10)
        preview_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # --- Search bar ---
        search_bar = ttk.Frame(preview_frame)
        search_bar.pack(fill="x", pady=(0, 6))

        ttk.Label(search_bar, text="Search:").pack(side="left", padx=(0, 6))

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._filter_preview())

        search_entry = ttk.Entry(search_bar, textvariable=self.search_var, width=40)
        search_entry.pack(side="left")

        # Clear button
        ttk.Button(
            search_bar,
            text="Clear",
            command=lambda: self.search_var.set(""),
        ).pack(side="left", padx=(6, 0))

        # Row count label (updated by _filter_preview)
        self.preview_count_label = ttk.Label(search_bar, text="", foreground="gray")
        self.preview_count_label.pack(side="left", padx=(10, 0))

        # --- Tree + scrollbars ---
        tree_container = ttk.Frame(preview_frame)
        tree_container.pack(fill="both", expand=True)

        self.preview_tree = ttk.Treeview(
            tree_container, show="headings", height=10, selectmode="browse"
        )
        vsb = ttk.Scrollbar(tree_container, orient="vertical", command=self.preview_tree.yview)
        hsb = ttk.Scrollbar(tree_container, orient="horizontal", command=self.preview_tree.xview)
        self.preview_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.preview_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        tree_container.rowconfigure(0, weight=1)
        tree_container.columnconfigure(0, weight=1)

        # Bottom: column mapping
        map_frame = ttk.LabelFrame(self.root, text="Column Mapping", padding=10)
        map_frame.pack(fill="x", padx=10, pady=5)

        self.mapping_frame = map_frame

        # Action buttons
        action_frame = ttk.Frame(self.root, padding=10)
        action_frame.pack(fill="x")

        ttk.Button(
            action_frame,
            text="Export to CSV",
            command=self._export_selected_table,
        ).pack(side="right")

        ttk.Button(action_frame, text="Load into Database", command=self.load_into_db).pack(side="right")
        self.status_label = ttk.Label(action_frame, text="Ready", foreground="gray")
        self.status_label.pack(side="left")

        # Scrollable mapping area
        container = ttk.Frame(self.root)
        container.pack(fill="both", expand=True, padx=10, pady=5)

        canvas = tk.Canvas(container, height=300)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        self.mapping_frame = ttk.LabelFrame(canvas, text="Column Mapping", padding=10)

        self.mapping_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=self.mapping_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    # File picking and preview

    def pick_file(self):
        path = filedialog.askopenfilename(
            title="Select Excel File",
            filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")],
        )
        if not path:
            return

        self.file_path = Path(path)
        self.file_label.config(text=str(self.file_path), foreground="black")

        try:
            raw = pd.read_excel(self.file_path)
            raw = clean_column_names(raw)
            raw = strip_excel_artifacts(raw)
            self.df = raw
        except Exception as e:
            messagebox.showerror("Error reading file", str(e))
            return

        # Clear any previous search
        self.search_var.set("")

        self._show_preview()
        self._build_mapping_ui()
        self.status_label.config(
            text=f"Loaded {len(self.df)} rows, {len(self.df.columns)} columns",
            foreground="black",
        )

    def _on_table_change(self, event=None):
        # Reset the file/mapping state when the target table changes
        self.df = None
        self.file_path = None
        self.file_label.config(text="No file selected", foreground="gray")
        self.mapping_vars = {}

        # Clear search
        if hasattr(self, "search_var"):
            self.search_var.set("")

        # Clear preview
        for item in self.preview_tree.get_children():
            self.preview_tree.delete(item)
        self.preview_tree["columns"] = ()

        # Clear mapping widgets
        for widget in self.mapping_frame.winfo_children():
            widget.destroy()

        self.status_label.config(
            text=f"Target table: {self.table_var.get()}",
            foreground="black",
        )

    def open_add_row_dialog(self):
        from gui.add_row_dialog import AddRowDialog
        table = self.table_var.get()
        dialog = AddRowDialog(self.root, table=table)
        self.root.wait_window(dialog)

        if dialog.result is None:
            return

        row_df = pd.DataFrame([dialog.result])
        row_df["source_file"] = "manual_entry"
        row_df = clean_assets_dataframe(row_df)

        try:
            with sqlite3.connect(DB_PATH) as conn:
                inserted, updated = upsert_rows(conn, table, row_df)
        except Exception as e:
            messagebox.showerror("Database error", str(e))
            return

        messagebox.showinfo("Row added", f"[{table}] Inserted {inserted}, updated {updated}.")
        self.status_label.config(text=f"Manually added to {table}", foreground="green")

    def _show_preview(self):
        # Clear the tree
        for item in self.preview_tree.get_children():
            self.preview_tree.delete(item)

        if self.df is None:
            self.preview_tree["columns"] = ()
            self.preview_count_label.config(text="")
            return

        cols = list(self.df.columns)
        self.preview_tree["columns"] = cols

        # Compute column widths from the FULL dataset so they don't
        # jump around when the user filters.
        for col in cols:
            header_width = len(str(col))
            max_val_width = max(
                (len(str(v)) for v in self.df[col].head(50).tolist() if pd.notna(v)),
                default=0,
            )
            char_width = max(header_width, max_val_width)
            width = min(max(char_width * 7 + 20, 80), 300)

            self.preview_tree.heading(col, text=str(col))
            self.preview_tree.column(
                col, width=width, minwidth=60, anchor="w", stretch=False,
            )

        # Render filtered rows (limit to 10 in the tree to keep it fast)
        filtered = self._filtered_df()
        preview_rows = filtered.head(10)

        for _, row in preview_rows.iterrows():
            values = ["" if pd.isna(v) else str(v) for v in row]
            self.preview_tree.insert("", "end", values=values)

        # Update the count label
        total = len(self.df)
        shown = len(filtered)
        if shown == total:
            self.preview_count_label.config(text=f"{total} rows")
        else:
            self.preview_count_label.config(text=f"{shown} of {total} rows")

    # Column Mapping

    def _build_mapping_ui(self):
        for widget in self.mapping_frame.winfo_children():
            widget.destroy()

        self.mapping_vars = {}
        excel_cols = [""] + list(self.df.columns)

        schema = TABLE_SCHEMAS[self.table_var.get()]

        categories = {}
        for db_field, (label, required, category) in schema.items():
            categories.setdefault(category, []).append((db_field, label, required))

        row = 0
        for category, fields in categories.items():
            ttk.Label(
                self.mapping_frame,
                text=category.title(),
                font=("TkDefaultFont", 10, "bold"),
            ).grid(row=row, column=0, columnspan=4, sticky="w", pady=(8, 2))
            row += 1

            for i, (db_field, label, required) in enumerate(fields):
                col = (i % 2) * 2
                if i > 0 and i % 2 == 0:
                    row += 1

                label_text = f"{label}{' *' if required else ''}"
                ttk.Label(self.mapping_frame, text=label_text).grid(
                    row=row, column=col, sticky="e", padx=5, pady=3
                )
                var = tk.StringVar()
                var.set(_auto_guess(db_field, self.df.columns))
                combo = ttk.Combobox(
                    self.mapping_frame, textvariable=var, values=excel_cols,
                    state="readonly", width=25,
                )
                combo.grid(row=row, column=col + 1, sticky="w", padx=5, pady=3)
                self.mapping_vars[db_field] = var

            row += 1

    # Gives additional options for CSV files like export location

    def _export_selected_table(self):
        table = self.table_var.get()

        # Insurance for future program functionality
        if table not in TABLE_SCHEMAS:
            messagebox.showerror("Export error", f"Unknown table: {table}")
            return

        csv_path = filedialog.asksaveasfilename(
            title=f"Save {table} as CSV",
            defaultextension=".csv",
            initialfile=f"{table}.csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not csv_path:
            return  # user canceled

        try:
            with sqlite3.connect(DB_PATH) as conn:
                df = pd.read_sql_query(f"SELECT * FROM {table}", conn)
            df.to_csv(csv_path, index=False, quoting=csv.QUOTE_ALL)
        except Exception as e:
            messagebox.showerror("Export error", str(e))
            return

        messagebox.showinfo(
            "Export complete",
            f"Exported {len(df)} rows from '{table}' to {csv_path}.",
        )
        self.status_label.config(
            text=f"Exported {table} → {csv_path}",
            foreground="green",
        )

    # Loading into the Database

    def load_into_db(self):
        if self.df is None:
            messagebox.showwarning("No file", "Please choose an Excel file first.")
            return

        table = self.table_var.get()
        schema = TABLE_SCHEMAS[table]

        # Validate required fields
        for db_field, (label, required, _) in schema.items():
            if required and not self.mapping_vars[db_field].get():
                messagebox.showerror(
                    "Missing mapping",
                    f"Required field '{label}' has no column mapped.",
                )
                return

        # Build output DataFrame from the mapping
        out = pd.DataFrame()
        for db_field in schema:
            src_col = self.mapping_vars[db_field].get()
            if src_col and src_col in self.df.columns:
                out[db_field] = self.df[src_col]
            else:
                out[db_field] = None

        # Provenance (before cleaning, so it survives)
        out["source_file"] = self.file_path.name

        # Apply the standard cleaning pipeline
        out = clean_assets_dataframe(out)

        # Table-specific normalizers that clean_assets_dataframe doesn't handle
        if "cell_phone" in out.columns:
            out["cell_phone"] = out["cell_phone"].apply(normalize_phone)
        if "work_phone" in out.columns:
            out["work_phone"] = out["work_phone"].apply(normalize_phone)

        # Required-name check
        name_col = "name" if "name" in out.columns else "entity"
        dropped = 0
        if name_col in out.columns:
            before = len(out)
            out = out.dropna(subset=[name_col])
            dropped = before - len(out)

        # Upsert
        try:
            with sqlite3.connect(DB_PATH) as conn:
                inserted, updated = upsert_rows(conn, table, out)
        except Exception as e:
            messagebox.showerror("Database error", str(e))
            return

        msg = f"[{table}] Inserted {inserted}, updated {updated}."
        if dropped:
            msg += f"\n({dropped} rows skipped — no name.)"
        messagebox.showinfo("Success", msg)
        self.status_label.config(text=msg.replace("\n", " "), foreground="green")

        # Stores last import for removal if needed
        self.last_import = {
            "table": table,
            "source_file": self.file_path.name,
            "count": inserted + updated,
        }

        self.file_menu.entryconfig("Undo Last Import", state="normal")

    def _undo_last_import(self):
        if not self.last_import:
            messagebox.showinfo("Nothing to undo", "No import in this session to undo.")
            return

        table = self.last_import["table"]
        source_file = self.last_import["source_file"]
        count = self.last_import["count"]

        confirm = messagebox.askyesno(
            "Undo import",
            f"Delete {count} rows from '{table}' where source_file = '{source_file}'?\n\n"
            "This cannot be undone.",
        )
        if not confirm:
            return

        try:
            with sqlite3.connect(DB_PATH) as conn:
                deleted = delete_by_source_file(conn, table, source_file)
        except Exception as e:
            messagebox.showerror("Undo error", str(e))
            return

        messagebox.showinfo(
            "Undo complete",
            f"Deleted {deleted} rows from '{table}' (source_file = '{source_file}').",
        )
        self.status_label.config(
            text=f"Undid import: {deleted} rows from {table}",
            foreground="orange",
        )

        # Clear the last-import record and disable the menu item
        self.last_import = None
        self.file_menu.entryconfig("Undo Last Import", state="disabled")

    def _refresh_preview(self):
        if self.df is not None:
            self._show_preview()

    def _filtered_df(self):
        """Return self.df filtered by the current search term."""
        if self.df is None:
            return None

        term = self.search_var.get().strip().lower()
        if not term:
            return self.df

        # Match if ANY column contains the term (case-insensitive)
        mask = self.df.apply(
            lambda row: term in " ".join(str(v).lower() for v in row if pd.notna(v)),
            axis=1,
        )
        return self.df[mask]

    def _filter_preview(self):
        """Called whenever the search term changes."""
        self._show_preview()
