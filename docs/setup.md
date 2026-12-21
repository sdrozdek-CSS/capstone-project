# Development Environment Setup

## Prerequisites
- Python 3.11+
- PyCharm Community or Professional
- Git
- SQLite (comes with Python)

## Installation Steps
1. Clone the repo: `git clone <url>`
2. Create virtual environment: `python -m venv venv`
3. Activate it:
   - Windows: `venv\Scripts\activate`
   - Mac/Linux: `source venv/bin/activate`
4. Install dependencies: `pip install -r requirements.txt`

## Required Packages
- pandas
- openpyxl (for reading .xlsx files)
- sqlite3 (built-in)

## Verifying Setup
Run `python etl/load.py --check` to confirm all tools work.

## Known Issues
- openpyxl cannot read .xls (old format) — may need xlrd for legacy files
- Large files (>100MB) may require chunked reading
- There are limited spreadsheets in the public version and they only contain sample data