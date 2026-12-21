# Helper functions for troubleshooting issues with spreadsheet cleaning
from etl.clean import normalize_phone, normalize_zip, normalize_email, normalize_state
from etl.normalize_city import normalize_city


def test_abbreviation_does_not_break_words():
    assert normalize_city("Stone City") == "stone city"
    assert normalize_city("Stone Lake") == "stone lake"
    assert normalize_city("Stetsonville") == "stetsonville"
    assert normalize_city("Placeholder") == "placeholder"
    assert normalize_city("Anonymous") == "anonymous"


def test_abbreviation_still_works_as_word():
    assert normalize_city("St. Croix") == "saint croix"
    assert normalize_city("St Croix Falls") == "saint croix falls"
    assert normalize_city("Mt. Horeb") == "mount horeb"
    assert normalize_city("Ft. Atkinson") == "fort atkinson"


def test_phone():
    assert normalize_phone("1234567890") == "123-456-7890"
    assert normalize_phone("0-123-456-7890") == "123-456-7890"
    assert normalize_phone("N/A") is None


def test_zip():
    assert normalize_zip("12345") == "12345"
    assert normalize_zip("44444-1234") == "4444"
    assert normalize_zip("") is None


def test_state():
    assert normalize_state("wi") == "WI"
    assert normalize_state("Wisconsin") is None
