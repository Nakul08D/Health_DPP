import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from app.utils.medxoom_eligibility_generator import MedxoomEligibilityGenerator


def test_generate_filename():
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    filename = generator.generate_filename("20250101", "120000")

    assert filename == "MX_Eligibility_20250101_120000.txt"


VALID_MEMBER_BASE = {
    "LastName": "Doe",
    "FirstName": "Jane",
    "DateOfBirth": "1985-06-15",
    "Relationship": "1",
    "GroupNumber": "1234567",
    "GroupName": "Test Group",
    "EffectiveDate": "2024-01-01",
    "MemberNumber": "12345678",
    "PlanCoverageTier": "EMP",
    "Address1": "123 Main St",
    "City": "Springfield",
    "State": "IL",
}


def test_valid_record_generation(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    members = [VALID_MEMBER_BASE.copy()]

    output_file = tmp_path / "output.txt"
    result = generator.generate_file(members, str(output_file))

    assert result["success"] is True
    assert result["records_processed"] == 1


def test_insurance_type_mrx_mapped_to_med(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    member = {**VALID_MEMBER_BASE, "InsuranceType": "MRX"}
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([member], str(output_file))

    assert result["success"] is True
    assert _get_field_value(output_file, "InsuranceType") == "MED"


def test_insurance_type_defaults_to_med(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    member = VALID_MEMBER_BASE.copy()
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([member], str(output_file))

    assert result["success"] is True
    assert _get_field_value(output_file, "InsuranceType") == "MED"


def _get_field_value(output_file, field_name):
    """Read a field value from the first data row of a generated file."""
    content = output_file.read_text()
    lines = content.strip().split("\n")
    headers = lines[0].split("|")
    values = lines[1].split("|")
    return values[headers.index(field_name)]


def test_insurance_type_unk_mapped_to_med(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    member = {**VALID_MEMBER_BASE, "InsuranceType": "UNK"}
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([member], str(output_file))

    assert result["success"] is True
    assert _get_field_value(output_file, "InsuranceType") == "MED"


def test_insurance_type_rx_mapped_to_med(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    member = {**VALID_MEMBER_BASE, "InsuranceType": "RX"}
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([member], str(output_file))

    assert result["success"] is True
    assert _get_field_value(output_file, "InsuranceType") == "MED"


def test_invalid_insurance_type_defaults_to_med(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    member = {**VALID_MEMBER_BASE, "InsuranceType": "BOGUS"}
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([member], str(output_file))

    assert result["success"] is True
    assert _get_field_value(output_file, "InsuranceType") == "MED"


def test_valid_insurance_types_pass_through(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    for ins_type in ["MED", "DEN", "VIS"]:
        member = {**VALID_MEMBER_BASE, "InsuranceType": ins_type}
        output_file = tmp_path / f"output_{ins_type}.txt"
        result = generator.generate_file([member], str(output_file))

        assert result["success"] is True
        assert _get_field_value(output_file, "InsuranceType") == ins_type


def test_blank_group_name_rejected(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    member = {**VALID_MEMBER_BASE, "GroupName": ""}
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([member], str(output_file))

    assert result["success"] is False
    assert result["records_processed"] == 0


def test_missing_group_name_rejected(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    member = VALID_MEMBER_BASE.copy()
    del member["GroupName"]
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([member], str(output_file))

    assert result["success"] is False
    assert result["records_processed"] == 0


def test_member_with_no_coverage_excluded(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    no_coverage = {
        "LastName": "Gohn",
        "FirstName": "Zakkary",
        "DateOfBirth": "2000-03-10",
        "Relationship": "1",
        "GroupNumber": "GRP004",
        "GroupName": "Some Group",
        "MemberNumber": "10004",
    }
    members = [VALID_MEMBER_BASE.copy(), no_coverage]
    output_file = tmp_path / "output.txt"
    result = generator.generate_file(members, str(output_file))

    assert result["success"] is True
    assert result["records_processed"] == 1
    assert any("no coverage data" in e for e in result["validation_errors"])
    content = output_file.read_text()
    assert "Gohn" not in content


def test_all_members_no_coverage_fails(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    no_coverage = {
        "LastName": "Gohn",
        "FirstName": "Zakkary",
        "DateOfBirth": "2000-03-10",
        "Relationship": "1",
        "GroupNumber": "GRP004",
        "GroupName": "Some Group",
        "MemberNumber": "10004",
    }
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([no_coverage], str(output_file))

    assert result["success"] is False
    assert result["records_processed"] == 0


def test_blank_plan_coverage_tier_rejected(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    member = {**VALID_MEMBER_BASE, "PlanCoverageTier": ""}
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([member], str(output_file))

    assert result["success"] is False
    assert result["records_processed"] == 0
    assert any("PlanCoverageTier" in e for e in result["validation_errors"])


def test_missing_plan_coverage_tier_rejected(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    member = VALID_MEMBER_BASE.copy()
    del member["PlanCoverageTier"]
    output_file = tmp_path / "output.txt"
    result = generator.generate_file([member], str(output_file))

    assert result["success"] is False
    assert result["records_processed"] == 0
    assert any("PlanCoverageTier" in e for e in result["validation_errors"])


def test_plan_coverage_tier_mapping(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    for raw, expected in [("EM", "EMP"), ("FA", "FAM"), ("IN", "EMP"),
                          ("EMP", "EMP"), ("ES", "ES"), ("EC", "EC"), ("FAM", "FAM")]:
        member = {**VALID_MEMBER_BASE, "PlanCoverageTier": raw}
        output_file = tmp_path / f"output_{raw}.txt"
        result = generator.generate_file([member], str(output_file))

        assert result["success"] is True, f"Failed for PlanCoverageTier={raw}"
        assert _get_field_value(output_file, "PlanCoverageTier") == expected


def test_blank_address_fields_rejected(tmp_path):
    generator = MedxoomEligibilityGenerator("app/config/medxoom_eligibility_layout.json")

    for field in ["Address1", "City", "State"]:
        member = {**VALID_MEMBER_BASE, field: ""}
        output_file = tmp_path / f"output_{field}.txt"
        result = generator.generate_file([member], str(output_file))

        assert result["success"] is False, f"Should have rejected blank {field}"
        assert result["records_processed"] == 0
        assert any(field in e for e in result["validation_errors"])
