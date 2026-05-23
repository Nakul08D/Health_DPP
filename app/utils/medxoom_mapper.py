"""
Medxoom field mapping and transformation module.
Maps claim header and detail data to Medxoom pipe-delimited format.
"""
import re
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class MedxoomFieldMapper:
    """Maps data to Medxoom pipe-delimited format."""
    
    def __init__(self, layout_type: str = 'header'):
        """
        Initialize mapper with field definitions.
        
        Args:
            layout_type: Type of layout - 'header' or 'detail'
        """
        self.layout_type = layout_type
        
        if layout_type == 'header':
            config_file = 'medxoom_claim_header_layout.json'
        elif layout_type == 'detail':
            config_file = 'medxoom_claim_detail_layout.json'
        else:
            raise ValueError(f"Unknown layout type: {layout_type}. Must be 'header' or 'detail'")
        
        config_path = Path(__file__).parent.parent / 'config' / config_file
        self.field_definitions = self._load_field_definitions(config_path)
        self.delimiter = self.field_definitions.get('notes', {}).get('delimiter', '|')
        
    def _load_field_definitions(self, config_path: Path) -> Dict:
        """Load field definitions from configuration file."""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading field definitions from {config_path}: {e}")
            raise
    
    def _apply_transformation(self, value: Any, transformation: str, 
                            field_name: str, max_length: Optional[int] = None) -> str:
        """
        Apply transformation to a field value.
        
        Args:
            value: Raw field value
            transformation: Transformation type
            field_name: Name of the field being transformed
            max_length: Maximum length for the field
            
        Returns:
            Formatted string value
        """
        try:
            if transformation == 'string_value':
                return self._string_value(value, max_length)
            elif transformation == 'numeric_value':
                return self._numeric_value(value, max_length)
            elif transformation == 'date_value':
                return self._date_value(value)
            elif transformation == 'decimal_value':
                return self._decimal_value(value, max_length)
            elif transformation == 'strip_leading_zeros':
                return self._strip_leading_zeros(value, max_length)
            else:
                logger.warning(f"Unknown transformation '{transformation}' for field '{field_name}'. Using string_value.")
                return self._string_value(value, max_length)
                
        except Exception as e:
            logger.warning(f"Error applying transformation '{transformation}' to field '{field_name}': {e}")
            return ''
    
    def _string_value(self, value: Any, max_length: Optional[int] = None) -> str:
        """Return string value, empty if None, truncate to max_length if specified."""
        if value is None or str(value).strip() == '':
            return ''
        
        result = str(value).strip()
        
        if max_length and len(result) > max_length:
            logger.warning(f"String value truncated from {len(result)} to {max_length} characters")
            return result[:max_length]
        
        return result
    
    def _numeric_value(self, value: Any, max_length: Optional[int] = None) -> str:
        """Return numeric value as string (digits only)."""
        if value is None or str(value).strip() == '':
            return ''
        
        # Extract numeric part only
        numeric_str = re.sub(r'[^\d]', '', str(value))
        
        if max_length and len(numeric_str) > max_length:
            logger.warning(f"Numeric value truncated from {len(numeric_str)} to {max_length} digits")
            return numeric_str[:max_length]
        
        return numeric_str if numeric_str else ''
    
    def _date_value(self, value: Any) -> str:
        """Return date in YYYY-MM-DD format."""
        if value is None or str(value).strip() == '':
            return ''
        
        try:
            # If already a datetime object
            if isinstance(value, datetime):
                return value.strftime('%Y-%m-%d')
            
            # Try parsing string date
            value_str = str(value).strip()
            
            # Try common date formats
            date_formats = [
                '%Y-%m-%d',
                '%m/%d/%Y',
                '%d/%m/%Y',
                '%Y%m%d',
                '%m-%d-%Y',
                '%d-%m-%Y'
            ]
            
            for fmt in date_formats:
                try:
                    parsed_date = datetime.strptime(value_str, fmt)
                    return parsed_date.strftime('%Y-%m-%d')
                except ValueError:
                    continue
            
            logger.warning(f"Unable to parse date value: {value}")
            return ''
            
        except Exception as e:
            logger.warning(f"Error parsing date value '{value}': {e}")
            return ''
    
    def _decimal_value(self, value: Any, max_length: Optional[int] = None) -> str:
        """Return decimal value with 2 decimal places, negative values allowed."""
        if value is None or str(value).strip() == '':
            return ''
        
        try:
            # Convert to float and format with 2 decimal places
            numeric_value = float(str(value).replace(',', ''))
            formatted_value = f"{numeric_value:.2f}"
            
            if max_length and len(formatted_value) > max_length:
                logger.warning(f"Decimal value truncated from {len(formatted_value)} to {max_length} characters")
                return formatted_value[:max_length]
            
            return formatted_value
            
        except (ValueError, TypeError) as e:
            logger.warning(f"Error converting value '{value}' to decimal: {e}")
            return ''
    
    def _process_numeric_value(self, numeric_val: int) -> str:
        """Process numeric value by dividing sequence numbers or removing leading zeros."""
        if numeric_val >= 100 and numeric_val % 100 == 0:
            return str(numeric_val // 100)
        return str(numeric_val)
    
    def _process_alphanumeric_value(self, str_value: str) -> str:
        """Process alphanumeric value by extracting and processing numeric part."""
        import re
        numeric_match = re.match(r'^(\d+)([A-Za-z]+)$', str_value)
        if not numeric_match:
            return str_value.lstrip('0')
        
        numeric_part = numeric_match.group(1)
        numeric_val = int(numeric_part)
        
        if numeric_val > 0:
            return self._process_numeric_value(numeric_val)
        
        return str_value.lstrip('0')
    
    def _strip_leading_zeros(self, value: Any, max_length: Optional[int] = None) -> str:
        """Return string value with leading zeros stripped. For line sequence numbers (0100, 0200), divide by 100.
        For alphanumeric line numbers like 0100A, 0200A, extract just the numeric part."""
        if value is None or str(value).strip() == '':
            return ''
        
        str_value = str(value).strip()
        
        # For pure numeric values
        if str_value.isdigit():
            try:
                numeric_val = int(str_value)
                result = self._process_numeric_value(numeric_val)
            except ValueError:
                result = str_value.lstrip('0')
        else:
            result = self._process_alphanumeric_value(str_value)
        
        # If all zeros or empty after stripping, keep at least empty string
        if not result:
            result = ''
        
        if max_length and len(result) > max_length:
            logger.warning(f"String value truncated from {len(result)} to {max_length} characters")
            return result[:max_length]
        
        return result
    
    def map_record_to_file(self, record_data: Dict[str, Any]) -> List[str]:
        """
        Map record data to Medxoom format fields.
        
        Args:
            record_data: Dictionary containing record data
            
        Returns:
            List of formatted field values in order
        """
        field_values = []
        
        for field_def in self.field_definitions['standard_fields']:
            field_name = field_def['field_name']
            default_value = field_def.get('default_value')
            transformation = field_def.get('transformation', 'string_value')
            max_length = field_def.get('max_length')
            
            # Get source value
            value = self._get_source_value(field_def, record_data)
            
            # Use default if no value found
            if value is None or (isinstance(value, str) and value.strip() == ''):
                value = default_value
            
            # Apply transformation
            formatted_value = self._apply_transformation(value, transformation, field_name, max_length)
            
            field_values.append(formatted_value)
        
        return field_values
    
    def _get_source_value(self, field_def: Dict, record_data: Dict[str, Any]) -> Any:
        """Get source value from record data based on field definition."""
        source_field = field_def.get('source_field')
        
        if not source_field:
            return None
        
        value = record_data.get(source_field)
        
        if value is None or (isinstance(value, str) and value.strip() == ''):
            return None
        
        return value
    
    def create_record_line(self, field_values: List[str]) -> str:
        """
        Create pipe-delimited record line from field values.
        
        Args:
            field_values: List of field values
            
        Returns:
            Pipe-delimited record string
        """
        return self.delimiter.join(field_values)
    
    def create_header_line(self) -> str:
        """Create header line with field names."""
        field_names = [field_def['field_name'] for field_def in self.field_definitions['standard_fields']]
        return self.delimiter.join(field_names)
    
    def validate_mapped_record(self, field_values: List[str]) -> List[str]:
        """
        Validate mapped record.
        
        Args:
            field_values: List of field values
            
        Returns:
            List of validation error messages
        """
        errors = []
        
        for i, field_def in enumerate(self.field_definitions['standard_fields']):
            field_name = field_def['field_name']
            required = field_def.get('required', 'O')
            max_length = field_def.get('max_length')
            
            if i >= len(field_values):
                errors.append(f"Missing field: {field_name}")
                continue
            
            field_value = field_values[i]
            
            # Check required fields
            if required == 'R' and (not field_value or field_value.strip() == ''):
                errors.append(f"Required field '{field_name}' is empty")
            
            # Check max length
            if max_length and len(field_value) > max_length:
                errors.append(f"Field '{field_name}' exceeds max length {max_length}")
        
        return errors
