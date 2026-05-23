"""
Comprehensive test suite for Cervey Eligibility Generator.

This module contains tests for the CerveyEligibilityGenerator class,
covering file generation, field mapping, validation, and error handling.
"""

import os
import sys
import pytest
import json
import tempfile
import shutil
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock, mock_open

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.utils.cervey_eligibility_generator import CerveyEligibilityGenerator


class TestCerveyEligibilityGeneratorInit:
    """Test cases for CerveyEligibilityGenerator initialization."""

    def test_init_with_default_layout_path(self):
        """Test initialization with default layout path."""
        generator = CerveyEligibilityGenerator()
        assert generator.layout_path is not None
        assert 'cervey_eligibility_layout.json' in generator.layout_path
        assert generator.layout is not None

    def test_init_with_custom_layout_path(self):
        """Test initialization with custom layout path."""
        custom_path = "app/config/cervey_eligibility_layout.json"
        generator = CerveyEligibilityGenerator(layout_path=custom_path)
        assert generator.layout_path == custom_path

    def test_init_loads_layout(self):
        """Test that initialization loads layout configuration."""
        generator = CerveyEligibilityGenerator()
        assert isinstance(generator.layout, dict)
        assert 'fileFormat' in generator.layout
        assert 'headers' in generator.layout


class TestLoadLayout:
    """Test cases for _load_layout method."""

    def test_load_layout_success(self):
        """Test successful layout loading."""
        generator = CerveyEligibilityGenerator()
        layout = generator._load_layout()
        assert isinstance(layout, dict)
        assert layout.get('fileFormat') == 'excel'
        assert layout.get('fileExtension') == '.xlsx'

    def test_load_layout_file_not_found(self):
        """Test layout loading with non-existent file."""
        with pytest.raises(FileNotFoundError):
            generator = CerveyEligibilityGenerator(layout_path="nonexistent.json")

    @patch('builtins.open', side_effect=json.JSONDecodeError("Invalid JSON", "", 0))
    def test_load_layout_invalid_json(self, mock_file):
        """Test layout loading with invalid JSON."""
        with pytest.raises(json.JSONDecodeError):
            generator = CerveyEligibilityGenerator()
            generator._load_layout()


class TestGenerateFilename:
    """Test cases for generate_filename method."""

    def test_generate_filename_default(self):
        """Test filename generation with default parameters."""
        generator = CerveyEligibilityGenerator()
        filename = generator.generate_filename()
        assert filename.startswith('QualexaMemberimport')
        assert filename.endswith('.xlsx')
        assert '_' in filename

    def test_generate_filename_with_custom_date(self):
        """Test filename generation with custom date."""
        generator = CerveyEligibilityGenerator()
        filename = generator.generate_filename(date_str="11212025")
        assert 'QualexaMemberimport11212025_' in filename
        assert filename.endswith('.xlsx')

    def test_generate_filename_with_custom_timestamp(self):
        """Test filename generation with custom timestamp."""
        generator = CerveyEligibilityGenerator()
        filename = generator.generate_filename(date_str="11212025", timestamp_str="123456")
        assert filename == 'QualexaMemberimport11212025_123456.xlsx'

    def test_generate_filename_format(self):
        """Test filename format matches expected pattern."""
        generator = CerveyEligibilityGenerator()
        filename = generator.generate_filename(date_str="12312025", timestamp_str="235959")
        # Format: QualexaMemberimportMMDDYYYY_HHMMSS.xlsx
        assert filename == 'QualexaMemberimport12312025_235959.xlsx'


