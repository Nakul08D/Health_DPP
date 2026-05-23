"""
Comprehensive test suite for SpecialtyFieldMapper class.
"""

import pytest
import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch, mock_open

from app.utils.specialty_mapper import SpecialtyFieldMapper


@pytest.fixture
def sample_config():
    """Sample specialty field configuration for testing."""
    return {
        "standard_fields": [
            {
                "field_number": 1,
                "field_name": "provider_specialty_code",
                "field_format": "TEXT",
                "length": 10,
                "start_position": 1,
                "end_position": 10,
                "required": "R",
                "source_field": "specialty_code",
                "default_value": None,
                "transformation": "string_pad_upper"
            },
            {
                "field_number": 2,
                "field_name": "specialty_code_description",
                "field_format": "TEXT",
                "length": 120,
                "start_position": 11,
                "end_position": 130,
                "required": "R",
                "source_field": "specialty_code_description",
                "default_value": None,
                "transformation": "specialty_description_mapping"
            },
            {
                "field_number": 3,
                "field_name": "raps_indicator",
                "field_format": "TEXT",
                "length": 1,
                "start_position": 131,
                "end_position": 131,
                "required": "R",
                "source_field": "specialty_code",
                "default_value": "N",
                "transformation": "raps_indicator_mapping"
            }
        ],
        "specialty_codes": {
            "1012": "FAMILY PRACTICE",
            "1013": "INTERNAL MEDICINE",
            "1025": "CARDIOLOGY",
            "NP11": "NURSE PRACTITIONER"
        },
        "raps_indicator": {
            "1012": "N",
            "1013": "N",
            "1025": "N",
            "NP11": "Y",
            "NPMN": "Y"
        }
    }


@pytest.fixture
def temp_config_file(sample_config):
    """Create temporary config file for testing."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(sample_config, f)
        temp_path = f.name
    
    yield temp_path
    
    # Cleanup
    Path(temp_path).unlink(missing_ok=True)


@pytest.fixture
def mapper(temp_config_file):
    """Create SpecialtyFieldMapper instance with test config."""
    return SpecialtyFieldMapper(config_path=temp_config_file)


class TestSpecialtyFieldMapperInitialization:
    """Test SpecialtyFieldMapper initialization and configuration loading."""
    
    def test_init_with_custom_config(self, temp_config_file):
        """Test initialization with custom config path."""
        mapper = SpecialtyFieldMapper(config_path=temp_config_file)
        assert mapper.config_path == Path(temp_config_file)
        assert mapper.field_definitions is not None
        assert 'standard_fields' in mapper.field_definitions
    
    def test_init_with_default_config(self):
        """Test initialization with default config path."""
        with patch('pathlib.Path.open', mock_open(read_data=json.dumps({
            "standard_fields": [],
            "specialty_codes": {},
            "raps_indicator": {}
        }))):
            mapper = SpecialtyFieldMapper()
            assert mapper.field_definitions is not None
    
    def test_load_field_definitions_success(self, temp_config_file, sample_config):
        """Test successful loading of field definitions."""
        mapper = SpecialtyFieldMapper(config_path=temp_config_file)
        assert len(mapper.field_definitions['standard_fields']) == 3
        assert mapper.field_definitions['specialty_codes'] == sample_config['specialty_codes']
    
    def test_load_field_definitions_file_not_found(self):
        """Test error handling when config file not found."""
        with pytest.raises(FileNotFoundError):
            SpecialtyFieldMapper(config_path='/nonexistent/path/config.json')
    
    def test_load_field_definitions_invalid_json(self):
        """Test error handling for invalid JSON."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write("invalid json content")
            temp_path = f.name
        
        try:
            with pytest.raises(json.JSONDecodeError):
                SpecialtyFieldMapper(config_path=temp_path)
        finally:
            Path(temp_path).unlink(missing_ok=True)


class TestStringPadTransformation:
    """Test string padding transformation method."""
    
    def test_string_pad_normal_value(self, mapper):
        """Test padding a normal string value."""
        result = mapper._string_pad("TEST", 10)
        assert result == "TEST      "
        assert len(result) == 10
    
    def test_string_pad_empty_string(self, mapper):
        """Test padding an empty string."""
        result = mapper._string_pad("", 10)
        assert result == "          "
        assert len(result) == 10
    
    def test_string_pad_none_value(self, mapper):
        """Test padding None value."""
        result = mapper._string_pad(None, 10)
        assert result == "          "
        assert len(result) == 10
    
    def test_string_pad_exact_length(self, mapper):
        """Test value that is exact length."""
        result = mapper._string_pad("1234567890", 10)
        assert result == "1234567890"
        assert len(result) == 10
    
    def test_string_pad_truncate_long_value(self, mapper):
        """Test truncating value that exceeds length."""
        result = mapper._string_pad("12345678901234", 10)
        assert result == "1234567890"
        assert len(result) == 10
    
    def test_string_pad_whitespace_only(self, mapper):
        """Test padding whitespace-only string."""
        result = mapper._string_pad("   ", 10)
        assert result == "          "
        assert len(result) == 10
    
    def test_string_pad_with_leading_trailing_spaces(self, mapper):
        """Test padding value with leading/trailing spaces."""
        result = mapper._string_pad("  TEST  ", 10)
        assert result == "TEST      "
        assert len(result) == 10


