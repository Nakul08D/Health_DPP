import json
from unittest.mock import patch

from app.utils.cervey_accumulator_generator import CerveyAccumulatorGenerator


def _create_layout(tmp_path):
    layout = {
        "fileFormat": "xlsx",
        "fileExtension": ".xlsx",
        "headers": [
            "Cardholder ID",
            "DOB",
            "Gender",
            "Relationship",
            "Amount Applied To Deductible",
            "Amount Applied To OOP",
            "Plan Pd Amt"
        ],
        "field_mappings": {
            "Cardholder ID": {
                "source": "Cardholder ID",
                "required": True,
                "max_length": 9
            },
            "DOB": {
                "source": "DOB",
                "format": "MM/DD/YYYY",
                "default": ""
            },
            "Gender": {
                "source": "Gender",
                "format": "gender_fmu",
                "default": "U"
            },
            "Relationship": {
                "source": "Relationship",
                "default": "3"
            },
            "Amount Applied To Deductible": {
                "source": "Amount Applied to Deductible",
                "format": "decimal_2",
                "default": "0.00"
            },
            "Amount Applied To OOP": {
                "source": "Amount Applied to OOP",
                "format": "decimal_2",
                "default": "0.00"
            },
            "Plan Pd Amt": {
                "source": "Plan Pd Amt",
                "format": "decimal_2",
                "default": "0.00"
            }
        },
        "validation_rules": {"required_fields": ["Cardholder ID"]}
    }
    path = tmp_path / "cervey_layout.json"
    path.write_text(json.dumps(layout))
    return str(path)


def test_accumulator_generator_default_path():
    with patch("app.utils.cervey_accumulator_generator.CerveyAccumulatorGenerator._load_layout", return_value={}):
        gen = CerveyAccumulatorGenerator()
    assert gen.layout_path.endswith("cervey_accumulator_layout.json")


def test_accumulator_generator_custom_path(tmp_path):
    layout_path = _create_layout(tmp_path)
    gen = CerveyAccumulatorGenerator(layout_path)
    assert gen.layout_path == layout_path


def test_map_record_strips_person_code_for_11_digit_cardholder_id(tmp_path):
    gen = CerveyAccumulatorGenerator(_create_layout(tmp_path))
    mapped = gen._map_record({"Cardholder ID": "44254787101"})
    assert mapped["Cardholder ID"] == "442547871"


def test_map_record_keeps_9_digit_cardholder_id(tmp_path):
    gen = CerveyAccumulatorGenerator(_create_layout(tmp_path))
    mapped = gen._map_record({"Cardholder ID": "442547871"})
    assert mapped["Cardholder ID"] == "442547871"


def test_map_record_strips_whitespace_before_cardholder_transform(tmp_path):
    gen = CerveyAccumulatorGenerator(_create_layout(tmp_path))
    mapped = gen._map_record({"Cardholder ID": " 44254787101 "})
    assert mapped["Cardholder ID"] == "442547871"


def test_map_record_transforms_dob_gender_relationship_and_amounts(tmp_path):
    gen = CerveyAccumulatorGenerator(_create_layout(tmp_path))
    mapped = gen._map_record({
        "Cardholder ID": "44254787101",
        "DOB": "2026-01-15",
        "Gender": "x",
        "Relationship": "02",
        "Amount Applied to Deductible": "",
        "Amount Applied to OOP": None,
        "Plan Pd Amt": "12"
    })

    assert mapped["DOB"] == "01/15/2026"
    assert mapped["Gender"] == "U"
    assert mapped["Relationship"] == "2"
    assert mapped["Amount Applied To Deductible"] == "0.00"
    assert mapped["Amount Applied To OOP"] == "0.00"
    assert mapped["Plan Pd Amt"] == "12.00"


def test_map_record_relationship_fallback_to_3(tmp_path):
    gen = CerveyAccumulatorGenerator(_create_layout(tmp_path))
    mapped = gen._map_record({"Cardholder ID": "442547871", "Relationship": "99"})
    assert mapped["Relationship"] == "3"
