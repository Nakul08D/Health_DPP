"""
Unit tests for Sunfire field mapper.
"""
import pytest
from unittest.mock import Mock, patch, mock_open
from pathlib import Path

from app.utils.sunfire_mapper import SunfireFieldMapper


class TestSunfireFieldMapper:
    """Test cases for SunfireFieldMapper class."""
    
    @pytest.fixture
    def mock_config_data(self):
        """Mock configuration data."""
        return {
            "layout_name": "Sunfire Provider Layout",
            "standard_fields": [
                {
                    "field_name": "NPI",
                    "source_field": "npi",
                    "required": "R",
                    "max_length": 10,
                    "transformation": "numeric_value",
                    "default_value": ""
                },
                {
                    "field_name": "Provider_Name",
                    "source_field": "provider_name",
                    "required": "R",
                    "max_length": 100,
                    "transformation": "string_value",
                    "default_value": ""
                },
                {
                    "field_name": "Accepting_New_Patients",
                    "source_field": "accepting_new_patients",
                    "required": "O",
                    "max_length": 1,
                    "transformation": "boolean_yn",
                    "default_value": "N",
                    "valid_values": ["Y", "N"]
                },
                {
                    "field_name": "Zip_Code",
                    "source_field": "zip_code",
                    "required": "R",
                    "max_length": 5,
                    "transformation": "zip_code_5",
                    "default_value": ""
                }
            ],
            "notes": {
                "delimiter": "|"
            }
        }
    
    @pytest.fixture
    def mapper_with_mock_config(self, mock_config_data):
        """Create mapper with mocked configuration."""
        with patch.object(SunfireFieldMapper, '_load_field_definitions', return_value=mock_config_data):
            return SunfireFieldMapper('provider')
    
    def test_init_provider_layout(self, mock_config_data):
        """Test initialization with provider layout."""
        with patch.object(SunfireFieldMapper, '_load_field_definitions', return_value=mock_config_data):
            mapper = SunfireFieldMapper('provider')
            
            assert mapper.layout_type == 'provider'
            assert mapper.delimiter == '|'
            assert len(mapper.field_definitions['standard_fields']) == 4
    
    def test_init_invalid_layout_type(self):
        """Test initialization with invalid layout type."""
        with pytest.raises(ValueError, match="Invalid layout type"):
            SunfireFieldMapper('invalid_type')
    
    def test_string_value_transformation(self, mapper_with_mock_config):
        """Test string value transformation."""
        mapper = mapper_with_mock_config
        
        # Normal string
        assert mapper._string_value("Test Value", 20) == "Test Value"
        
        # None value
        assert mapper._string_value(None, 20) == ""
        
        # Empty string
        assert mapper._string_value("  ", 20) == ""
        
        # Truncation
        assert mapper._string_value("This is a very long string", 10) == "This is a "
        
        # Strip whitespace
        assert mapper._string_value("  Test  ", 20) == "Test"
    
    def test_zip_code_5_transformation(self, mapper_with_mock_config):
        """Test zip code transformation."""
        mapper = mapper_with_mock_config
        
        # Full zip code
        assert mapper._zip_code_5("39201-1234") == "39201"
        
        # 5 digit zip
        assert mapper._zip_code_5("39201") == "39201"
        
        # With spaces
        assert mapper._zip_code_5("392 01") == "39201"
        
        # Partial zip
        assert mapper._zip_code_5("392") == "392"
        
        # None value
        assert mapper._zip_code_5(None) == ""
        
        # Empty string
        assert mapper._zip_code_5("") == ""
    
    def test_boolean_yn_transformation(self, mapper_with_mock_config):
        """Test boolean Y/N transformation."""
        mapper = mapper_with_mock_config
        
        # True values
        assert mapper._boolean_yn(True) == "Y"
        assert mapper._boolean_yn("true") == "Y"
        assert mapper._boolean_yn("TRUE") == "Y"
        assert mapper._boolean_yn("Yes") == "Y"
        assert mapper._boolean_yn("Y") == "Y"
        assert mapper._boolean_yn("1") == "Y"
        assert mapper._boolean_yn("T") == "Y"
        
        # False values
        assert mapper._boolean_yn(False) == "N"
        assert mapper._boolean_yn("false") == "N"
        assert mapper._boolean_yn("FALSE") == "N"
        assert mapper._boolean_yn("No") == "N"
        assert mapper._boolean_yn("N") == "N"
        assert mapper._boolean_yn("0") == "N"
        assert mapper._boolean_yn("F") == "N"
        
        # None and empty
        assert mapper._boolean_yn(None) == "N"
        assert mapper._boolean_yn("") == "N"
        
        # Unknown values default to N
        assert mapper._boolean_yn("maybe") == "N"
    
    def test_numeric_value_transformation(self, mapper_with_mock_config):
        """Test numeric value transformation."""
        mapper = mapper_with_mock_config
        
        # Pure numbers
        assert mapper._numeric_value("1234567890", 10) == "1234567890"
        
        # With non-numeric characters
        assert mapper._numeric_value("123-456-7890", 10) == "1234567890"
        
        # Truncation
        assert mapper._numeric_value("12345678901234", 10) == "1234567890"
        
        # None value
        assert mapper._numeric_value(None, 10) == ""
        
        # Empty string
        assert mapper._numeric_value("", 10) == ""
        
        # No numbers
        assert mapper._numeric_value("abc", 10) == ""
    
    def test_map_record_to_file(self, mapper_with_mock_config):
        """Test mapping record to file format."""
        mapper = mapper_with_mock_config
        
        record_data = {
            'npi': '1234567890',
            'provider_name': 'Dr. John Smith',
            'accepting_new_patients': True,
            'zip_code': '39201-1234'
        }
        
        field_values = mapper.map_record_to_file(record_data)
        
        assert len(field_values) == 4
        assert field_values[0] == '1234567890'  # NPI
        assert field_values[1] == 'Dr. John Smith'  # Provider Name
        assert field_values[2] == 'Y'  # Accepting New Patients
        assert field_values[3] == '39201'  # Zip Code
    
    def test_map_record_with_missing_fields(self, mapper_with_mock_config):
        """Test mapping record with missing fields."""
        mapper = mapper_with_mock_config
        
        record_data = {
            'npi': '1234567890'
            # Missing other fields
        }
        
        field_values = mapper.map_record_to_file(record_data)
        
        assert len(field_values) == 4
        assert field_values[0] == '1234567890'  # NPI
        assert field_values[1] == ''  # Provider Name (default)
        assert field_values[2] == 'N'  # Accepting New Patients (default)
        assert field_values[3] == ''  # Zip Code (default)
    
    def test_map_record_with_defaults(self, mapper_with_mock_config):
        """Test mapping record using default values."""
        mapper = mapper_with_mock_config
        
        record_data = {}
        
        field_values = mapper.map_record_to_file(record_data)
        
        assert len(field_values) == 4
        assert field_values[2] == 'N'  # Accepting New Patients uses default 'N'
    
    def test_create_record_line(self, mapper_with_mock_config):
        """Test creating pipe-delimited record line."""
        mapper = mapper_with_mock_config
        
        field_values = ['1234567890', 'Dr. John Smith', 'Y', '39201']
        
        record_line = mapper.create_record_line(field_values)
        
        assert record_line == '1234567890|Dr. John Smith|Y|39201'
    
    def test_create_header_line(self, mapper_with_mock_config):
        """Test creating header line."""
        mapper = mapper_with_mock_config
        
        header_line = mapper.create_header_line()
        
        assert header_line == 'NPI|Provider_Name|Accepting_New_Patients|Zip_Code'
    
    def test_validate_mapped_record_success(self, mapper_with_mock_config):
        """Test validation of valid mapped record."""
        mapper = mapper_with_mock_config
        
        field_values = ['1234567890', 'Dr. John Smith', 'Y', '39201']
        
        errors = mapper.validate_mapped_record(field_values)
        
        assert len(errors) == 0
    
    def test_validate_mapped_record_missing_required(self, mapper_with_mock_config):
        """Test validation with missing required field."""
        mapper = mapper_with_mock_config
        
        field_values = ['', 'Dr. John Smith', 'Y', '39201']  # Missing NPI
        
        errors = mapper.validate_mapped_record(field_values)
        
        assert len(errors) > 0
        assert any('Required field' in error and 'NPI' in error for error in errors)
    
    def test_validate_mapped_record_exceeds_max_length(self, mapper_with_mock_config):
        """Test validation with field exceeding max length."""
        mapper = mapper_with_mock_config
        
        field_values = ['12345678901234', 'Dr. John Smith', 'Y', '39201']  # NPI too long
        
        errors = mapper.validate_mapped_record(field_values)
        
        assert len(errors) > 0
        assert any('exceeds max length' in error for error in errors)
    
    def test_validate_mapped_record_invalid_value(self, mapper_with_mock_config):
        """Test validation with invalid value."""
        mapper = mapper_with_mock_config
        
        field_values = ['1234567890', 'Dr. John Smith', 'MAYBE', '39201']  # Invalid boolean
        
        errors = mapper.validate_mapped_record(field_values)
        
        assert len(errors) > 0
        assert any('invalid value' in error.lower() for error in errors)
    
    def test_validate_mapped_record_missing_fields(self, mapper_with_mock_config):
        """Test validation with missing fields."""
        mapper = mapper_with_mock_config
        
        field_values = ['1234567890', 'Dr. John Smith']  # Missing last 2 fields
        
        errors = mapper.validate_mapped_record(field_values)
        
        assert len(errors) > 0
        assert any('Missing field' in error for error in errors)
    
    def test_apply_transformation_unknown_type(self, mapper_with_mock_config):
        """Test applying unknown transformation type."""
        mapper = mapper_with_mock_config
        
        result = mapper._apply_transformation("test", "unknown_transform", "test_field", 10)
        
        # Should fall back to string_value
        assert result == "test"
    
    def test_apply_transformation_with_exception(self, mapper_with_mock_config):
        """Test transformation with exception handling."""
        mapper = mapper_with_mock_config
        
        # Create a scenario that might cause an exception
        result = mapper._apply_transformation(None, "string_value", "test_field", 10)
        
        assert result == ""
    
    def test_get_source_value_with_source_field(self, mapper_with_mock_config):
        """Test getting source value with source field."""
        mapper = mapper_with_mock_config
        
        field_def = {
            'source_field': 'npi',
            'default_value': 'default'
        }
        record_data = {'npi': '1234567890'}
        
        value = mapper._get_source_value(field_def, record_data)
        
        assert value == '1234567890'
    
    def test_get_source_value_with_default(self, mapper_with_mock_config):
        """Test getting source value using default."""
        mapper = mapper_with_mock_config
        
        field_def = {
            'source_field': 'missing_field',
            'default_value': 'default_value'
        }
        record_data = {'npi': '1234567890'}
        
        value = mapper._get_source_value(field_def, record_data)
        
        assert value == 'default_value'
    
    def test_get_source_value_no_source_field(self, mapper_with_mock_config):
        """Test getting source value with no source field."""
        mapper = mapper_with_mock_config
        
        field_def = {
            'default_value': 'static_value'
        }
        record_data = {'npi': '1234567890'}
        
        value = mapper._get_source_value(field_def, record_data)
        
        assert value == 'static_value'
    
    def test_load_field_definitions_file_not_found(self):
        """Test loading field definitions with missing file."""
        # Patch the open function to raise FileNotFoundError
        with patch('builtins.open', side_effect=FileNotFoundError("Config file not found")):
            with pytest.raises(FileNotFoundError):
                SunfireFieldMapper('provider')
    
    def test_map_record_to_file_with_error(self, mapper_with_mock_config):
        """Test mapping record with error in transformation."""
        mapper = mapper_with_mock_config
        
        # Mock transformation to raise error
        with patch.object(mapper, '_apply_transformation', side_effect=Exception("Transform error")):
            record_data = {'npi': '1234567890'}
            
            field_values = mapper.map_record_to_file(record_data)
            
            # Should have empty strings for failed transformations
            assert all(val == '' for val in field_values)
