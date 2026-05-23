"""
Tests for Cervey RX Claim Generator.
Covers: layout defaults, filename convention (RXCLAIMS_YYYYMMDD_Count.txt),
        count auto-increment, tab delimiter, field mappings.
"""

import os
import json
import pytest

from app.utils.cervey_rx_claim_generator import CerveyRxClaimGenerator


@pytest.fixture
def generator():
    return CerveyRxClaimGenerator()


# ---------- Layout defaults ----------

def test_layout_file_format(generator):
    assert generator.layout["fileFormat"] == "txt"


def test_layout_file_extension(generator):
    assert generator.layout["fileExtension"] == ".txt"


def test_layout_delimiter_is_tab(generator):
    assert generator.layout["delimiter"] == "\t"


def test_layout_has_44_headers(generator):
    assert len(generator.layout["headers"]) == 44


# ---------- Filename convention ----------

def test_filename_format(generator):
    name = generator.generate_filename(date_str="20260314")
    assert name == "RXCLAIMS_20260314_1.txt"


def test_filename_defaults_to_today(generator):
    from datetime import datetime
    today = datetime.now().strftime("%Y%m%d")
    name = generator.generate_filename()
    assert name.startswith(f"RXCLAIMS_{today}_")
    assert name.endswith(".txt")


def test_filename_count_starts_at_1_no_dir(generator):
    name = generator.generate_filename(date_str="20260314", output_dir=None)
    assert "_1.txt" in name


def test_filename_count_increments_when_file_exists(generator, tmp_path):
    date_str = "20260314"
    # Create the first file
    existing = tmp_path / f"RXCLAIMS_{date_str}_1.txt"
    existing.write_text("x")

    name = generator.generate_filename(date_str=date_str, output_dir=str(tmp_path))
    assert name == f"RXCLAIMS_{date_str}_2.txt"


def test_filename_count_increments_multiple(generator, tmp_path):
    date_str = "20260314"
    for i in range(1, 4):
        (tmp_path / f"RXCLAIMS_{date_str}_{i}.txt").write_text("x")

    name = generator.generate_filename(date_str=date_str, output_dir=str(tmp_path))
    assert name == f"RXCLAIMS_{date_str}_4.txt"


def test_filename_count_no_increment_different_date(generator, tmp_path):
    # File exists for different date — count should still start at 1
    (tmp_path / "RXCLAIMS_20260313_1.txt").write_text("x")

    name = generator.generate_filename(date_str="20260314", output_dir=str(tmp_path))
    assert name == "RXCLAIMS_20260314_1.txt"


def test_filename_nonexistent_output_dir(generator):
    name = generator.generate_filename(date_str="20260314", output_dir="/nonexistent/path")
    assert name == "RXCLAIMS_20260314_1.txt"


# ---------- File generation ----------

def test_generate_file_creates_txt(generator, tmp_path):
    records = [
        {
            "claim_number": "123456",
            "submitted_cardholder_id": "882472273",
            "patient_first_name": "John",
            "patient_last_name": "Doe",
            "date_of_birth": "1980-01-15",
            "patient_relationship_code": None,
            "date_of_service": "2026-03-14",
            "service_thru": "2026-03-14",
            "usual_and_customary_charge": "100.00",
            "total_amount_paid": "80.00",
            "amount_of_copay": "20.00",
            "amount_applied_to_periodic_deductible": "0.00",
            "amount_of_coinsurance": "0.00",
            "plan_pay_amount": "80.00",
            "ndc": "12345678901",
            "date_prescription_written": "2026-03-10",
            "quantity_dispensed": "30.00",
            "days_supply": "30",
            "prescription_service_reference_number": "RX001",
            "daw": "0",
            "pharmacy_name": None,
            "dispensing_fee_paid": "2.50",
            "ingredient_cost_paid": "77.50",
            "multi_source": None,
        }
    ]

    output_path = str(tmp_path)
    result = generator.generate_file(records, output_path)

    assert result["success"] is True
    txt_files = [f for f in os.listdir(tmp_path) if f.endswith(".txt")]
    assert len(txt_files) == 1
    assert txt_files[0].startswith("RXCLAIMS_")


def test_generate_file_tab_delimited(generator, tmp_path):
    records = [
        {
            "claim_number": "123456",
            "submitted_cardholder_id": "882472273",
            "patient_first_name": "John",
            "patient_last_name": "Doe",
            "date_of_birth": "1980-01-15",
            "patient_relationship_code": None,
            "date_of_service": "2026-03-14",
            "service_thru": "2026-03-14",
            "usual_and_customary_charge": "100.00",
            "total_amount_paid": "80.00",
            "amount_of_copay": "20.00",
            "amount_applied_to_periodic_deductible": "0.00",
            "amount_of_coinsurance": "0.00",
            "plan_pay_amount": "80.00",
            "ndc": "12345678901",
            "date_prescription_written": "2026-03-10",
            "quantity_dispensed": "30.00",
            "days_supply": "30",
            "prescription_service_reference_number": "RX001",
            "daw": "0",
            "pharmacy_name": None,
            "dispensing_fee_paid": "2.50",
            "ingredient_cost_paid": "77.50",
            "multi_source": None,
        }
    ]

    result = generator.generate_file(records, str(tmp_path))
    assert result["success"] is True

    txt_files = [f for f in os.listdir(tmp_path) if f.endswith(".txt")]
    content = (tmp_path / txt_files[0]).read_text()
    header_line = content.splitlines()[0]
    assert "\t" in header_line


def test_generate_file_hardcoded_defaults(generator, tmp_path):
    records = [
        {
            "claim_number": "999",
            "submitted_cardholder_id": "111",
            "patient_first_name": "Jane",
            "patient_last_name": "Smith",
            "date_of_birth": "1990-05-20",
            "patient_relationship_code": None,
            "date_of_service": "2026-03-14",
            "service_thru": "2026-03-14",
            "usual_and_customary_charge": "50.00",
            "total_amount_paid": "40.00",
            "amount_of_copay": "10.00",
            "amount_applied_to_periodic_deductible": "0.00",
            "amount_of_coinsurance": "0.00",
            "plan_pay_amount": "40.00",
            "ndc": "99999999999",
            "date_prescription_written": "2026-03-01",
            "quantity_dispensed": "60.00",
            "days_supply": "60",
            "prescription_service_reference_number": "RX002",
            "daw": "1",
            "pharmacy_name": None,
            "dispensing_fee_paid": "1.00",
            "ingredient_cost_paid": "39.00",
            "multi_source": None,
        }
    ]

    result = generator.generate_file(records, str(tmp_path))
    assert result["success"] is True

    txt_files = [f for f in os.listdir(tmp_path) if f.endswith(".txt")]
    content = (tmp_path / txt_files[0]).read_text()
    assert "2324903179" in content   # Provider_ID
    assert "PBM" in content          # Network_ID
    assert "RX" in content           # Procedure_Code
    assert "01" in content           # Place_Of_Service
