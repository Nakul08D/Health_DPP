import io
import csv
import pytest
from unittest.mock import MagicMock

from app.utils.anonymizer.anonymize_member import anonymize, FIELD_MAP

def make_input_tsv(rows, fieldnames=None):
    """
    Build a TSV BytesIO from a list of dicts.
    """
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, delimiter="\t")
    writer.writeheader()
    for r in rows:
        writer.writerow(r)
    return io.BytesIO(buf.getvalue().encode("utf-8"))

def parse_output(buf):
    """
    Safely read anonymizer output into a list of dicts, even if the BytesIO is closed.
    """
    import io, csv

    # Try the normal public API
    try:
        data = buf.getvalue()
    except Exception:
        # Fallback to the private buffer storage
        data = bytes(getattr(buf, '_buffer', b""))

    text = io.StringIO(data.decode('utf-8'))
    reader = csv.DictReader(text, delimiter="\t")
    return list(reader)

@pytest.fixture(autouse=True)
def deterministic_field_map(monkeypatch):
    """
    Override FIELD_MAP with deterministic lambdas for testing.
    """
    fixed_map = {
        "SSN": lambda: "000-00-0000",
        "Last_Name": lambda: "Doe",
        "First_Name": lambda: "John",
        "Middle_Name": lambda: "M",
        "Birth_Date": lambda: "20000101",
        "Home_Phone": lambda: "555-0000",
        "Work_Phone": lambda: "555-1111",
        "Email_Address": lambda: "john.doe@example.com",
        "Marriage_Date": lambda: "20100101",
        "Divorce_Date": lambda: "20150101",
    }
    for field, fn in fixed_map.items():
        monkeypatch.setitem(FIELD_MAP, field, fn)
    yield

def test_anonymize_basic_replaces_all_fields():
    # All fields present, plus one extra unmapped field
    rows = [{
        **{f: f"orig-{f}" for f in FIELD_MAP},
        "Extra_Field": "keep-me"
    }]
    inp = make_input_tsv(rows)
    out_buf = anonymize(inp)
    assert isinstance(out_buf, io.BytesIO)

    out_rows = parse_output(out_buf)
    assert len(out_rows) == 1
    out = out_rows[0]

    # Mapped fields replaced by our deterministic lambdas
    for field in FIELD_MAP:
        assert out[field] == FIELD_MAP[field]()

    # Unmapped fields are preserved
    assert out["Extra_Field"] == "keep-me"

def test_anonymize_preserves_blank_fields():
    # Some fields blank, some non-blank
    rows = [{
        "SSN": "",               # blank → stays blank
        "Last_Name": "Smith",    # non-blank → replaced
        "First_Name": "",        # blank
        "Middle_Name": "B",      # non-blank
        "Birth_Date": "",        # blank
        "Home_Phone": "555-1234",# non-blank
        "Work_Phone": "",        # blank
        "Email_Address": "a@b.c",# non-blank
        "Marriage_Date": "",     # blank
        "Divorce_Date": ""       # blank
    }]
    inp = make_input_tsv(rows)
    out = parse_output(anonymize(inp))[0]

    for field, orig in rows[0].items():
        if orig == "":
            # blank fields remain blank
            assert out[field] == ""
        else:
            # non-blank fields replaced
            assert out[field] == FIELD_MAP[field]()

def test_anonymize_returns_empty_on_faker_error(monkeypatch):
    # If any faker raises, anonymize() must return ""
    rows = [{"SSN": "123-45-6789"}]
    inp = make_input_tsv(rows, fieldnames=["SSN"])

    # Make SSN faker throw
    monkeypatch.setitem(FIELD_MAP, "SSN", lambda: (_ for _ in ()).throw(ValueError("faker fail")))

    result = anonymize(inp)
    assert result == ""  # empty string signals error