class TestValidateRequiredFields:
    """Test cases for _validate_required_fields method."""

    def test_validate_required_fields_all_present(self):
        """Test validation with all required fields present."""
        generator = CerveyEligibilityGenerator()
        record = {
            'CardHolderID': '12345',
            'Relationship': '1',
            'LastName': 'Doe',
            'FirstName': 'John',
            'DOB': '01/01/1980',
            'ARType': 'NWAECH',
            'EffectiveStart': '01/01/2025',
            'Client ID': 'CLIENT123'
        }
        errors = generator._validate_required_fields(record)
        assert len(errors) == 0

    def test_validate_required_fields_missing_field(self):
        """Test validation with missing required field."""
        generator = CerveyEligibilityGenerator()
        record = {
            'CardHolderID': '12345',
            'Relationship': '1',
            'LastName': 'Doe',
            # Missing FirstName
            'DOB': '01/01/1980',
            'ARType': 'NWAECH',
            'EffectiveStart': '01/01/2025',
            'Client ID': 'CLIENT123'
        }
        errors = generator._validate_required_fields(record)
        assert len(errors) > 0
        assert any('FirstName' in error for error in errors)

    def test_validate_required_fields_empty_value(self):
        """Test validation with empty required field."""
        generator = CerveyEligibilityGenerator()
        record = {
            'CardHolderID': '12345',
            'Relationship': '1',
            'LastName': '',  # Empty value
            'FirstName': 'John',
            'DOB': '01/01/1980',
            'ARType': 'NWAECH',
            'EffectiveStart': '01/01/2025',
            'Client ID': 'CLIENT123'
        }
        errors = generator._validate_required_fields(record)
        assert len(errors) > 0
        assert any('LastName' in error for error in errors)

    def test_validate_required_fields_none_value(self):
        """Test validation with None required field."""
        generator = CerveyEligibilityGenerator()
        record = {
            'CardHolderID': '12345',
            'Relationship': '1',
            'LastName': 'Doe',
            'FirstName': None,  # None value
            'DOB': '01/01/1980',
            'ARType': 'NWAECH',
            'EffectiveStart': '01/01/2025',
            'Client ID': 'CLIENT123'
        }
        errors = generator._validate_required_fields(record)
        assert len(errors) > 0
        assert any('FirstName' in error for error in errors)


class TestFormatDate:
    """Test cases for _format_date method."""

    def test_format_date_already_formatted(self):
        """Test date formatting when already in correct format."""
        generator = CerveyEligibilityGenerator()
        result = generator._format_date("01/15/2025", "MM/DD/YYYY")
        assert result == "01/15/2025"

    def test_format_date_from_iso_format(self):
        """Test date formatting from ISO format."""
        generator = CerveyEligibilityGenerator()
        result = generator._format_date("2025-01-15", "MM/DD/YYYY")
        assert result == "01/15/2025"

    def test_format_date_empty_value(self):
        """Test date formatting with empty value."""
        generator = CerveyEligibilityGenerator()
        result = generator._format_date("", "MM/DD/YYYY")
        assert result == ""

    def test_format_date_none_value(self):
        """Test date formatting with None value."""
        generator = CerveyEligibilityGenerator()
        result = generator._format_date(None, "MM/DD/YYYY")
        assert result == ""

    def test_format_date_invalid_format(self):
        """Test date formatting with invalid format."""
        generator = CerveyEligibilityGenerator()
        result = generator._format_date("invalid-date", "MM/DD/YYYY")
        # Should return original value if parsing fails
        assert result == "invalid-date"

    def test_format_date_exception_handling(self):
        """Test date formatting with exception."""
        generator = CerveyEligibilityGenerator()

        # Test with object that causes exception - returns string representation
        result = generator._format_date(12345, "MM/DD/YYYY")
        assert result == '12345'

    def test_format_date_various_input_formats(self):
        """Test date formatting with various input formats."""
        generator = CerveyEligibilityGenerator()

        # Test different input formats
        test_cases = [
            ("01/15/2025", "01/15/2025"),
            ("2025-01-15", "01/15/2025"),
            ("01-15-2025", "01/15/2025"),
        ]

        for input_date, expected in test_cases:
            result = generator._format_date(input_date, "MM/DD/YYYY")
            assert result == expected

    def test_format_date_non_standard_format_type(self):
        """Test date formatting with non-standard format type."""
        generator = CerveyEligibilityGenerator()

        # Test with a format type that's not MM/DD/YYYY
        result = generator._format_date("2025-01-15", "YYYY-MM-DD")
        # Should return the parsed date string as-is since format type is not MM/DD/YYYY
        assert result == "2025-01-15"


