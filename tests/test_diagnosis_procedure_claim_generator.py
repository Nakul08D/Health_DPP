"""
Tests for Diagnosis Procedure Claim Generator module.
"""

import json
import os
import pytest
from unittest.mock import Mock, MagicMock, patch, mock_open
from pathlib import Path
from datetime import datetime

from app.utils.diagnosis_procedure_claim_generator import DiagnosisProcedureClaimGenerator


class TestDiagnosisProcedureClaimGenerator:
    """Test cases for DiagnosisProcedureClaimGenerator class."""

    @pytest.fixture
    def mock_layout_config(self):
        """Mock layout configuration."""
        return {
            "fileFormat": "xlsx",
            "delimiter": ",",
            "hasHeader": True,
            "fileNameTemplate": "{date}DiagnosisandProcedureReport.xlsx",
            "field_mappings": {
                "Member ID": {
                    "source": "member_id",
                    "required": True,
                    "max_length": 50,
                    "field_type": "Alpha"
                },
                "Member Last Name": {
                    "source": "member_last_name",
                    "required": True,
                    "max_length": 100,
                    "field_type": "Alpha"
                },
                "Member First Name": {
                    "source": "member_first_name",
                    "required": True,
                    "max_length": 100,
                    "field_type": "Alpha"
                },
                "Date of Birth": {
                    "source": "date_of_birth",
                    "required": True,
                    "max_length": 10,
                    "field_type": "Date",
                    "format": "MM/DD/YYYY"
                },
                "Claim ID": {
                    "source": "claim_id",
                    "required": True,
                    "max_length": 50,
                    "field_type": "Alpha"
                },
                "Date of Service": {
                    "source": "date_of_service",
                    "required": True,
                    "max_length": 10,
                    "field_type": "Date",
                    "format": "MM/DD/YYYY"
                },
                "Dx Code 1": {
                    "source": "dx_code_1",
                    "required": False,
                    "max_length": 30,
                    "field_type": "Alpha"
                },
                "Procedure Code 1": {
                    "source": "procedure_code_1",
                    "required": False,
                    "max_length": 30,
                    "field_type": "Alpha"
                }
            },
            "transformations": {
                "date_fields": ["Date of Birth", "Date of Service"]
            },
            "validation_rules": {
                "date_format": "^\\d{2}/\\d{2}/\\d{4}$"
            }
        }

    @pytest.fixture
    def sample_claim_data(self):
        """Sample claim data for testing."""
        return [
            {
                "member_id": "M12345",
                "member_last_name": "Doe",
                "member_first_name": "John",
                "date_of_birth": "1980-05-15",
                "claim_id": "CLM001",
                "date_of_service": "2024-12-01",
                "dx_code_1": "A01.1",
                "procedure_code_1": "99213"
            },
            {
                "member_id": "M67890",
                "member_last_name": "Smith",
                "member_first_name": "Jane",
                "date_of_birth": "1975-08-20",
                "claim_id": "CLM002",
                "date_of_service": "2024-12-02",
                "dx_code_1": "B02.2",
                "procedure_code_1": "99214"
            }
        ]

    @patch('builtins.open', new_callable=mock_open)
    def test_initialization_success(self, mock_file, mock_layout_config):
        """Test successful initialization of generator."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)

        generator = DiagnosisProcedureClaimGenerator(layout_path="test_layout.json")

        assert generator.layout_path == "test_layout.json"
        assert generator.layout is not None
        assert generator.layout['fileFormat'] == 'xlsx'

    @patch('builtins.open', side_effect=FileNotFoundError)
    def test_load_layout_file_not_found(self, mock_file):
        """Test error handling when layout file is not found."""
        with pytest.raises(FileNotFoundError):
            DiagnosisProcedureClaimGenerator(layout_path="nonexistent.json")

    @patch('builtins.open', new_callable=mock_open, read_data='invalid json')
    def test_load_layout_invalid_json(self, mock_file):
        """Test error handling when layout file contains invalid JSON."""
        with pytest.raises(json.JSONDecodeError):
            DiagnosisProcedureClaimGenerator(layout_path="invalid.json")

    @patch('builtins.open', new_callable=mock_open)
    def test_generate_filename_default(self, mock_file, mock_layout_config):
        """Test filename generation with default date/time."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        filename = generator.generate_filename()

        assert "DiagnosisandProcedureReport.xlsx" in filename
        assert len(filename) > 0



    @patch('builtins.open', new_callable=mock_open)
    def test_generate_filename_custom_date(self, mock_file, mock_layout_config):
        """Test filename generation with custom date."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        filename = generator.generate_filename(date_str="20241215")

        assert filename == "20241215DiagnosisandProcedureReport.xlsx"

    @patch('builtins.open', new_callable=mock_open)
    def test_format_date_various_formats(self, mock_file, mock_layout_config):
        """Test date formatting with various input formats."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        # Test YYYY-MM-DD format
        result = generator._format_date("2024-12-15", "MM/DD/YYYY")
        assert result == "12/15/2024"

        # Test MM/DD/YYYY format (already correct)
        result = generator._format_date("12/15/2024", "MM/DD/YYYY")
        assert result == "12/15/2024"

        # Test YYYYMMDD format
        result = generator._format_date("20241215", "MM/DD/YYYY")
        assert result == "12/15/2024"

        # Test empty value
        result = generator._format_date("", "MM/DD/YYYY")
        assert result == ""

        # Test None value
        result = generator._format_date(None, "MM/DD/YYYY")
        assert result == ""

    @patch('builtins.open', new_callable=mock_open)
    def test_format_date_invalid_format(self, mock_file, mock_layout_config):
        """Test date formatting with invalid date format."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        # Invalid date should return original value
        result = generator._format_date("invalid-date", "MM/DD/YYYY")
        assert result == "invalid-date"

    @patch('builtins.open', new_callable=mock_open)
    def test_format_field_with_none_value(self, mock_file, mock_layout_config):
        """Test field formatting with None value."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        field_config = {"required": False, "default": "N/A"}
        result = generator._format_field("test_field", None, field_config)
        assert result == "N/A"

    @patch('builtins.open', new_callable=mock_open)
    def test_format_field_with_empty_value(self, mock_file, mock_layout_config):
        """Test field formatting with empty value."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        field_config = {"required": False, "default": ""}
        result = generator._format_field("test_field", "", field_config)
        assert result == ""

    @patch('builtins.open', new_callable=mock_open)
    def test_format_field_with_max_length(self, mock_file, mock_layout_config):
        """Test field formatting with max_length truncation."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        field_config = {"max_length": 10}
        result = generator._format_field("test_field", "This is a very long text", field_config)
        assert result == "This is a "
        assert len(result) == 10

    @patch('builtins.open', new_callable=mock_open)
    def test_format_field_with_date_format(self, mock_file, mock_layout_config):
        """Test field formatting with date format."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        field_config = {"format": "MM/DD/YYYY"}
        result = generator._format_field("date_field", "2024-12-15", field_config)
        assert result == "12/15/2024"

    @patch('builtins.open', new_callable=mock_open)
    def test_map_claim_data(self, mock_file, mock_layout_config):
        """Test mapping claim data from API format to output format."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        claim_data = {
            "member_id": "M12345",
            "member_last_name": "Doe",
            "member_first_name": "John",
            "date_of_birth": "1980-05-15",
            "claim_id": "CLM001",
            "date_of_service": "2024-12-01"
        }

        mapped_data = generator._map_claim_data(claim_data)

        assert mapped_data["Member ID"] == "M12345"
        assert mapped_data["Member Last Name"] == "Doe"
        assert mapped_data["Member First Name"] == "John"
        assert mapped_data["Date of Birth"] == "05/15/1980"
        assert mapped_data["Claim ID"] == "CLM001"
        assert mapped_data["Date of Service"] == "12/01/2024"

    @patch('builtins.open', new_callable=mock_open)
    def test_validate_required_fields_success(self, mock_file, mock_layout_config):
        """Test validation of required fields with valid data."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        record = {
            "Member ID": "M12345",
            "Member Last Name": "Doe",
            "Member First Name": "John",
            "Date of Birth": "05/15/1980",
            "Claim ID": "CLM001",
            "Date of Service": "12/01/2024"
        }

        errors = generator._validate_required_fields(record)
        assert len(errors) == 0

    @patch('builtins.open', new_callable=mock_open)
    def test_validate_required_fields_missing(self, mock_file, mock_layout_config):
        """Test validation of required fields with missing data."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        record = {
            "Member ID": "M12345",
            "Member Last Name": "",
            "Member First Name": "John",
            "Date of Birth": "05/15/1980",
            "Claim ID": "",
            "Date of Service": "12/01/2024"
        }

        errors = generator._validate_required_fields(record)
        assert len(errors) == 2
        assert any("Member Last Name" in error for error in errors)
        assert any("Claim ID" in error for error in errors)


    @patch('builtins.open', new_callable=mock_open)
    @patch('pathlib.Path.mkdir')
    @patch('os.path.isfile', return_value=True)
    def test_ensure_output_directory_creates_directory(self, mock_isfile, mock_mkdir, mock_file, mock_layout_config):
        """Test that output directory is created if it doesn't exist."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        output_dir = generator._ensure_output_directory("output/test/file.xlsx")

        mock_mkdir.assert_called_once_with(parents=True, exist_ok=True)
        assert output_dir == "output/test"

    @patch('builtins.open', new_callable=mock_open)
    @patch('pathlib.Path.mkdir')
    @patch('os.path.exists', return_value=True)
    @patch('os.listdir', return_value=['file1.txt', 'file2.txt'])
    @patch('os.path.isfile', return_value=True)
    @patch('os.unlink')
    def test_clear_temp_directory(self, mock_unlink, mock_isfile, mock_listdir, mock_exists, mock_mkdir, mock_file, mock_layout_config):
        """Test clearing temp directory."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        generator._clear_temp_directory("output/temp")

        assert mock_unlink.call_count == 2

    @patch('builtins.open', new_callable=mock_open)
    @patch('os.path.exists', return_value=False)
    def test_clear_temp_directory_not_exists(self, mock_exists, mock_file, mock_layout_config):
        """Test clearing temp directory when it doesn't exist."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        # Should not raise error
        generator._clear_temp_directory("output/temp")

    @patch('builtins.open', new_callable=mock_open)
    @patch('app.utils.diagnosis_procedure_claim_generator.Workbook')
    def test_write_xlsx_file(self, mock_workbook, mock_file, mock_layout_config):
        """Test writing XLSX file."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        # Setup mock workbook
        mock_wb = MagicMock()
        mock_sheet = MagicMock()
        mock_cell = MagicMock()
        mock_cell.column_letter = 'A'
        mock_cell.value = ''
        mock_sheet.cell.return_value = mock_cell

        # Mock column_dimensions with all possible column letters
        mock_column_dim = MagicMock()
        column_dims = {chr(65 + i): mock_column_dim for i in range(26)}  # A-Z
        mock_sheet.column_dimensions = column_dims

        mock_wb.active = mock_sheet
        mock_workbook.return_value = mock_wb

        headers = ["Member ID", "Member Last Name", "Member First Name"]
        mapped_records = [
            {"Member ID": "M12345", "Member Last Name": "Doe", "Member First Name": "John"},
            {"Member ID": "M67890", "Member Last Name": "Smith", "Member First Name": "Jane"}
        ]

        generator._write_xlsx_file("output/test.xlsx", headers, mapped_records)

        mock_wb.save.assert_called_once_with("output/test.xlsx")

    @patch('builtins.open', new_callable=mock_open)
    def test_generate_file_no_data(self, mock_file, mock_layout_config):
        """Test file generation with no claim data."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        result = generator.generate_file([], "output")

        assert result['success'] is False
        assert result['error'] == 'No claim data provided'
        assert result['records_processed'] == 0

    @patch('builtins.open', new_callable=mock_open)
    @patch('pathlib.Path.mkdir')
    @patch('app.utils.diagnosis_procedure_claim_generator.Workbook')
    def test_generate_file_xlsx_success(self, mock_workbook, mock_mkdir, mock_file, mock_layout_config, sample_claim_data):
        """Test successful XLSX file generation."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        # Setup mock workbook
        mock_wb = MagicMock()
        mock_sheet = MagicMock()
        mock_cell = MagicMock()
        mock_cell.column_letter = 'A'
        mock_cell.value = ''
        mock_sheet.cell.return_value = mock_cell

        # Mock column_dimensions with all possible column letters
        mock_column_dim = MagicMock()
        column_dims = {chr(65 + i): mock_column_dim for i in range(26)}  # A-Z
        mock_sheet.column_dimensions = column_dims

        mock_wb.active = mock_sheet
        mock_workbook.return_value = mock_wb

        result = generator.generate_file(sample_claim_data, "output")

        assert result['success'] is True
        assert result['records_processed'] == 2
        assert result['total_input_records'] == 2
        assert 'file_path' in result
        assert 'filename' in result
        mock_wb.save.assert_called_once()

    @patch('builtins.open', new_callable=mock_open)
    @patch('pathlib.Path.mkdir')
    def test_generate_file_csv_success(self, mock_mkdir, mock_file, mock_layout_config, sample_claim_data):
        """Test successful CSV file generation."""
        # Change format to CSV
        csv_config = mock_layout_config.copy()
        csv_config['fileFormat'] = 'csv'
        csv_config['fileNameTemplate'] = '{date}DiagnosisandProcedureReport.csv'

        mock_file.return_value.read.return_value = json.dumps(csv_config)
        generator = DiagnosisProcedureClaimGenerator()

        with patch('csv.DictWriter') as mock_csv_writer:
            mock_writer_instance = MagicMock()
            mock_csv_writer.return_value = mock_writer_instance

            result = generator.generate_file(sample_claim_data, "output")

            assert result['success'] is True
            assert result['records_processed'] == 2
            mock_writer_instance.writeheader.assert_called_once()
            mock_writer_instance.writerows.assert_called_once()

    @patch('builtins.open', new_callable=mock_open)
    @patch('pathlib.Path.mkdir')
    @patch('app.utils.diagnosis_procedure_claim_generator.Workbook')
    def test_generate_file_with_validation_errors(self, mock_workbook, mock_mkdir, mock_file, mock_layout_config):
        """Test file generation with validation errors."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        # Setup mock workbook
        mock_wb = MagicMock()
        mock_sheet = MagicMock()
        mock_wb.active = mock_sheet
        mock_workbook.return_value = mock_wb

        # Invalid claim data (missing required fields)
        invalid_claim_data = [
            {
                "member_id": "M12345",
                "member_last_name": "",  # Missing required field
                "member_first_name": "John",
                "date_of_birth": "1980-05-15",
                "claim_id": "",  # Missing required field
                "date_of_service": "2024-12-01"
            }
        ]

        result = generator.generate_file(invalid_claim_data, "output")

        assert result['success'] is False
        assert result['error'] == 'No valid records after validation'
        assert len(result['validation_errors']) == 1
        assert result['records_processed'] == 0

    @patch('builtins.open', new_callable=mock_open)
    @patch('pathlib.Path.mkdir')
    @patch('app.utils.diagnosis_procedure_claim_generator.Workbook', side_effect=Exception("File write error"))
    def test_generate_file_exception_handling(self, mock_workbook, mock_mkdir, mock_file, mock_layout_config, sample_claim_data):
        """Test file generation exception handling."""
        mock_file.return_value.read.return_value = json.dumps(mock_layout_config)
        generator = DiagnosisProcedureClaimGenerator()

        result = generator.generate_file(sample_claim_data, "output")

        assert result['success'] is False
        assert 'error' in result
        assert result['records_processed'] == 0
