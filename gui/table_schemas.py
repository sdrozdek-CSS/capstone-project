"""
Schema definitions for each table the GUI can write to.

Each schema is a dict: { column_name: (label, required, category) }.
The GUI uses this to build column-mapping dropdowns and the
manual-add-row dialog.

Modified 'assets' schema to more closely match current columns in the table (11/16/26)
Added schema for the 'meetings' table, which was overlooked earlier.
"""

TABLE_SCHEMAS = {
    "assets": {
        "name":         ("Name", True, "identity"),
        "company_name": ("Company Name", False, "identity"),
        "record_type":  ("Record Type", False, "identity"),
        "street":       ("Street", False, "location"),
        "city":         ("City", False, "location"),
        "state":        ("State", False, "location"),
        "zip":          ("ZIP", False, "location"),
        "phone":        ("Phone", False, "contact"),
        "email":        ("Email", False, "contact"),
        "notes":        ("Notes", False, "notes"),
        "source_file":  ("Source File", False, "provenance"),
        "giving_status": ("Giving Status", False, "giving"),
        "total_giving": ("Total Giving", False, "giving"),
        "last_gift_date": ("Last Gift Date", False, "giving"),
        "background_info": ("Background Info", False, "activity"),
        "groups": ("Groups", False, "activity"),
        "primary_group": ("Primary Group", False, "activity"),
        "total_vol_hours": ("Total Volunteer Hours", False, "activity"),
        "attended_events_list": ("Attended Events", False, "activity"),
    },
    "partnerships": {
        "entity":              ("Entity", True, "identity"),
        "contact_name":        ("Contact Name", False, "identity"),
        "stakeholder_group":   ("Stakeholder Group", False, "classification"),
        "region":              ("Region", False, "classification"),
        "formed_date":         ("Formed Date", False, "timeline"),
        "relevance":           ("Relevance", False, "relationship"),
        "current_engagement":  ("Current Engagement", False, "relationship"),
        "desired_engagement":  ("Desired Engagement", False, "relationship"),
        "shared_groups":       ("Shared Groups", False, "relationship"),
        "notes":               ("Notes", False, "notes"),
        "source_file":         ("Source File", False, "provenance"),
    },
    "program_participants": {
        "name":               ("Name", True, "identity"),
        "role":               ("Role", False, "identity"),
        "street":             ("Street", False, "location"),
        "city":               ("City", False, "location"),
        "state":              ("State", False, "location"),
        "zip":                ("ZIP", False, "location"),
        "phone":              ("Phone", False, "contact"),
        "email":              ("Email", False, "contact"),
        "program":            ("Program", False, "program"),
        "event_name":         ("Event Name", False, "program"),
        "veteran_household":  ("Veteran Household", False, "demographics"),
        "disabled_household": ("Disabled Household", False, "demographics"),
        "income_bracket":     ("Income Bracket", False, "demographics"),
        "notes":              ("Notes", False, "notes"),
        "source_file":        ("Source File", False, "provenance"),
    },
    "board_members": {
        "name":         ("Name", True, "identity"),
        "board_class":  ("Board Class", False, "identity"),
        "job_title":    ("Job Title", False, "identity"),
        "email":        ("Email", False, "contact"),
        "cell_phone":   ("Cell Phone", False, "contact"),
        "work_phone":   ("Work Phone", False, "contact"),
        "home_address": ("Home Address", False, "location"),
        "work_address": ("Work Address", False, "location"),
        "officers":     ("Officers", False, "role"),
        "committees":   ("Committees", False, "role"),
        "source_file":  ("Source File", False, "provenance"),
    },
    "meetings": {
        "meeting_date":         ("Meeting Date", True, "identity"),
        "meeting_name":         ("Meeting Name", True, "identity"),
        "location":  			("Location", True, "location"),
        "organization":    		("Organization", False, "identity"),
        "contact_name":         ("Contact Name", False, "contact"),
        "email":   				("Email", False, "contact"),
        "notes":   				("Notes", False, "notes")
    },
}
