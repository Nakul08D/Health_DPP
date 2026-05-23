"""
Tests for CAS to Cervey Eligibility Generator.
"""

import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, mock_open, MagicMock

from app.utils.cas_to_cervey_eligibility_generator import (
    CASToCerveyEligibilityGenerator,
    DATE_FORMAT_MM_DD_YYYY
)


class TestCASToCerveyEligibilityGeneratorInit(unittest.TestCase):
    """Test initialization of CAS to Cervey eligibility generator."""

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_init_with_default_layout_path(self, mock_load_layout):
        """Test initialization with default layout path."""
        mock_load_layout.return_value = {'test': 'layout'}
        
        generator = CASToCerveyEligibilityGenerator()
        
        assert generator.layout_path.endswith('cas_to_cervey_eligibility_layout.json')
        assert generator.layout == {'test': 'layout'}
        mock_load_layout.assert_called_once()

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_init_with_custom_layout_path(self, mock_load_layout):
        """Test initialization with custom layout path."""
        mock_load_layout.return_value = {'custom': 'layout'}
        custom_path = '/custom/path/layout.json'
        
        generator = CASToCerveyEligibilityGenerator(layout_path=custom_path)
        
        assert generator.layout_path == custom_path
        assert generator.layout == {'custom': 'layout'}
        mock_load_layout.assert_called_once()


