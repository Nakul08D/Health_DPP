import json
from pathlib import Path

import pytest

from app.utils.provider_demographic_generator import ProviderDemographicGenerator


def _write_layout(tmp_path: Path, layout: dict) -> str:
    path = tmp_path / "layout.json"
    path.write_text(json.dumps(layout))
    return str(path)


def test_generate_filename_uses_env_patterns(tmp_path, monkeypatch):
    layout = {
        "headers": ["A"],
        "field_mappings": {"A": {"source": "a"}},
        "file_config": {
            "production_pattern": "Prod_{date}.txt",
            "test_pattern": "Test_{date}.txt",
            "date_format": "YYYYMMDD"
        }
    }
    layout_path = _write_layout(tmp_path, layout)

    monkeypatch.setenv("API_ENV", "development")
    gen = ProviderDemographicGenerator(layout_path)
    assert gen.generate_filename(date_str="20260211") == "Test_20260211.txt"

    monkeypatch.setenv("API_ENV", "production")
    gen = ProviderDemographicGenerator(layout_path)
    assert gen.generate_filename(date_str="20260211") == "Prod_20260211.txt"


def test_generate_file_transforms_and_validates(tmp_path, monkeypatch, caplog):
    layout = {
        "headers": [
            "Accepting New Patients Indicator",
            "Phone Number",
            "Gender",
            "State",
            "Zip"
        ],
        "field_mappings": {
            "Accepting New Patients Indicator": {
                "source": "accepting_new_patients",
                "required": True,
                "format": "boolean_values"
            },
            "Phone Number": {
                "source": "phone_number",
                "required": False
            },
            "Gender": {
                "source": "gender",
                "required": False
            },
            "State": {
                "source": "state",
                "required": True,
                "format": "state_format",
                "exact_length": 2
            },
            "Zip": {
                "source": "zip_code",
                "required": True,
                "format": "zip_code_format"
            }
        },
        "transformations": {
            "boolean_fields": ["Accepting New Patients Indicator"],
            "phone_fields": ["Phone Number"],
            "gender_fields": ["Gender"]
        },
        "validation_rules": {
            "state_format": "^[A-Z]{2}$",
            "zip_code_format": "^\\d{5}$",
            "boolean_values": ["Y", "N"]
        },
        "file_config": {
            "production_pattern": "ProviderDemographicFile_{date}.txt",
            "test_pattern": "ProviderDemographicFile_{date}.txt",
            "date_format": "YYYYMMDD"
        }
    }
    layout_path = _write_layout(tmp_path, layout)
    gen = ProviderDemographicGenerator(layout_path)

    record = {
        "accepting_new_patients": True,
        "phone_number": "1 (222) 333-4444 x99",
        "gender": "Female",
        "state": "MS",
        "zip_code": "39201"
    }

    output_path = tmp_path / "out.txt"
    result = gen.generate_file([record], str(output_path))

    assert result["success"] is True
    text = output_path.read_text().strip().splitlines()
    assert text[0] == 'Accepting New Patients Indicator|Phone Number|Gender|State|Zip'
    assert text[1].split("|")[0] == 'Y'
    assert text[1].split("|")[1] == '222-333-4444'
    assert text[1].split("|")[2] == 'F'

    bad_record = {
        "accepting_new_patients": "maybe",
        "phone_number": "123",
        "gender": "X",
        "state": "MISS",
        "zip_code": "ABCDE"
    }
    caplog.set_level("ERROR")
    result = gen.generate_file([bad_record], str(tmp_path / "out2.txt"))
    assert result["success"] is True
    assert result["validation_errors"]
    assert any(
        rec.levelname == "ERROR" and "Validation errors found:" in rec.message
        for rec in caplog.records
    )


def test_validate_record_required_and_format_rules(tmp_path):
    layout = {
        "headers": ["Email", "Website", "Flag", "State", "Zip"],
        "field_mappings": {
            "Email": {"source": "email", "required": True, "format": "email_format"},
            "Website": {"source": "website", "required": False, "format": "website_format"},
            "Flag": {"source": "flag", "required": True, "format": "boolean_values"},
            "State": {"source": "state", "required": True, "format": "state_format", "exact_length": 2},
            "Zip": {"source": "zip_code", "required": True, "format": "zip_code_format"},
        },
        "validation_rules": {
            "email_format": r"^[^@]+@[^@]+\.[^@]+$",
            "website_format": r"^https?://",
            "state_format": r"^[A-Z]{2}$",
            "zip_code_format": r"^\d{5}$",
            "boolean_values": ["Y", "N"],
        },
        "file_config": {
            "production_pattern": "ProviderDemographicFile_{date}.txt",
            "test_pattern": "ProviderDemographicFile_{date}.txt",
            "date_format": "YYYYMMDD",
        },
    }
    layout_path = _write_layout(tmp_path, layout)
    gen = ProviderDemographicGenerator(layout_path)

    bad_record = {
        "Email": "",
        "Website": "ftp://example.com",
        "Flag": "MAYBE",
        "State": "CAL",
        "Zip": "ABCDE",
    }

    errors = gen._validate_record(bad_record)
    assert any("Email: Field contains null" == err for err in errors)
    assert any("Website: Field does not follow format" == err for err in errors)
    assert any("Flag: Field does not follow format" == err for err in errors)
    assert any("State: Field does not follow format" == err for err in errors)
    assert any("State: Field does not match exact length 2" == err for err in errors)
    assert any("Zip: Field does not follow format" == err for err in errors)

    good_record = {
        "Email": "user@example.com",
        "Website": "https://example.com",
        "Flag": "Y",
        "State": "CA",
        "Zip": "90210",
    }
    assert gen._validate_record(good_record) == []


