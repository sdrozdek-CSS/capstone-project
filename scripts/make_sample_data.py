# scripts/make_sample_data.py
"""
Creates fake Excel files that match the schema of the real data
without containing any real information for privacy concerns
"""
import pandas as pd
from pathlib import Path

SAMPLE_DIR = Path("data/sample")
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

def initiate_sample_data():
    # Fake churches
    churches = pd.DataFrame({
        "Organization Name": [f"Sample Church {i}" for i in range(1, 11)],
        "Address": [f"{i}00 Main Street" for i in range(1, 11)],
        "City": ["Sampleville", "Exampletown", "Testburg"] * 3 + ["Sampleville"],
        "State": ["WI"] * 10,
        "Zip Code": ["54801"] * 10,
        "Email": [f"church{i}@example.com" for i in range(1, 11)],
    })
    churches.to_excel(SAMPLE_DIR / "sample_churches.xlsx", index=False)

    # Fake LGL constituents
    lgl = pd.DataFrame({
        "LGL Constituent ID": [f"LGL{i:04d}" for i in range(1, 21)],
        "Constituent Type": ["Individual"] * 20,
        "First Name": [f"First{i}" for i in range(1, 21)],
        "Last Name": [f"Last{i}" for i in range(1, 21)],
        "Sort Name": [f"Last{i}, First{i}" for i in range(1, 21)],
        "Pref. Street": [f"{i}00 Sample Ave" for i in range(1, 21)],
        "Pref. City": ["Sampleville", "Exampletown"] * 10,
        "Pref. State/Province": ["WI"] * 20,
        "Pref. ZIP/Postal Code": ["54801"] * 20,
        "Giving Status": ["Non Donor", "Lapsed Donor", "Donor"] * 6 + ["Donor"] * 2,
        "TG Amount": [0, 100, 500, 0, 250, 1000] * 3 + [0, 100],
    })
    lgl.to_excel(SAMPLE_DIR / "sample_lgl.xlsx", index=False)

    print(f"Wrote sample files to {SAMPLE_DIR}")