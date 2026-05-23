import json
import os
import shutil
from datetime import datetime
from unittest.mock import patch

import pytest

from app.utils.base_generator import (
    BaseGenerator,
    SUPPORTED_DATE_OUTPUT_FORMATS
)

from app.utils.medxoom_accumulator_generator import MedxoomAccumulatorGenerator


@pytest.fixture
def layout(tmp_path):
    layout_data = {
        "fileNameTemplate": "MX_{date}_{timestamp}",
        "fileExtension": ".txt",
        "headers": ["DOB", "ID"],
        "validation_rules": {
            "required_fields": ["DOB"]
        },
        "field_mappings": {
            "DOB": {"source": "dob", "format": "YYYYMMDD"},
            "ID": {"source": "id", "format": "digits_only"}
        }
    }
    path = tmp_path / "layout.json"
    path.write_text(json.dumps(layout_data))
    return str(path)


@pytest.fixture
def generator(layout):
    return BaseGenerator(layout)


# ---------- layout ----------

def test_load_layout_success(generator):
    assert "fileNameTemplate" in generator.layout


def test_load_layout_file_not_found():
    with pytest.raises(Exception):
        BaseGenerator("missing.json")


# ---------- filename ----------

def test_generate_filename_defaults(generator):
    name = generator.generate_filename()
    assert name.endswith(".txt")
    assert "MX_" in name


def test_generate_filename_custom(generator):
    name = generator.generate_filename("20240101", "101010")
    assert name == "MX_20240101_101010.txt"


# ---------- validation ----------

def test_validate_required_fields_missing(generator):
    errors = generator._validate_required_fields({"DOB": ""})
    assert len(errors) == 1


def test_validate_required_fields_success(generator):
    errors = generator._validate_required_fields({"DOB": "20240101"})
    assert errors == []


# ---------- formatting ----------

@pytest.mark.parametrize("raw,fmt,expected", [
    ("2024-01-15", "YYYYMMDD", "20240115"),
    ("01/15/2024", "YYYY-MM-DD", "2024-01-15"),
])
def test_format_date_supported(generator, raw, fmt, expected):
    result = generator._format_date(
        raw,
        SUPPORTED_DATE_OUTPUT_FORMATS[fmt]
    )
    assert result == expected


def test_format_date_invalid(generator):
    assert generator._format_date("bad", "%Y%m%d") == "bad"


def test_format_digits_only(generator):
    cfg = {"format": "digits_only"}
    assert generator._format_field("ID", "A1-2B", cfg) == "12"


def test_format_zero_padded(generator):
    cfg = {"format": "zero_padded", "max_length": 4}
    assert generator._format_field("X", "9", cfg) == "0009"


def test_format_map_values(generator):
    cfg = {"format": "map_values", "map_values": {"A": "1"}}
    assert generator._format_field("X", "A", cfg) == "1"


def test_format_truncation(generator):
    cfg = {"max_length": 3}
    assert generator._format_field("X", "ABCDE", cfg) == "ABC"


# ---------- mapping ----------

def test_map_record(generator):
    src = {"dob": "20240101", "id": "A12"}
    mapped = generator._map_record(src)
    assert mapped["DOB"] == "20240101"
    assert mapped["ID"] == "12"


# ---------- directories ----------

def test_ensure_output_directory(tmp_path, generator):
    out = tmp_path / "temp"
    result = generator._ensure_output_directory(str(out))
    assert os.path.exists(result)


def test_clear_temp_directory(tmp_path, generator):
    temp = tmp_path / "temp"
    temp.mkdir()
    f = temp / "x.txt"
    f.write_text("x")

    generator._clear_temp_directory(str(temp))
    assert not f.exists()


# ---------- file generation ----------

def test_generate_file_success(generator, tmp_path):
    records = [{"dob": "20240101", "id": "1"}]
    out = tmp_path / "out.txt"

    result = generator.generate_file(records, str(out))

    assert result["success"] is True
    assert os.path.exists(out)


def test_generate_file_no_valid_records(generator, tmp_path):
    records = [{"dob": "", "id": "1"}]
    result = generator.generate_file(records, str(tmp_path))
    assert result["success"] is False


def test_accumulator_generator_default_path():
    gen = MedxoomAccumulatorGenerator()
    assert gen.layout_path.endswith("medxoom_accumulator_layout.json")


def test_accumulator_generator_custom_path(tmp_path):
    path = tmp_path / "x.json"
    path.write_text("{}")
    gen = MedxoomAccumulatorGenerator(str(path))
    assert gen.layout_path == str(path)