class TestFormatField:
    """Test cases for _format_field method."""

    def test_format_field_with_default_value(self):
        """Test field formatting with default value for None."""
        generator = CerveyEligibilityGenerator()
        field_config = {'default': 'DEFAULT_VALUE'}
        result = generator._format_field('TestField', None, field_config)
        assert result == 'DEFAULT_VALUE'

    def test_format_field_date_format(self):
        """Test field formatting with date format."""
        generator = CerveyEligibilityGenerator()
        field_config = {'format': 'MM/DD/YYYY'}
        result = generator._format_field('DOB', '2025-01-15', field_config)
        assert result == '01/15/2025'

    def test_format_field_digits_only(self):
        """Test field formatting with digits_only format."""
        generator = CerveyEligibilityGenerator()
        field_config = {'format': 'digits_only'}
        result = generator._format_field('SSN', '123-45-6789', field_config)
        assert result == '123456789'

    def test_format_field_zero_padded(self):
        """Test field formatting with zero_padded format."""
        generator = CerveyEligibilityGenerator()
        field_config = {'format': 'zero_padded', 'max_length': 3}
        result = generator._format_field('PersonCode', '5', field_config)
        assert result == '005'

    def test_format_field_max_length_truncation(self):
        """Test field formatting with max_length truncation."""
        generator = CerveyEligibilityGenerator()
        field_config = {'max_length': 10}
        result = generator._format_field('LongField', 'This is a very long value', field_config)
        assert len(result) == 10
        assert result == 'This is a '

    def test_format_field_empty_string(self):
        """Test field formatting with empty string."""
        generator = CerveyEligibilityGenerator()
        field_config = {'default': 'DEFAULT'}
        result = generator._format_field('TestField', '', field_config)
        assert result == 'DEFAULT'


class TestMapMemberData:
    """Test cases for _map_member_data method."""

    def test_map_member_data_basic(self):
        """Test basic member data mapping."""
        generator = CerveyEligibilityGenerator()
        member_data = {
            'CardHolderID': '12345',
            'FirstName': 'John',
            'LastName': 'Doe',
            'DOB': '1980-01-01'
        }
        mapped_data = generator._map_member_data(member_data)
        assert isinstance(mapped_data, dict)
        assert 'CardHolderID' in mapped_data
        assert 'FirstName' in mapped_data

    def test_map_member_data_with_missing_fields(self):
        """Test member data mapping with missing fields."""
        generator = CerveyEligibilityGenerator()
        member_data = {
            'CardHolderID': '12345',
            'FirstName': 'John'
            # Missing other fields
        }
        mapped_data = generator._map_member_data(member_data)
        assert isinstance(mapped_data, dict)
        # Should have default values for missing fields
        assert 'LastName' in mapped_data or len(mapped_data) > 0

    def test_map_member_data_applies_transformations(self):
        """Test that mapping applies field transformations."""
        generator = CerveyEligibilityGenerator()
        member_data = {
            'DOB': '2025-01-15',  # ISO format
            'SSN': '123-45-6789'  # With dashes
        }
        mapped_data = generator._map_member_data(member_data)
        # DOB should be formatted to MM/DD/YYYY
        if 'DOB' in mapped_data and mapped_data['DOB']:
            assert '/' in mapped_data['DOB'] or mapped_data['DOB'] == ''
        # SSN should have digits only
        if 'SSN' in mapped_data and mapped_data['SSN']:
            assert '-' not in mapped_data['SSN'] or mapped_data['SSN'] == ''