class TestSpecialtyDescriptionMapping:
    """Test specialty description mapping transformation."""
    
    def test_description_with_provided_description(self, mapper):
        """Test using provided description."""
        specialty_data = {
            'specialty_code': '1012',
            'specialty_code_description': 'Custom Family Practice'
        }
        result = mapper._specialty_description_mapping(specialty_data, 120)
        assert result.startswith('CUSTOM FAMILY PRACTICE')
        assert len(result) == 120
    
    def test_description_with_code_mapping(self, mapper):
        """Test mapping from specialty code when no description provided."""
        specialty_data = {
            'specialty_code': '1012',
            'specialty_code_description': ''
        }
        result = mapper._specialty_description_mapping(specialty_data, 120)
        assert result.startswith('FAMILY PRACTICE')
        assert len(result) == 120
    
    def test_description_unmapped_code(self, mapper):
        """Test handling of unmapped specialty code."""
        specialty_data = {
            'specialty_code': 'XXXX',
            'specialty_code_description': ''
        }
        result = mapper._specialty_description_mapping(specialty_data, 120)
        assert result.startswith('SPECIALTY CODE XXXX')
        assert len(result) == 120
    
    def test_description_no_code_or_description(self, mapper):
        """Test default description when no code or description."""
        specialty_data = {
            'specialty_code': '',
            'specialty_code_description': ''
        }
        result = mapper._specialty_description_mapping(specialty_data, 120)
        assert result.startswith('UNKNOWN SPECIALTY')
        assert len(result) == 120
    
    def test_description_non_dict_input(self, mapper):
        """Test handling non-dict input."""
        result = mapper._specialty_description_mapping('1012', 120)
        assert result.startswith('FAMILY PRACTICE')
        assert len(result) == 120
    
    def test_description_long_description_truncation(self, mapper):
        """Test truncation of long description."""
        long_desc = "A" * 150
        specialty_data = {
            'specialty_code': '1012',
            'specialty_code_description': long_desc
        }
        result = mapper._specialty_description_mapping(specialty_data, 120)
        assert len(result) == 120
        assert result == "A" * 120
    
    def test_description_case_conversion(self, mapper):
        """Test uppercase conversion of description."""
        specialty_data = {
            'specialty_code': '1012',
            'specialty_code_description': 'family practice lowercase'
        }
        result = mapper._specialty_description_mapping(specialty_data, 120)
        assert result.startswith('FAMILY PRACTICE LOWERCASE')


class TestRapsIndicatorMapping:
    """Test RAPS indicator mapping transformation."""
    
    def test_raps_indicator_with_y_value(self, mapper):
        """Test RAPS indicator mapping for Y value."""
        result = mapper._raps_indicator_mapping('NP11', 1)
        assert result == 'Y'
        assert len(result) == 1
    
    def test_raps_indicator_with_n_value(self, mapper):
        """Test RAPS indicator mapping for N value."""
        result = mapper._raps_indicator_mapping('1012', 1)
        assert result == 'N'
        assert len(result) == 1
    
    def test_raps_indicator_unmapped_code(self, mapper):
        """Test default N for unmapped code."""
        result = mapper._raps_indicator_mapping('XXXX', 1)
        assert result == 'N'
        assert len(result) == 1
    
    def test_raps_indicator_empty_code(self, mapper):
        """Test handling empty specialty code."""
        result = mapper._raps_indicator_mapping('', 1)
        assert result == 'N'
        assert len(result) == 1
    
    def test_raps_indicator_none_code(self, mapper):
        """Test handling None specialty code."""
        result = mapper._raps_indicator_mapping(None, 1)
        assert result == 'N'
        assert len(result) == 1
    
    def test_raps_indicator_dict_input(self, mapper):
        """Test handling dict input with specialty_code."""
        specialty_data = {'specialty_code': 'NP11'}
        result = mapper._raps_indicator_mapping(specialty_data, 1)
        assert result == 'Y'
    
    def test_raps_indicator_dict_input_empty_code(self, mapper):
        """Test handling dict input with empty code."""
        specialty_data = {'specialty_code': ''}
        result = mapper._raps_indicator_mapping(specialty_data, 1)
        assert result == 'N'