class TestCASToCerveyEligibilityGeneratorLoadLayout(unittest.TestCase):
    """Test layout loading functionality."""

    def test_load_layout_success(self):
        """Test successful layout loading."""
        layout_data = {
            'fileNameTemplate': 'Test_{date}_{timestamp}',
            'fileExtension': '.xlsx',
            'headers': ['Field1', 'Field2']
        }
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(layout_data, f)
            temp_path = f.name
        
        try:
            generator = CASToCerveyEligibilityGenerator(layout_path=temp_path)
            assert generator.layout == layout_data
        finally:
            os.unlink(temp_path)

    def test_load_layout_file_not_found(self):
        """Test layout loading with non-existent file."""
        with self.assertRaises(FileNotFoundError):
            CASToCerveyEligibilityGenerator(layout_path='/nonexistent/path/layout.json')

    def test_load_layout_invalid_json(self):
        """Test layout loading with invalid JSON."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write('{ invalid json content }')
            temp_path = f.name
        
        try:
            with self.assertRaises(json.JSONDecodeError):
                CASToCerveyEligibilityGenerator(layout_path=temp_path)
        finally:
            os.unlink(temp_path)


class TestCASToCerveyEligibilityGeneratorFilename(unittest.TestCase):
    """Test filename generation functionality."""

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_generate_filename_with_custom_date_and_timestamp(self, mock_load_layout):
        """Test filename generation with custom date and timestamp."""
        mock_load_layout.return_value = {
            'fileNameTemplate': 'CAS_eligibility_{date}',
            'fileExtension': '.xlsx'
        }

        generator = CASToCerveyEligibilityGenerator()
        filename = generator.generate_filename(date_str='20260217', timestamp_str='143000')

        assert filename == 'CAS_eligibility_20260217.xlsx'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    @patch('app.utils.cas_to_cervey_eligibility_generator.datetime')
    def test_generate_filename_with_default_date_and_timestamp(self, mock_datetime, mock_load_layout):
        """Test filename generation with default date and timestamp."""
        mock_load_layout.return_value = {
            'fileNameTemplate': 'CAS_eligibility_{date}',
            'fileExtension': '.xlsx'
        }

        mock_now = MagicMock()
        mock_now.strftime.side_effect = lambda fmt: '20260217' if '%Y%m%d' in fmt else '143000'
        mock_datetime.now.return_value = mock_now

        generator = CASToCerveyEligibilityGenerator()
        filename = generator.generate_filename()

        assert filename == 'CAS_eligibility_20260217.xlsx'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_generate_filename_with_missing_template(self, mock_load_layout):
        """Test filename generation with missing template in layout."""
        mock_load_layout.return_value = {}

        generator = CASToCerveyEligibilityGenerator()
        filename = generator.generate_filename(date_str='20260217', timestamp_str='143000')

        assert filename == 'CAS_eligibility_20260217.xlsx'


class TestCASToCerveyEligibilityGeneratorValidation(unittest.TestCase):
    """Test field validation functionality."""

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_validate_required_fields_all_present(self, mock_load_layout):
        """Test validation with all required fields present."""
        mock_load_layout.return_value = {
            'field_mappings': {
                'CardholderID': {'required': True},
                'PersonCode': {'required': True},
                'FirstName': {'required': False}
            }
        }
        
        generator = CASToCerveyEligibilityGenerator()
        record = {
            'CardholderID': '12345',
            'PersonCode': '01',
            'FirstName': 'John'
        }
        
        errors = generator._validate_required_fields(record)
        assert errors == []

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_validate_required_fields_missing(self, mock_load_layout):
        """Test validation with missing required fields."""
        mock_load_layout.return_value = {
            'field_mappings': {
                'CardholderID': {'required': True},
                'PersonCode': {'required': True},
                'EffectiveStart': {'required': True}
            }
        }

        generator = CASToCerveyEligibilityGenerator()
        record = {
            'CardholderID': '12345',
            'PersonCode': ''
        }

        errors = generator._validate_required_fields(record)
        assert len(errors) == 2
        assert "Required field 'PersonCode' is missing or empty" in errors
        assert "Required field 'EffectiveStart' is missing or empty" in errors

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_validate_required_fields_empty_string(self, mock_load_layout):
        """Test validation with empty string values."""
        mock_load_layout.return_value = {
            'field_mappings': {
                'CardholderID': {'required': True}
            }
        }

        generator = CASToCerveyEligibilityGenerator()
        record = {'CardholderID': '   '}

        errors = generator._validate_required_fields(record)
        assert len(errors) == 1
        assert "Required field 'CardholderID' is missing or empty" in errors


class TestCASToCerveyEligibilityGeneratorDateFormatting(unittest.TestCase):
    """Test date formatting functionality."""

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_date_empty_value(self, mock_load_layout):
        """Test date formatting with empty value."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        assert generator._format_date(None) == ""
        assert generator._format_date("") == ""
        assert generator._format_date("   ") == ""

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_date_already_formatted(self, mock_load_layout):
        """Test date formatting with already formatted date."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_date("02/17/2026", DATE_FORMAT_MM_DD_YYYY)
        assert result == "02/17/2026"

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_date_from_iso_format(self, mock_load_layout):
        """Test date formatting from ISO format."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_date("2026-02-17", DATE_FORMAT_MM_DD_YYYY)
        assert result == "02/17/2026"

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_date_from_various_formats(self, mock_load_layout):
        """Test date formatting from various input formats."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        # Test MM/DD/YYYY format (already formatted, returned as-is)
        assert generator._format_date("02/17/2026") == "02/17/2026"

        # Test YYYY-MM-DD format (converted to MM/DD/YYYY)
        assert generator._format_date("2026-02-17") == "02/17/2026"

        # Test MM-DD-YYYY format (converted to MM/DD/YYYY)
        assert generator._format_date("02-17-2026") == "02/17/2026"

        # Test YYYY/MM/DD format (has "/" so returned as-is per line 125-126)
        result = generator._format_date("2026/02/17")
        assert result == "2026/02/17"

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_date_invalid_format(self, mock_load_layout):
        """Test date formatting with invalid format."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        # Invalid date format should return original string
        result = generator._format_date("invalid-date")
        assert result == "invalid-date"