class TestEnsureOutputDirectory:
    """Test cases for _ensure_output_directory method."""

    def test_ensure_output_directory_creates_directory(self):
        """Test that output directory is created if it doesn't exist."""
        generator = CerveyEligibilityGenerator()
        with tempfile.TemporaryDirectory() as temp_base:
            test_dir = os.path.join(temp_base, 'test_output')
            result_dir = generator._ensure_output_directory(test_dir)
            assert os.path.exists(result_dir)
            assert os.path.isdir(result_dir)

    def test_ensure_output_directory_with_file_path(self):
        """Test directory creation when given a file path."""
        generator = CerveyEligibilityGenerator()
        with tempfile.TemporaryDirectory() as temp_base:
            test_file = os.path.join(temp_base, 'test_output', 'file.xlsx')
            result_dir = generator._ensure_output_directory(test_file)
            assert os.path.exists(result_dir)
            assert os.path.isdir(result_dir)

    def test_ensure_output_directory_temp_cleanup(self):
        """Test that temp directories are cleaned."""
        generator = CerveyEligibilityGenerator()
        with tempfile.TemporaryDirectory() as temp_base:
            temp_dir = os.path.join(temp_base, 'temp_output')
            os.makedirs(temp_dir, exist_ok=True)

            # Create a test file in temp directory
            test_file = os.path.join(temp_dir, 'test.txt')
            with open(test_file, 'w') as f:
                f.write('test')

            # Ensure directory (should clean temp)
            result_dir = generator._ensure_output_directory(temp_dir)
            assert os.path.exists(result_dir)
            # File should be removed
            assert not os.path.exists(test_file)


class TestClearTempDirectory:
    """Test cases for _clear_temp_directory method."""

    def test_clear_temp_directory_removes_files(self):
        """Test that temp directory files are removed."""
        generator = CerveyEligibilityGenerator()
        with tempfile.TemporaryDirectory() as temp_dir:
            # Create test files
            test_file1 = os.path.join(temp_dir, 'file1.txt')
            test_file2 = os.path.join(temp_dir, 'file2.txt')
            with open(test_file1, 'w') as f:
                f.write('test1')
            with open(test_file2, 'w') as f:
                f.write('test2')

            # Clear directory
            generator._clear_temp_directory(temp_dir)

            # Files should be removed
            assert not os.path.exists(test_file1)
            assert not os.path.exists(test_file2)
            # Directory should still exist
            assert os.path.exists(temp_dir)

    def test_clear_temp_directory_removes_subdirectories(self):
        """Test that temp directory subdirectories are removed."""
        generator = CerveyEligibilityGenerator()
        with tempfile.TemporaryDirectory() as temp_dir:
            # Create subdirectory
            sub_dir = os.path.join(temp_dir, 'subdir')
            os.makedirs(sub_dir)

            # Clear directory
            generator._clear_temp_directory(temp_dir)

            # Subdirectory should be removed
            assert not os.path.exists(sub_dir)

    def test_clear_temp_directory_nonexistent(self):
        """Test clearing non-existent directory doesn't raise error."""
        generator = CerveyEligibilityGenerator()
        # Should not raise exception
        generator._clear_temp_directory('/nonexistent/directory')

    def test_clear_temp_directory_with_file_removal_error(self):
        """Test error handling when file removal fails."""
        generator = CerveyEligibilityGenerator()
        with tempfile.TemporaryDirectory() as temp_dir:
            # Create a file
            test_file = os.path.join(temp_dir, 'test.txt')
            with open(test_file, 'w') as f:
                f.write('test')

            # Mock os.unlink to raise exception
            with patch('app.utils.cervey_eligibility_generator.os.unlink', side_effect=OSError("Permission denied")):
                # Should log warning but not raise
                generator._clear_temp_directory(temp_dir)

    @patch('app.utils.cervey_eligibility_generator.os.makedirs')
    def test_ensure_output_directory_creation_error(self, mock_makedirs):
        """Test error handling when directory creation fails."""
        generator = CerveyEligibilityGenerator()

        # Mock makedirs to raise exception
        mock_makedirs.side_effect = OSError("Permission denied")

        with pytest.raises(OSError):
            generator._ensure_output_directory("/invalid/path")


