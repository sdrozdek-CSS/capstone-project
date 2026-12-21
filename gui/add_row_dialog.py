# Dialog box for manually adding a single row to the assets table.
import tkinter as tk
from tkinter import ttk, messagebox

from gui.table_schemas import TABLE_SCHEMAS

# Fields shown in the dialog. (db_column, label, required)
ROW_FIELDS = [
    ("name",         "Name", True),
    ("record_type",  "Record Type", True),
    ("company_name", "Company Name", False),
    ("street",       "Street", False),
    ("city",         "City", False),
    ("state",        "State", False),
    ("zip",          "ZIP", False),
    ("phone",        "Phone", False),
    ("email",        "Email", False),
    ("notes",        "Notes", False),
]

class AddRowDialog(tk.Toplevel):
    # Menu option to manually add a row to the 'assets' table

    def __init__(self, parent, table="assets"):
        super().__init__(parent)
        self.table = table
        self.schema = TABLE_SCHEMAS[table]
        self.title(f"Add Row to {table}")
        self.geometry("480x520")
        self.resizable(False, False)

        self.result = None
        self.vars = {}

        self._build_ui()

        # Block interaction with parent until closed
        self.transient(parent)
        self.grab_set()
        self.focus_set()

    def _build_ui(self):
        # Outer frame: form on top, buttons on bottom
        outer = ttk.Frame(self, padding=10)
        outer.pack(fill="both", expand=True)
        outer.rowconfigure(0, weight=1)  # form area can expand
        outer.rowconfigure(1, weight=0)  # button row stays fixed
        outer.columnconfigure(0, weight=1)

        # --- Form area ---
        form = ttk.Frame(outer)
        form.grid(row=0, column=0, sticky="nsew")

        for i, (col, (label, required, _)) in enumerate(self.schema.items()):
            label_text = f"{label}{' *' if required else ''}"
            ttk.Label(form, text=label_text).grid(
                row=i, column=0, sticky="e", padx=5, pady=4
            )
            var = tk.StringVar()
            self.vars[col] = var
            ttk.Entry(form, textvariable=var, width=42).grid(
                row=i, column=1, sticky="w", padx=5, pady=4
            )

        # --- Button row (dedicated, separate from form due to overlap issue) ---
        btn_frame = ttk.Frame(outer)
        btn_frame.grid(row=1, column=0, sticky="ew", pady=(12, 0))

        ttk.Button(btn_frame, text="Cancel", command=self._cancel).pack(
            side="right", padx=(5, 0)
        )
        ttk.Button(btn_frame, text="Add Row", command=self._submit).pack(
            side="right"
        )

    def _submit(self):
        values = {}
        for col, label, required in ROW_FIELDS:
            if col == "notes":
                val = self.vars["__notes_widget"].get("1.0", "end").strip()
            else:
                val = self.vars[col].get().strip()

            if required and not val:
                messagebox.showerror(
                    "Missing field",
                    f"'{label}' is required.",
                    parent=self,
                )
                return

            values[col] = val if val else None

        self.result = values
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()