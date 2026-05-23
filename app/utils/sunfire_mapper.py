"""
Sunfire field mapping and transformation module.
Maps provider and network data to Sunfire pipe-delimited format.
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Any
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class SunfireFieldMapper:
    """Maps data to Sunfire pipe-delimited format."""
    
    def __init__(self, layout_type: str = 'provider'):
        """
        Initialize mapper with field definitions.
        
        Args:
            layout_type: Type of layout - 'provider' or 'network'
        """
        self.layout_type = layout_type
        
        if layout_type == 'provider':
            config_file = 'sunfire_provider_layout.json'
        elif layout_type == 'network':
            config_file = 'sunfire_network_layout.json'
        else:
            raise ValueError(f"Invalid layout type: {layout_type}")
        
        config_path = Path(__file__).parent.parent / 'config' / config_file
        self.field_definitions = self._load_field_definitions(config_path)
        self.delimiter = self.field_definitions.get('notes', {}).get('delimiter', '|')
        
    def _load_field_definitions(self, config_path: Path) -> Dict:
        """Load field definitions from configuration file."""
        try:
            with open(config_path, 'r') as f:
                config = json.load(f)
            logger.info(f"Loaded {len(config['standard_fields'])} Sunfire {self.layout_type} field definitions")
            return config
        except Exception as e:
            logger.error(f"Failed to load field definitions from {config_path}: {e}")
            raise
    
    def _apply_transformation(self, value: Any, transformation: str, field_name: str, max_length: Optional[int] = None) -> str:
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
            
            elif transformation == 'zip_code_5':
                return self._zip_code_5(value)
            
            elif transformation == 'boolean_yn':
                return self._boolean_yn(value)
            
            elif transformation == 'numeric_value':
                return self._numeric_value(value, max_length)
            
            else:
                logger.warning(f"Unknown transformation: {transformation}")
                return self._string_value(value, max_length)
                
        except Exception as e:
            logger.error(f"Error applying transformation {transformation} to field '{field_name}' with value '{value}': {e}")
            return ''
    
    def _string_value(self, value: Any, max_length: Optional[int] = None) -> str:
        """Return string value, empty if None, truncate to max_length if specified."""
        if value is None or str(value).strip() == '':
            return ''
        
        result = str(value).strip()
        
        if max_length and len(result) > max_length:
            logger.warning(f"Truncating value from {len(result)} to {max_length} chars: {result[:50]}...")
            result = result[:max_length]
        
        return result
    
    def _zip_code_5(self, value: Any) -> str:
        """Extract first 5 digits of zip code."""
        if not value:
            return ''
        
        # Remove non-digits
        digits = re.sub(r'[^\d]', '', str(value))
        
        if len(digits) >= 5:
            return digits[:5]
        
        return digits if digits else ''
    
    def _boolean_yn(self, value: Any) -> str:
        """Convert boolean to Y/N."""
        if value is None or value == '':
            return 'N'
        
        str_value = str(value).strip().upper()
        
        if str_value in ('TRUE', 'YES', 'Y', '1', 'T'):
            return 'Y'
        elif str_value in ('FALSE', 'NO', 'N', '0', 'F'):
            return 'N'
        
        return 'N'
    
    def _numeric_value(self, value: Any, max_length: Optional[int] = None) -> str:
        """Return numeric value as string."""
        if value is None or str(value).strip() == '':
            return ''
        
        # Extract numeric part
        numeric_str = re.sub(r'[^\d]', '', str(value))
        
        if max_length and len(numeric_str) > max_length:
            logger.warning(f"Truncating numeric value from {len(numeric_str)} to {max_length} chars")
            numeric_str = numeric_str[:max_length]
        
        return numeric_str if numeric_str else ''
    
    def map_record_to_file(self, record_data: Dict[str, Any]) -> List[str]:
        """
        Map record data to Sunfire format fields.
        
        Args:
            record_data: Dictionary containing record data
            
        Returns:
            List of formatted field values in order
        """
        field_values = []
        
        for field_def in self.field_definitions['standard_fields']:
            field_name = field_def['field_name']
            
            try:
                # Get raw value from record data or use default
                raw_value = self._get_source_value(field_def, record_data)
                
                # Apply transformation
                max_length = field_def.get('max_length')
                formatted_value = self._apply_transformation(
                    raw_value,
                    field_def['transformation'],
                    field_name,
                    max_length
                )
                
                field_values.append(formatted_value)
                
            except Exception as e:
                logger.error(f"Error mapping field {field_name}: {e}")
                field_values.append('')
        
        return field_values
    
    def _get_source_value(self, field_def: Dict, record_data: Dict[str, Any]) -> Any:
        """Get source value from record data based on field definition."""
        source_field = field_def.get('source_field')
        
        if not source_field:
            return field_def.get('default_value')
        
        value = record_data.get(source_field)
        
        if value is None or (isinstance(value, str) and value.strip() == ''):
            return field_def.get('default_value')
        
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
            required = field_def['required']
            valid_values = field_def.get('valid_values', [])
            max_length = field_def.get('max_length')
            
            if i >= len(field_values):
                errors.append(f"Missing field: {field_name}")
                continue
            
            value = field_values[i]
            
            # Check required fields
            if required == 'R' and not value:
                errors.append(f"Required field '{field_name}' is empty")
            
            # Check max length
            if max_length and len(value) > max_length:
                errors.append(f"Field '{field_name}' exceeds max length of {max_length}: {len(value)} chars")
            
            # Check valid values if specified
            if valid_values and value:
                if value not in valid_values:
                    errors.append(f"Field '{field_name}' has invalid value: '{value}', expected one of {valid_values}")
        
        return errors