class TestCASToCerveyEligibilityGeneratorFieldFormatting(unittest.TestCase):
    """Test field formatting functionality."""

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_none_value(self, mock_load_layout):
        """Test field formatting with None value."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field('TestField', None, {'default': 'N/A'})
        assert result == 'N/A'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_empty_string(self, mock_load_layout):
        """Test field formatting with empty string."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field('TestField', '   ', {'default': ''})
        assert result == ''

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_date_format(self, mock_load_layout):
        """Test field formatting with date format."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field('DOB', '2026-02-17', {'format': DATE_FORMAT_MM_DD_YYYY})
        assert result == '02/17/2026'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_digits_only(self, mock_load_layout):
        """Test field formatting with digits_only format."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field('SSN', '123-45-6789', {'format': 'digits_only'})
        assert result == '123456789'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_digits_only_strips_formatting_to_max_length(self, mock_load_layout):
        """Home-style phone: non-digits removed, fits Cervey 10-digit cap."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field(
            'Homephone',
            '(999) 999-9999',
            {'format': 'digits_only', 'max_length': 10},
        )
        assert result == '9999999999'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_digits_only_drops_leading_country_one(self, mock_load_layout):
        """NANP 11 digits with leading 1 reduced to 10."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field(
            'Homephone',
            '19995551234',
            {'format': 'digits_only', 'max_length': 10},
        )
        assert result == '9995551234'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_zero_padded(self, mock_load_layout):
        """Test field formatting with zero_padded format."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field('PersonCode', '5', {'format': 'zero_padded', 'max_length': 2})
        assert result == '05'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_max_length_truncation(self, mock_load_layout):
        """Test field formatting with max_length truncation."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field('State', 'California', {'max_length': 2})
        assert result == 'Ca'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_no_truncation_needed(self, mock_load_layout):
        """Test field formatting when no truncation is needed."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field('State', 'CA', {'max_length': 2})
        assert result == 'CA'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_format_field_default_string_format(self, mock_load_layout):
        """Test field formatting with default string format."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        result = generator._format_field('FirstName', '  John  ', {})
        assert result == 'John'


class TestCASToCerveyEligibilityGeneratorDataMapping(unittest.TestCase):
    """Test data mapping functionality."""

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_map_member_data_complete(self, mock_load_layout):
        """Test mapping complete member data."""
        mock_load_layout.return_value = {
            'field_mappings': {
                'CardholderID': {'source': 'CardholderID', 'required': True},
                'FirstName': {'source': 'FirstName', 'required': False},
                'DOB': {'source': 'DOB', 'format': DATE_FORMAT_MM_DD_YYYY}
            }
        }

        generator = CASToCerveyEligibilityGenerator()
        member_data = {
            'CardholderID': '12345',
            'FirstName': 'John',
            'DOB': '2026-02-17'
        }

        result = generator._map_member_data(member_data)

        assert result['CardholderID'] == '12345'
        assert result['FirstName'] == 'John'
        assert result['DOB'] == '02/17/2026'

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_map_member_data_partial(self, mock_load_layout):
        """Test mapping partial member data."""
        mock_load_layout.return_value = {
            'field_mappings': {
                'CardholderID': {'source': 'CardholderID', 'default': ''},
                'FirstName': {'source': 'FirstName', 'default': ''},
                'LastName': {'source': 'LastName', 'default': ''}
            }
        }

        generator = CASToCerveyEligibilityGenerator()
        member_data = {
            'CardholderID': '12345'
        }

        result = generator._map_member_data(member_data)

        assert result['CardholderID'] == '12345'
        assert result['FirstName'] == ''
        assert result['LastName'] == ''