class TestApplyTransformation:
    """Test the main transformation application method."""
    
    def test_apply_string_pad_transformation(self, mapper):
        """Test applying string_pad transformation."""
        result = mapper._apply_transformation("TEST", "string_pad", 10)
        assert result == "TEST      "
        assert len(result) == 10
    
    def test_apply_string_pad_upper_transformation(self, mapper):
        """Test applying string_pad_upper transformation."""
        result = mapper._apply_transformation("test", "string_pad_upper", 10)
        assert result == "TEST      "
        assert len(result) == 10
    
    def test_apply_specialty_description_mapping(self, mapper):
        """Test applying specialty_description_mapping."""
        specialty_data = {
            'specialty_code': '1012',
            'specialty_code_description': 'Test Description'
        }
        result = mapper._apply_transformation(specialty_data, "specialty_description_mapping", 120)
        assert len(result) == 120
        assert result.startswith('TEST DESCRIPTION')
    
    def test_apply_raps_indicator_mapping(self, mapper):
        """Test applying raps_indicator_mapping."""
        result = mapper._apply_transformation('NP11', "raps_indicator_mapping", 1)
        assert result == 'Y'
    
    def test_apply_unknown_transformation(self, mapper):
        """Test handling unknown transformation type."""
        result = mapper._apply_transformation("TEST", "unknown_transform", 10)
        assert len(result) == 10
        assert result == "TEST      "
    
    def test_apply_transformation_with_error(self, mapper):
        """Test error handling in transformation."""
        with patch.object(mapper, '_string_pad', side_effect=Exception("Transform error")):
            result = mapper._apply_transformation("TEST", "string_pad", 10)
            assert result == "          "  # Returns spaces on error
            assert len(result) == 10
    
    def test_apply_transformation_none_value(self, mapper):
        """Test transformation with None value."""
        result = mapper._apply_transformation(None, "string_pad", 10)
        assert result == "          "
        assert len(result) == 10


class TestGetSourceValue:
    """Test source value extraction from specialty data."""
    
    def test_get_source_value_with_source_field(self, mapper):
        """Test getting value from source field."""
        field_def = {
            'field_name': 'provider_specialty_code',
            'source_field': 'specialty_code',
            'default_value': None
        }
        specialty_data = {'specialty_code': '1012'}
        result = mapper._get_source_value(field_def, specialty_data)
        assert result == '1012'
    
    def test_get_source_value_missing_field(self, mapper):
        """Test getting value when field is missing."""
        field_def = {
            'field_name': 'provider_specialty_code',
            'source_field': 'specialty_code',
            'default_value': 'DEFAULT'
        }
        specialty_data = {}
        result = mapper._get_source_value(field_def, specialty_data)
        assert result == 'DEFAULT'
    
    def test_get_source_value_no_source_field(self, mapper):
        """Test getting default value when no source field."""
        field_def = {
            'field_name': 'some_field',
            'source_field': None,
            'default_value': 'DEFAULT_VALUE'
        }
        specialty_data = {}
        result = mapper._get_source_value(field_def, specialty_data)
        assert result == 'DEFAULT_VALUE'
    
    def test_get_source_value_specialty_description_field(self, mapper):
        """Test special handling for specialty_code_description."""
        field_def = {
            'field_name': 'specialty_code_description',
            'source_field': 'specialty_code_description',
            'default_value': None
        }
        specialty_data = {
            'specialty_code': '1012',
            'specialty_code_description': 'Test'
        }
        result = mapper._get_source_value(field_def, specialty_data)
        assert result == specialty_data  # Returns full data dict
    
    def test_get_source_value_raps_indicator_field(self, mapper):
        """Test special handling for raps_indicator."""
        field_def = {
            'field_name': 'raps_indicator',
            'source_field': 'specialty_code',
            'default_value': 'N'
        }
        specialty_data = {'specialty_code': 'NP11'}
        result = mapper._get_source_value(field_def, specialty_data)
        assert result == specialty_data  # Returns full data dict
    
    def test_get_source_value_none_value(self, mapper):
        """Test handling None value in source data."""
        field_def = {
            'field_name': 'provider_specialty_code',
            'source_field': 'specialty_code',
            'default_value': 'DEFAULT'
        }
        specialty_data = {'specialty_code': None}
        result = mapper._get_source_value(field_def, specialty_data)
        assert result == 'DEFAULT'


