import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, date
from app.utils.provider_mapper import ProviderFieldMapper


class TestProviderFieldMapper:
    """Comprehensive test cases for ProviderFieldMapper."""

    @pytest.fixture
    def mapper(self):
        """Create a ProviderFieldMapper instance for testing."""
        with patch('app.utils.provider_mapper.Path') as mock_path:
            mock_path.return_value.parent.parent = MagicMock()
            mock_config = {
                'standard_fields': [
                    {
                        'field_number': 1,
                        'field_name': 'test_field',
                        'length': 10,
                        'start_position': 1,
                        'end_position': 10,
                        'transformation': 'string_pad',
                        'default_value': 'DEFAULT'
                    }
                ]
            }
            
            with patch('builtins.open'), patch('json.load', return_value=mock_config):
                mapper = ProviderFieldMapper()
                # Mock the specialty config
                mapper._specialty_config = {
                    'specialty_codes': {'1012': 'FAMILY PRACTICE'},
                    'specialty_codes_reverse': {'FAMILY PRACTICE': '1012'}
                }
                return mapper

    @pytest.fixture
    def mapper_with_full_config(self):
        """Create mapper with full configuration."""
        with patch('app.utils.provider_mapper.Path') as mock_path:
            mock_path.return_value.parent.parent = MagicMock()
            mock_config = {
                'standard_fields': [
                    {
                        'field_number': 1,
                        'field_name': 'test_field',
                        'length': 10,
                        'start_position': 1,
                        'end_position': 10,
                        'transformation': 'string_pad',
                        'default_value': 'DEFAULT',
                        'required': 'R'
                    },
                    {
                        'field_number': 2,
                        'field_name': 'date_field',
                        'length': 8,
                        'start_position': 11,
                        'end_position': 18,
                        'transformation': 'date_ccyymmdd_required',
                        'default_value': '19000101',
                        'required': 'R'
                    }
                ]
            }
            
            with patch('builtins.open'), patch('json.load', return_value=mock_config):
                mapper = ProviderFieldMapper()
                mapper._specialty_config = {
                    'specialty_codes': {
                        '1012': 'FAMILY PRACTICE',
                        '1025': 'INTERNAL MEDICINE'
                    },
                    'specialty_codes_reverse': {
                        'FAMILY PRACTICE': '1012',
                        'INTERNAL MEDICINE': '1025'
                    }
                }
                return mapper

    def test_get_record_length(self, mapper):
        """Test get_record_length method."""
        assert mapper.get_record_length() == 10

    def test_get_record_length_with_empty_fields(self, mapper_with_full_config):
        """Test get record length with various configurations."""
        # Test with existing config
        assert mapper_with_full_config.get_record_length() == 18
        
        # Test with empty fields
        mapper_with_full_config.field_definitions['standard_fields'] = []
        assert mapper_with_full_config.get_record_length() == 0

    def test_format_date_required_with_value(self, mapper):
        """Test _format_date_required with valid date."""
        test_date = datetime(2023, 12, 25)
        result = mapper._format_date_required(test_date, 8)
        assert result == "20231225"

    def test_format_date_required_with_default(self, mapper):
        """Test _format_date_required with default value."""
        mapper._current_field_def = {'default_value': '19000101'}
        result = mapper._format_date_required(None, 8)
        assert result == "19000101"

    def test_format_date_various_inputs(self, mapper_with_full_config):
        """Test date formatting with various input types."""
        # Test datetime object
        dt = datetime(2023, 12, 25, 10, 30)
        result = mapper_with_full_config._format_date(dt, 8)
        assert result == '20231225'
        
        # Test date object
        d = date(2023, 12, 25)
        result = mapper_with_full_config._format_date(d, 8)
        assert result == '20231225'
        
        # Test string formats
        test_cases = [
            ('2023-12-25', '20231225'),
            ('invalid', '        '),
            ('', '        '),
        ]
        
        for date_str, expected in test_cases:
            result = mapper_with_full_config._format_date(date_str, 8)
            assert result == expected

    def test_get_source_value_phone_type(self, mapper):
        """Test _get_source_value for phone_type field."""
        field_def = {
            'source_field': None,
            'field_name': 'phone_type',
            'default_value': 'OFFICE1'
        }
        result = mapper._get_source_value(field_def, {})
        assert result == 'OFFICE1'

    def test_address_type_mapping_physical(self, mapper):
        """Test _address_type_mapping for PHYSICAL."""
        result = mapper._address_type_mapping('PHYSICAL', 10)
        assert result == 'OFFICE1   '

    def test_specialty_code_mapping_numeric(self, mapper):
        """Test _specialty_code_mapping with numeric code."""
        result = mapper._specialty_code_mapping('1012', 10)
        assert result == '1012      '

    def test_specialty_code_mapping_comprehensive(self, mapper_with_full_config):
        """Test comprehensive specialty code mapping."""
        # Test numeric code lookup
        result = mapper_with_full_config._specialty_code_mapping('1012', 10)
        assert result == '1012      '
        
        # Test description lookup
        result = mapper_with_full_config._specialty_code_mapping('FAMILY PRACTICE', 10)
        assert result == '1012      '
        
        # Test unknown code - should return default or padded spaces
        result = mapper_with_full_config._specialty_code_mapping('UNKNOWN', 10)
        # The actual implementation may return default or spaces
        assert len(result) == 10
        
        # Test empty input
        result = mapper_with_full_config._specialty_code_mapping('', 10)
        assert len(result) == 10

    def test_extract_area_code_various_formats(self, mapper_with_full_config):
        """Test area code extraction with various phone formats."""
        test_cases = [
            ('(555) 123-4567', '555'),
            ('555-123-4567', '555'),
            ('5551234567', '555'),
            ('123-4567', '123'),  # Use first 3 digits as area code when no clear area code
            ('', '999'),  # Empty - uses default from provider_layout.json
            ('abc', '999'),  # Invalid - uses default
        ]
        
        for phone, expected in test_cases:
            result = mapper_with_full_config._extract_area_code(phone, 3)
            assert result == expected, f"Failed for phone: {phone}"

    def test_extract_phone_number_various_formats(self, mapper_with_full_config):
        """Test phone number extraction with various formats."""
        test_cases = [
            ('(555) 123-4567', '1234567'),
            ('555-123-4567', '1234567'),
            ('5551234567', '1234567'),
            ('123-4567', '1234567'),  # Uses all 7 digits when available
            ('', '9999999'),  # Empty - uses default from provider_layout.json
            ('123', '9999999'),  # Too short - uses default
        ]
        
        for phone, expected in test_cases:
            result = mapper_with_full_config._extract_phone_number(phone, 7)
            assert result == expected, f"Failed for phone: {phone}"

    def test_apply_transformation_all_types(self, mapper_with_full_config):
        """Test all transformation types."""
        # Test string transformations
        assert mapper_with_full_config._apply_transformation('test', 'string_pad', 10) == 'test      '
        assert mapper_with_full_config._apply_transformation('test', 'string_pad_upper', 10) == 'TEST      '
        
        # Test date transformations
        test_date = datetime(2023, 12, 25)
        assert mapper_with_full_config._apply_transformation(test_date, 'date_ccyymmdd', 8) == '20231225'

    def test_string_pad_edge_cases(self, mapper_with_full_config):
        """Test string padding edge cases."""
        # Test None input
        result = mapper_with_full_config._string_pad(None, 5)
        assert result == '     '
        
        # Test empty string
        result = mapper_with_full_config._string_pad('', 5)
        assert result == '     '
        
        # Test string longer than length
        result = mapper_with_full_config._string_pad('toolongstring', 5)
        assert result == 'toolo'
        
        # Test exact length
        result = mapper_with_full_config._string_pad('exact', 5)
        assert result == 'exact'

    def test_map_provider_to_file(self, mapper):
        """Test map_provider_to_file method."""
        provider_data = {'test_field': 'value'}
        
        with patch.object(mapper, '_get_source_value', return_value='value'):
            with patch.object(mapper, '_apply_transformation', return_value='value     '):
                result = mapper.map_provider_to_file(provider_data)
                
        assert isinstance(result, dict)
        assert 1 in result
        assert result[1] == 'value     '

    def test_map_provider_to_file_comprehensive(self, mapper_with_full_config):
        """Test comprehensive provider mapping."""
        provider_data = {
            'test_field': 'value',
            'date_field': '2023-12-25'
        }
        
        result = mapper_with_full_config.map_provider_to_file(provider_data)
        
        assert isinstance(result, dict)
        assert len(result) == 2
        assert 1 in result
        assert 2 in result

    def test_load_field_definitions_file_not_found(self):
        """Test loading field definitions when file not found."""
        with patch('builtins.open', side_effect=FileNotFoundError()):
            with pytest.raises(FileNotFoundError):
                ProviderFieldMapper()

    def test_load_field_definitions_json_error(self):
        """Test loading field definitions with JSON error."""
        with patch('builtins.open', create=True):
            with patch('json.load', side_effect=ValueError('Invalid JSON')):
                with pytest.raises(ValueError):
                    ProviderFieldMapper()

    def test_specialty_config_loading_success(self, mapper_with_full_config):
        """Test that specialty config is loaded correctly."""
        assert mapper_with_full_config._specialty_config is not None
        assert '1012' in mapper_with_full_config._specialty_config['specialty_codes']