class TestCASToCerveyEligibilityGeneratorDirectoryHandling(unittest.TestCase):
    """Test directory handling functionality."""

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_ensure_output_directory_file_path(self, mock_load_layout):
        """Test ensuring output directory with file path."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = os.path.join(temp_dir, 'subdir', 'output.xlsx')
            result_dir = generator._ensure_output_directory(file_path)

            assert os.path.exists(result_dir)
            assert result_dir == os.path.join(temp_dir, 'subdir')

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_ensure_output_directory_dir_path(self, mock_load_layout):
        """Test ensuring output directory with directory path."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        with tempfile.TemporaryDirectory() as temp_dir:
            subdir = os.path.join(temp_dir, 'output')
            result_dir = generator._ensure_output_directory(subdir)

            assert os.path.exists(result_dir)
            assert result_dir == subdir

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._clear_temp_directory')
    def test_ensure_output_directory_temp_folder(self, mock_clear_temp, mock_load_layout):
        """Test ensuring output directory with temp folder."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_subdir = os.path.join(temp_dir, 'temp_output')
            result_dir = generator._ensure_output_directory(temp_subdir)

            assert os.path.exists(result_dir)
            mock_clear_temp.assert_called_once_with(temp_subdir)

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_clear_temp_directory_with_files(self, mock_load_layout):
        """Test clearing temp directory with files."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        with tempfile.TemporaryDirectory() as temp_dir:
            # Create some test files
            file1 = os.path.join(temp_dir, 'file1.txt')
            file2 = os.path.join(temp_dir, 'file2.txt')
            with open(file1, 'w') as f:
                f.write('test1')
            with open(file2, 'w') as f:
                f.write('test2')

            generator._clear_temp_directory(temp_dir)

            assert len(os.listdir(temp_dir)) == 0

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_clear_temp_directory_with_subdirectories(self, mock_load_layout):
        """Test clearing temp directory with subdirectories."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        with tempfile.TemporaryDirectory() as temp_dir:
            # Create subdirectory with files
            subdir = os.path.join(temp_dir, 'subdir')
            os.makedirs(subdir)
            with open(os.path.join(subdir, 'file.txt'), 'w') as f:
                f.write('test')

            generator._clear_temp_directory(temp_dir)

            assert len(os.listdir(temp_dir)) == 0

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_clear_temp_directory_nonexistent(self, mock_load_layout):
        """Test clearing non-existent temp directory."""
        mock_load_layout.return_value = {}
        generator = CASToCerveyEligibilityGenerator()

        # Should not raise exception
        generator._clear_temp_directory('/nonexistent/directory')


class TestCASToCerveyEligibilityGeneratorFileGeneration(unittest.TestCase):
    """Test file generation functionality."""

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_generate_file_success(self, mock_load_layout):
        """Test successful file generation."""
        mock_load_layout.return_value = {
            'fileNameTemplate': 'Test_{date}_{timestamp}',
            'fileExtension': '.xlsx',
            'sheetName': 'Members',
            'headers': ['CardholderID', 'FirstName', 'LastName'],
            'field_mappings': {
                'CardholderID': {'source': 'CardholderID', 'required': True},
                'FirstName': {'source': 'FirstName', 'required': False},
                'LastName': {'source': 'LastName', 'required': False}
            }
        }

        generator = CASToCerveyEligibilityGenerator()

        member_data = [
            {'CardholderID': '12345', 'FirstName': 'John', 'LastName': 'Doe'},
            {'CardholderID': '67890', 'FirstName': 'Jane', 'LastName': 'Smith'}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)

            assert result['success'] is True
            assert result['records_processed'] == 2
            assert result['total_input_records'] == 2
            assert result['validation_errors'] == []
            assert os.path.exists(result['file_path'])
            assert result['file_path'].endswith('.xlsx')

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_generate_file_with_validation_errors(self, mock_load_layout):
        """Test file generation with validation errors."""
        mock_load_layout.return_value = {
            'fileNameTemplate': 'Test_{date}_{timestamp}',
            'fileExtension': '.xlsx',
            'sheetName': 'Members',
            'headers': ['CardholderID', 'FirstName'],
            'field_mappings': {
                'CardholderID': {'source': 'CardholderID', 'required': True},
                'FirstName': {'source': 'FirstName', 'required': False}
            }
        }

        generator = CASToCerveyEligibilityGenerator()

        member_data = [
            {'CardholderID': '12345', 'FirstName': 'John'},
            {'CardholderID': '', 'FirstName': 'Jane'},  # Missing required field
            {'CardholderID': '67890', 'FirstName': 'Bob'}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)

            assert result['success'] is True
            assert result['records_processed'] == 2  # Only valid records
            assert result['total_input_records'] == 3
            assert len(result['validation_errors']) > 0

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_generate_file_no_valid_records(self, mock_load_layout):
        """Test file generation with no valid records."""
        mock_load_layout.return_value = {
            'fileNameTemplate': 'Test_{date}_{timestamp}',
            'fileExtension': '.xlsx',
            'sheetName': 'Members',
            'headers': ['CardholderID'],
            'field_mappings': {
                'CardholderID': {'source': 'CardholderID', 'required': True}
            }
        }

        generator = CASToCerveyEligibilityGenerator()

        member_data = [
            {'CardholderID': ''},  # Missing required field
            {'CardholderID': None}  # Missing required field
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)

            assert result['success'] is False
            assert 'No valid records' in result['error']

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_generate_file_pandas_import_error(self, mock_load_layout):
        """Test file generation when pandas is not available."""
        mock_load_layout.return_value = {
            'field_mappings': {}
        }

        generator = CASToCerveyEligibilityGenerator()

        with patch('builtins.__import__', side_effect=ImportError('pandas not found')):
            with tempfile.TemporaryDirectory() as temp_dir:
                result = generator.generate_file([], temp_dir)

                assert result['success'] is False
                assert 'pandas' in result['error'].lower() or 'import' in result['error'].lower()

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_generate_file_with_specific_filename(self, mock_load_layout):
        """Test file generation with specific filename."""
        mock_load_layout.return_value = {
            'sheetName': 'Members',
            'headers': ['CardholderID'],
            'field_mappings': {
                'CardholderID': {'source': 'CardholderID', 'required': True}
            }
        }

        generator = CASToCerveyEligibilityGenerator()

        member_data = [
            {'CardholderID': '12345'}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            specific_file = os.path.join(temp_dir, 'specific_output.xlsx')
            result = generator.generate_file(member_data, specific_file)

            assert result['success'] is True
            assert result['file_path'] == specific_file
            assert result['filename'] == 'specific_output.xlsx'
            assert os.path.exists(specific_file)

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_generate_file_transformation_error(self, mock_load_layout):
        """Test file generation with transformation error."""
        mock_load_layout.return_value = {
            'fileNameTemplate': 'Test_{date}_{timestamp}',
            'fileExtension': '.xlsx',
            'sheetName': 'Members',
            'headers': ['CardholderID'],
            'field_mappings': {
                'CardholderID': {'source': 'CardholderID', 'required': True}
            }
        }

        generator = CASToCerveyEligibilityGenerator()

        # Create member data that will cause transformation error
        member_data = [
            {'CardholderID': '12345'},
            {'CardholderID': '67890'}
        ]

        # Mock _map_member_data to raise exception for second record
        original_map = generator._map_member_data
        call_count = [0]

        def mock_map(data):
            call_count[0] += 1
            if call_count[0] == 2:
                raise ValueError("Transformation error")
            return original_map(data)

        with patch.object(generator, '_map_member_data', side_effect=mock_map):
            with tempfile.TemporaryDirectory() as temp_dir:
                result = generator.generate_file(member_data, temp_dir)

                assert result['success'] is True
                assert result['records_processed'] == 1  # Only first record processed
                assert len(result['validation_errors']) > 0

    @patch('app.utils.cas_to_cervey_eligibility_generator.CASToCerveyEligibilityGenerator._load_layout')
    def test_generate_file_column_ordering(self, mock_load_layout):
        """Test that generated file has columns in correct order."""
        mock_load_layout.return_value = {
            'fileNameTemplate': 'Test_{date}_{timestamp}',
            'fileExtension': '.xlsx',
            'sheetName': 'Members',
            'headers': ['CardholderID', 'FirstName', 'LastName'],  # Specific order
            'field_mappings': {
                'LastName': {'source': 'LastName', 'required': False},
                'CardholderID': {'source': 'CardholderID', 'required': True},
                'FirstName': {'source': 'FirstName', 'required': False}
            }
        }

        generator = CASToCerveyEligibilityGenerator()

        member_data = [
            {'LastName': 'Doe', 'CardholderID': '12345', 'FirstName': 'John'}
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            result = generator.generate_file(member_data, temp_dir)

            assert result['success'] is True

            # Verify file was created and columns are in correct order
            import pandas as pd
            df = pd.read_excel(result['file_path'])
            assert list(df.columns) == ['CardholderID', 'FirstName', 'LastName']


if __name__ == '__main__':
    unittest.main()