class TestMapSpecialtyToFile:
    """Test the main mapping method that creates complete records."""
    
    def test_map_specialty_complete_record(self, mapper):
        """Test mapping complete specialty record."""
        specialty_data = {
            'specialty_code': '1012',
            'specialty_code_description': 'FAMILY PRACTICE'
        }
        result = mapper.map_specialty_to_file(specialty_data)
        
        assert 1 in result  # Field 1: specialty code
        assert 2 in result  # Field 2: description
        assert 3 in result  # Field 3: RAPS indicator
        assert len(result[1]) == 10
        assert len(result[2]) == 120
        assert len(result[3]) == 1
    
    def test_map_specialty_with_all_fields(self, mapper):
        """Test mapping with all fields populated."""
        specialty_data = {
            'specialty_code': 'NP11',
            'specialty_code_description': 'NURSE PRACTITIONER'
        }
        result = mapper.map_specialty_to_file(specialty_data)
        
        assert result[1].startswith('NP11')
        assert result[2].startswith('NURSE PRACTITIONER')
        assert result[3] == 'Y'  # NP11 has RAPS = Y
    
    def test_map_specialty_minimal_data(self, mapper):
        """Test mapping with minimal data."""
        specialty_data = {
            'specialty_code': '1012'
        }
        result = mapper.map_specialty_to_file(specialty_data)
        
        assert len(result) == 3
        assert all(isinstance(v, str) for v in result.values())
    
    def test_map_specialty_empty_data(self, mapper):
        """Test mapping with empty specialty data."""
        specialty_data = {}
        result = mapper.map_specialty_to_file(specialty_data)
        
        assert len(result) == 3
        # Should use default values and padding
        assert len(result[1]) == 10
        assert len(result[2]) == 120
        assert len(result[3]) == 1
    
    def test_map_specialty_with_error_handling(self, mapper):
        """Test error handling during mapping."""
        specialty_data = {'specialty_code': '1012'}
        
        # Mock an error in transformation
        with patch.object(mapper, '_apply_transformation', side_effect=Exception("Mapping error")):
            result = mapper.map_specialty_to_file(specialty_data)
            
            # Should return padded spaces for failed fields
            assert len(result) == 3
            assert all(len(v) > 0 for v in result.values())
    
    def test_map_specialty_field_lengths(self, mapper):
        """Test that all mapped fields have correct lengths."""
        specialty_data = {
            'specialty_code': '1012',
            'specialty_code_description': 'FAMILY PRACTICE'
        }
        result = mapper.map_specialty_to_file(specialty_data)
        
        # Verify each field has exact specified length
        for field_def in mapper.field_definitions['standard_fields']:
            field_num = field_def['field_number']
            expected_length = field_def['length']
            actual_length = len(result[field_num])
            assert actual_length == expected_length, \
                f"Field {field_num} has length {actual_length}, expected {expected_length}"


class TestGetRecordLength:
    """Test record length calculation."""
    
    def test_get_record_length(self, mapper):
        """Test getting total record length."""
        length = mapper.get_record_length()
        assert length == 131  # Sum of all field lengths
    
    def test_get_record_length_empty_fields(self):
        """Test record length with no fields."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({'standard_fields': []}, f)
            temp_path = f.name
        
        try:
            mapper = SpecialtyFieldMapper(config_path=temp_path)
            length = mapper.get_record_length()
            assert length == 0
        finally:
            Path(temp_path).unlink(missing_ok=True)


class TestEdgeCasesAndIntegration:
    """Test edge cases and integration scenarios."""
    
    def test_unicode_characters_in_description(self, mapper):
        """Test handling unicode characters."""
        specialty_data = {
            'specialty_code': '1012',
            'specialty_code_description': 'MÉDICO FAMÍLIA'
        }
        result = mapper.map_specialty_to_file(specialty_data)
        assert len(result[2]) == 120
    
    def test_special_characters_in_code(self, mapper):
        """Test handling special characters in code."""
        specialty_data = {
            'specialty_code': 'NP-11',
            'specialty_code_description': 'TEST'
        }
        result = mapper.map_specialty_to_file(specialty_data)
        assert len(result[1]) == 10
    
    def test_very_long_specialty_code(self, mapper):
        """Test truncation of very long specialty code."""
        specialty_data = {
            'specialty_code': '1234567890ABCDEF',
            'specialty_code_description': 'TEST'
        }
        result = mapper.map_specialty_to_file(specialty_data)
        assert len(result[1]) == 10  # Truncated to 10 chars
    
    def test_numeric_specialty_code(self, mapper):
        """Test numeric specialty code."""
        specialty_data = {
            'specialty_code': 1012,  # Numeric instead of string
            'specialty_code_description': 'TEST'
        }
        result = mapper.map_specialty_to_file(specialty_data)
        assert result[1].startswith('1012')
    
    def test_case_insensitive_code_mapping(self, mapper):
        """Test that code mapping is case-handled properly."""
        specialty_data = {
            'specialty_code': 'np11',  # lowercase
            'specialty_code_description': ''
        }
        result = mapper.map_specialty_to_file(specialty_data)
        assert result[1].startswith('NP11')  # Should be uppercase
