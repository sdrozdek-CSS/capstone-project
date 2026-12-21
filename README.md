# Wild Rivers Asset Mapping System

A data consolidation and asset mapping tool built for a rural
nonprofit. This is the **public version** of the project, so the
code, documentation, and schema are real, but all data is
replaced with placeholders. The real database and spreadsheets are not included
for privacy reasons.

## What's here
- `etl/` — Python loaders and cleaning functions
- `gui/` — Tkinter desktop app for importing Excel files
- `scripts/` — Single use maintenance scripts
- `data/sample/` — Placeholder sample data to run the demo
- `tests/` — unit tests with placeholder data

## Quick start
1. `pip install -r requirements.txt`
2. `python etl/assets_table.py` — loads placeholder sample data
3. `python gui/add_file.py` — launches the GUI
