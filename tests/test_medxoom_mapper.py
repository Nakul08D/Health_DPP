"""
Unit tests for Medxoom field mapper.
"""
import pytest
from unittest.mock import patch, mock_open
from pathlib import Path
from datetime import datetime

from app.utils.medxoom_mapper import MedxoomFieldMapper


class TestMedxoomFieldMapper:
    """Test cases for MedxoomFieldMapper class."""
    
    @pytest.fixture
    def mock_header_config_data(self):
        """Mock header configuration data."""
        return {
            "layout_name": "Medxoom Claim Header Layout",
            "standard_fields": [
                {
                    "field_number": 1,
                    "field_name": "ClaimNumber",
                    "source_field": "claim_number",
                    "required": "R",
                    "max_length": 50,
                    "transformation": "string_value"
                },
                {
                    "field_number": 2,
                    "field_name": "ServiceFromDate",
                    "source_field": "service_from_date",
                    "required": "R",
                    "max_length": 10,
                    "transformation": "date_value"
                },
                {
                    "field_number": 3,
                    "field_name": "BilledAmount",
                    "source_field": "billed_amount",
                    "required": "O",
                    "max_length": 15,
                    "transformation": "decimal_value"
                },
                {
                    "field_number": 4,
                    "field_name": "BillingProviderNPI",
                    "source_field": "billing_provider_npi",
                    "required": "O",
                    "max_length": 10,
                    "transformation": "numeric_value"
                }
            ],
            "notes": {
                "delimiter": "|"
            }
        }
    
    @pytest.fixture
    def mock_detail_config_data(self):
        """Mock detail configuration data."""
        return {
            "layout_name": "Medxoom Claim Detail Layout",
            "standard_fields": [
                {
                    "field_number": 1,
                    "field_name": "ClaimNumber",
                    "source_field": "claim_number",
                    "required": "R",
                    "max_length": 50,
                    "transformation": "string_value"
                },
                {
                    "field_number": 2,
                    "field_name": "LineNumber",
                    "source_field": "line_number",
                    "required": "R",
                    "max_length": 10,
                    "transformation": "strip_leading_zeros"
                }
            ],
            "notes": {
                "delimiter": "|"
            }
        }
    
    @pytest.fixture
    def header_mapper_with_mock_config(self, mock_header_config_data):
        """Create header mapper with mocked configuration."""
        with patch.object(MedxoomFieldMapper, '_load_field_definitions', return_value=mock_header_config_data):
            return MedxoomFieldMapper('header')
    
    @pytest.fixture
    def detail_mapper_with_mock_config(self, mock_detail_config_data):
        """Create detail mapper with mocked configuration."""
        with patch.object(MedxoomFieldMapper, '_load_field_definitions', return_value=mock_detail_config_data):
            return MedxoomFieldMapper('detail')
    
    def test_init_header_layout(self, mock_header_config_data):
        """Test initialization with header layout."""
        with patch.object(MedxoomFieldMapper, '_load_field_definitions', return_value=mock_header_config_data):
            mapper = MedxoomFieldMapper('header')
            
            assert mapper.layout_type == 'header'
            assert mapper.delimiter == '|'
            assert len(mapper.field_definitions['standard_fields']) == 4
    
    def test_init_detail_layout(self, mock_detail_config_data):
        """Test initialization with detail layout."""
        with patch.object(MedxoomFieldMapper, '_load_field_definitions', return_value=mock_detail_config_data):
            mapper = MedxoomFieldMapper('detail')
            
            assert mapper.layout_type == 'detail'
            assert mapper.delimiter == '|'
            assert len(mapper.field_definitions['standard_fields']) == 2
    
    def test_init_invalid_layout_type(self):
        """Test initialization with invalid layout type."""
        with pytest.raises(ValueError, match="Unknown layout type"):
            MedxoomFieldMapper('invalid_type')
    
    def test_string_value_transformation(self, header_mapper_with_mock_config):
        """Test string value transformation."""
        mapper = header_mapper_with_mock_config
        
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
    
    def test_numeric_value_transformation(self, header_mapper_with_mock_config):
        """Test numeric value transformation."""
        mapper = header_mapper_with_mock_config
        
        # Normal numeric
        assert mapper._numeric_value("1234567890", 10) == "1234567890"
        
        # With dashes
        assert mapper._numeric_value("123-45-6789", 10) == "123456789"
        
        # With spaces
        assert mapper._numeric_value("123 456 7890", 12) == "1234567890"
        
        # None value
        assert mapper._numeric_value(None, 10) == ""
        
        # Truncation
        assert mapper._numeric_value("12345678901234567890", 10) == "1234567890"
    
    def test_date_value_transformation(self, header_mapper_with_mock_config):
        """Test date value transformation."""
        mapper = header_mapper_with_mock_config
        
        # ISO format
        assert mapper._date_value("2024-03-15") == "2024-03-15"
        
        # US format
        assert mapper._date_value("03/15/2024") == "2024-03-15"
        
        # YYYYMMDD format
        assert mapper._date_value("20240315") == "2024-03-15"
        
        # Datetime object
        date_obj = datetime(2024, 3, 15)
        assert mapper._date_value(date_obj) == "2024-03-15"
        
        # None value
        assert mapper._date_value(None) == ""
        
        # Empty string
        assert mapper._date_value("") == ""
        
        # Invalid date
        assert mapper._date_value("invalid-date") == ""
    
    def test_decimal_value_transformation(self, header_mapper_with_mock_config):
        """Test decimal value transformation."""
        mapper = header_mapper_with_mock_config
        
        # Positive decimal
        assert mapper._decimal_value("123.456", 10) == "123.46"
        
        # Negative decimal
        assert mapper._decimal_value("-123.456", 10) == "-123.46"
        
        # Integer
        assert mapper._decimal_value("100", 10) == "100.00"
        
        # With comma separator
        assert mapper._decimal_value("1,234.56", 10) == "1234.56"
        
        # None value
        assert mapper._decimal_value(None, 10) == ""
        
        # Empty string
        assert mapper._decimal_value("", 10) == ""
        
        # Truncation
        assert mapper._decimal_value("12345678.90", 8) == "12345678"
    
    def test_strip_leading_zeros_transformation(self, detail_mapper_with_mock_config):
        """Test strip leading zeros transformation."""
        mapper = detail_mapper_with_mock_config
        
        # Line sequence numbers (divisible by 100)
        assert mapper._strip_leading_zeros("0100", 10) == "1"
        assert mapper._strip_leading_zeros("0200", 10) == "2"
        assert mapper._strip_leading_zeros("0300", 10) == "3"
        
        # Alphanumeric line sequence numbers (extract numeric part, divisible by 100)
        assert mapper._strip_leading_zeros("0100A", 10) == "1"
        assert mapper._strip_leading_zeros("0200A", 10) == "2"
        assert mapper._strip_leading_zeros("0300B", 10) == "3"
        
        # Regular leading zeros
        assert mapper._strip_leading_zeros("0001", 10) == "1"
        assert mapper._strip_leading_zeros("0099", 10) == "99"
        
        # Alphanumeric with leading zeros (extract numeric part)
        assert mapper._strip_leading_zeros("0001A", 10) == "1"
        assert mapper._strip_leading_zeros("0099B", 10) == "99"
        
        # Alphanumeric without sequence numbers
        assert mapper._strip_leading_zeros("0A", 10) == "A"
        assert mapper._strip_leading_zeros("00AB", 10) == "AB"
        
        # No leading zeros
        assert mapper._strip_leading_zeros("123", 10) == "123"
        
        # None value
        assert mapper._strip_leading_zeros(None, 10) == ""
        
        # Empty string
        assert mapper._strip_leading_zeros("", 10) == ""
        
        # All zeros
        assert mapper._strip_leading_zeros("0000", 10) == "0"
    
    def test_apply_transformation_unknown_type(self, header_mapper_with_mock_config):
        """Test apply transformation with unknown type."""
        mapper = header_mapper_with_mock_config
        
        result = mapper._apply_transformation("test", "unknown_transform", "test_field", 10)
        
        # Should fall back to string_value
        assert result == "test"
    
    def test_apply_transformation_error_handling(self, header_mapper_with_mock_config):
        """Test apply transformation error handling."""
        mapper = header_mapper_with_mock_config
        
        # Pass invalid data type to decimal transformation
        result = mapper._apply_transformation("not-a-number", "decimal_value", "test_field", 10)
        
        assert result == ""
    
    def test_map_record_to_file(self, header_mapper_with_mock_config):
        """Test mapping record data to file format."""
        mapper = header_mapper_with_mock_config
        
        record_data = {
            'claim_number': 'CLM123456',
            'service_from_date': '2024-03-15',
            'billed_amount': '1234.56',
            'billing_provider_npi': '1234567890'
        }
        
        field_values = mapper.map_record_to_file(record_data)
        
        assert len(field_values) == 4
        assert field_values[0] == 'CLM123456'
        assert field_values[1] == '2024-03-15'
        assert field_values[2] == '1234.56'
        assert field_values[3] == '1234567890'
    
    def test_map_record_to_file_with_missing_data(self, header_mapper_with_mock_config):
        """Test mapping record with missing data."""
        mapper = header_mapper_with_mock_config
        
        record_data = {
            'claim_number': 'CLM123456'
            # Missing other fields
        }
        
        field_values = mapper.map_record_to_file(record_data)
        
        assert len(field_values) == 4
        assert field_values[0] == 'CLM123456'
        assert field_values[1] == ''  # Missing date
        assert field_values[2] == ''  # Missing amount
        assert field_values[3] == ''  # Missing NPI
    
    def test_create_record_line(self, header_mapper_with_mock_config):
        """Test creating record line from field values."""
        mapper = header_mapper_with_mock_config
        
        field_values = ['CLM123456', '2024-03-15', '1234.56', '1234567890']
        
        record_line = mapper.create_record_line(field_values)
        
        assert record_line == 'CLM123456|2024-03-15|1234.56|1234567890'
    
    def test_create_header_line(self, header_mapper_with_mock_config):
        """Test creating header line."""
        mapper = header_mapper_with_mock_config
        
        header_line = mapper.create_header_line()
        
        assert header_line == 'ClaimNumber|ServiceFromDate|BilledAmount|BillingProviderNPI'
    
    def test_validate_mapped_record_valid(self, header_mapper_with_mock_config):
        """Test validation of valid mapped record."""
        mapper = header_mapper_with_mock_config
        
        field_values = ['CLM123456', '2024-03-15', '1234.56', '1234567890']
        
        errors = mapper.validate_mapped_record(field_values)
        
        assert len(errors) == 0
    
    def test_validate_mapped_record_missing_required(self, header_mapper_with_mock_config):
        """Test validation with missing required field."""
        mapper = header_mapper_with_mock_config
        
        field_values = ['', '2024-03-15', '1234.56', '1234567890']
        
        errors = mapper.validate_mapped_record(field_values)
        
        assert len(errors) > 0
        assert any('ClaimNumber' in error for error in errors)
    
    def test_validate_mapped_record_exceeds_max_length(self, header_mapper_with_mock_config):
        """Test validation with field exceeding max length."""
        mapper = header_mapper_with_mock_config
        
        field_values = ['CLM' + 'X' * 60, '2024-03-15', '1234.56', '1234567890']
        
        errors = mapper.validate_mapped_record(field_values)
        
        assert len(errors) > 0
        assert any('max length' in error.lower() for error in errors)
    
    def test_validate_mapped_record_missing_fields(self, header_mapper_with_mock_config):
        """Test validation with missing fields."""
        mapper = header_mapper_with_mock_config
        
        field_values = ['CLM123456', '2024-03-15']  # Only 2 of 4 fields
        
        errors = mapper.validate_mapped_record(field_values)
        
        assert len(errors) > 0
        assert any('Missing field' in error for error in errors)
    
    def test_get_source_value(self, header_mapper_with_mock_config):
        """Test getting source value from record."""
        mapper = header_mapper_with_mock_config
        
        field_def = {
            'field_name': 'TestField',
            'source_field': 'test_field'
        }
        
        record_data = {
            'test_field': 'test_value'
        }
        
        value = mapper._get_source_value(field_def, record_data)
        
        assert value == 'test_value'
    
    def test_get_source_value_missing(self, header_mapper_with_mock_config):
        """Test getting missing source value."""
        mapper = header_mapper_with_mock_config
        
        field_def = {
            'field_name': 'TestField',
            'source_field': 'missing_field'
        }
        
        record_data = {
            'other_field': 'value'
        }
        
        value = mapper._get_source_value(field_def, record_data)
        
        assert value is None
    
    def test_get_source_value_no_source_field(self, header_mapper_with_mock_config):
        """Test getting value when no source field defined."""
        mapper = header_mapper_with_mock_config
        
        field_def = {
            'field_name': 'TestField'
        }
        
        record_data = {}
        
        value = mapper._get_source_value(field_def, record_data)
        
        assert value is None
    
    def test_load_field_definitions_error(self):
        """Test error handling when loading field definitions."""
        with patch('builtins.open', side_effect=FileNotFoundError("File not found")):
            with pytest.raises(FileNotFoundError):
                MedxoomFieldMapper('header')