def test_organization_first_name_blanked(tmp_path):
    layout = {
        "headers": ["Facility Name", "First Name", "Last Name", "Middle Initial", "Gender"],
        "field_mappings": {
            "Facility Name": {"source": "org_name", "required": False},
            "First Name": {"source": "first_name", "required": False},
            "Last Name": {"source": "last_name", "required": True},
            "Middle Initial": {"source": "middle_name", "required": False},
            "Gender": {"source": "gender", "required": False},
        },
        "transformations": {
            "boolean_fields": [],
            "phone_fields": [],
            "gender_fields": ["Gender"],
        },
        "validation_rules": {"boolean_values": ["Y", "N"]},
        "file_config": {
            "production_pattern": "ProviderDemographicFile_{date}.txt",
            "test_pattern": "ProviderDemographicFile_{date}.txt",
            "date_format": "YYYYMMDD",
        },
    }
    layout_path = _write_layout(tmp_path, layout)
    gen = ProviderDemographicGenerator(layout_path)

    org_record = {"org_name": "Acme Hospital", "first_name": "Organization", "last_name": "Acme Hospital", "middle_name": "A", "gender": "Male"}
    individual_record = {"org_name": "Some Clinic", "first_name": "Jane", "last_name": "Smith", "middle_name": "B", "gender": "Female"}

    output_path = tmp_path / "out_org.txt"
    result = gen.generate_file([org_record, individual_record], str(output_path))

    assert result["success"] is True
    lines = output_path.read_text().strip().splitlines()
    org_cols = lines[1].split("|")
    ind_cols = lines[2].split("|")
    assert org_cols[1] == ""
    assert org_cols[2] == ""
    assert org_cols[3] == ""
    assert org_cols[4] == ""
    assert ind_cols[1] == "Jane"
    assert ind_cols[2] == "Smith"
    assert ind_cols[3] == "B"
    assert ind_cols[4] == "F"


def test_provider_demographic_layout_has_provider_health_plan_id_first():
    layout_path = Path("app/config/provider_demographic_layout.json")
    layout = json.loads(layout_path.read_text())

    assert layout["headers"][0] == "Provider's Health Plan ID"
    assert layout["field_mappings"]["Provider's Health Plan ID"]["source"] == "id"
    assert layout["field_mappings"]["Provider's Health Plan ID"]["required"] is True


def test_generate_file_includes_id_as_first_column(tmp_path):
    layout = {
        "headers": ["ID", "Provider's Health Plan ID", "National Provider Identifier (NPI)"],
        "field_mappings": {
            "ID": {"source": "id", "required": True},
            "Provider's Health Plan ID": {"source": "provider_health_plan_id", "required": False},
            "National Provider Identifier (NPI)": {"source": "npi", "required": False},
        },
        "transformations": {
            "boolean_fields": [],
            "phone_fields": [],
            "gender_fields": [],
        },
        "validation_rules": {
            "boolean_values": ["Y", "N"],
        },
        "file_config": {
            "production_pattern": "ProviderDemographicFile_{date}.txt",
            "test_pattern": "ProviderDemographicFile_{date}.txt",
            "date_format": "YYYYMMDD",
        },
    }
    layout_path = _write_layout(tmp_path, layout)
    gen = ProviderDemographicGenerator(layout_path)

    record = {
        "id": "EXT-1001",
        "provider_health_plan_id": "P001",
        "npi": "1234567890",
    }
    output_path = tmp_path / "out_id.txt"
    result = gen.generate_file([record], str(output_path))

    assert result["success"] is True
    lines = output_path.read_text().strip().splitlines()
    assert lines[0] == "ID|Provider's Health Plan ID|National Provider Identifier (NPI)"
    assert lines[1].split("|")[0] == 'EXT-1001'