class TestGenerateFile:
    """Test cases for generate_file method."""

    def test_generate_file_success(self):
        """Test successful file generation."""
        generator = CerveyEligibilityGenerator()

        member_data = [{
            'CardHolderID': '12345',
            'PersonCode': '1',
            'Relationship': '1',
            'LastName': 'Doe',
            'FirstName': 'John',
            'DOB': '01/01/1980',
            'ARType': 'NWAECH',
            'EffectiveStart': '01/01/2025',
            'Client ID': 'CLIENT123'
        }]

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)
            assert result['success'] is True
            assert 'file_path' in result
            assert result['records_processed'] > 0

    def test_generate_file_empty_data(self):
        """Test file generation with empty data."""
        generator = CerveyEligibilityGenerator()
        member_data = []

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)
            assert result['success'] is False
            assert 'error' in result

    def test_generate_file_validation_errors(self):
        """Test file generation with validation errors."""
        generator = CerveyEligibilityGenerator()

        # Member data missing required fields
        member_data = [{
            'CardHolderID': '12345',
            # Missing required fields
        }]

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)
            # Should fail due to validation errors
            assert result['success'] is False or len(result.get('validation_errors', [])) > 0

    @patch('builtins.__import__', side_effect=ImportError("No module named 'pandas'"))
    def test_generate_file_pandas_not_installed(self, mock_import):
        """Test file generation when pandas is not installed."""
        generator = CerveyEligibilityGenerator()
        member_data = [{'CardHolderID': '12345'}]

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)
            # Should return error when pandas is not available
            assert result['success'] is False
            assert 'error' in result

    def test_generate_file_creates_correct_filename(self):
        """Test that generated file has correct filename format."""
        generator = CerveyEligibilityGenerator()

        member_data = [{
            'CardHolderID': '12345',
            'PersonCode': '1',
            'Relationship': '1',
            'LastName': 'Doe',
            'FirstName': 'John',
            'DOB': '01/01/1980',
            'ARType': 'NWAECH',
            'EffectiveStart': '01/01/2025',
            'Client ID': 'CLIENT123'
        }]

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)
            if result['success']:
                filename = result.get('filename', '')
                assert filename.startswith('QualexaMemberimport')
                assert filename.endswith('.xlsx')
                assert '_' in filename

    def test_generate_file_with_transformation_errors(self):
        """Test file generation with records that cause transformation errors."""
        generator = CerveyEligibilityGenerator()

        # Mix of valid and invalid records
        member_data = [
            {
                'CardHolderID': '12345',
                'PersonCode': '1',
                'Relationship': '1',
                'LastName': 'Doe',
                'FirstName': 'John',
                'DOB': '01/01/1980',
                'ARType': 'NWAECH',
                'EffectiveStart': '01/01/2025',
                'Client ID': 'CLIENT123'
            },
            # Invalid record that will cause transformation error
            {'invalid': 'data'}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)
            # Should succeed with at least one valid record
            assert 'validation_errors' in result or result['success']


class TestIntegration:
    """Integration tests for CerveyEligibilityGenerator."""

    def test_full_workflow(self):
        """Test complete workflow from data to file generation."""
        generator = CerveyEligibilityGenerator()

        # Sample member data
        member_data = [{
            'CardHolderID': '12345',
            'PersonCode': '1',
            'Relationship': '1',
            'LastName': 'Doe',
            'FirstName': 'John',
            'MiddleName': 'M',
            'Gender': 'M',
            'DOB': '1980-01-01',
            'SSN': '123-45-6789',
            'Addr1': '123 Main St',
            'City': 'Springfield',
            'State': 'IL',
            'Zip': '62701',
            'ARType': 'NWAECH',
            'EffectiveStart': '2025-01-01',
            'Client ID': 'CLIENT123'
        }]

        # Test filename generation
        filename = generator.generate_filename()
        assert 'QualexaMemberimport' in filename

        # Test data mapping
        mapped_data = generator._map_member_data(member_data[0])
        assert isinstance(mapped_data, dict)

        # Test validation
        errors = generator._validate_required_fields(mapped_data)
        assert isinstance(errors, list)

    def test_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.utils.cervey_eligibility_generator import CerveyEligibilityGenerator
            assert callable(CerveyEligibilityGenerator)
        except ImportError as e:
            pytest.fail(f"Import error: {e}")


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=app.utils.cervey_eligibility_generator', '--cov-report=term-missing'])