class TestMedxoomFieldMapperEdgeCases:
    """Test edge cases and boundary conditions."""
    
    @pytest.fixture
    def simple_mapper(self):
        """Create a simple mapper for edge case testing."""
        mock_config = {
            "standard_fields": [],
            "notes": {"delimiter": "|"}
        }
        with patch.object(MedxoomFieldMapper, '_load_field_definitions', return_value=mock_config):
            return MedxoomFieldMapper('header')
    
    def test_strip_leading_zeros_edge_cases(self, simple_mapper):
        """Test strip leading zeros with edge cases."""
        mapper = simple_mapper
        
        # Very large sequence number
        assert mapper._strip_leading_zeros("10000", 10) == "100"
        
        # Single digit
        assert mapper._strip_leading_zeros("5", 10) == "5"
        
        # Mixed alphanumeric - extract numeric part
        assert mapper._strip_leading_zeros("001ABC", 10) == "1"
    
    def test_decimal_value_edge_cases(self, simple_mapper):
        """Test decimal value with edge cases."""
        mapper = simple_mapper
        
        # Very small number
        assert mapper._decimal_value("0.01", 10) == "0.01"
        
        # Zero
        assert mapper._decimal_value("0", 10) == "0.00"
        
        # Scientific notation
        result = mapper._decimal_value("1.5e2", 10)
        assert result == "150.00"
    
    def test_date_value_edge_cases(self, simple_mapper):
        """Test date value with edge cases."""
        mapper = simple_mapper
        
        # Different separators
        assert mapper._date_value("03-15-2024") == "2024-03-15"
        assert mapper._date_value("15/03/2024") == "2024-03-15"
        
        # Edge dates
        assert mapper._date_value("01-01-2024") == "2024-01-01"
        assert mapper._date_value("12-31-2024") == "2024-12-31"
