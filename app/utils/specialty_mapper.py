"""
Specialty field mapping and transformation module.
Maps specialty data fields to specialty import file format with appropriate transformations.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Any
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class SpecialtyFieldMapper:
    """Maps specialty data to specialty import file format with transformations."""
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize mapper with field definitions.
        
        Args:
            config_path: Path to specialty field configuration JSON file
        """
        if config_path is None:
            config_path = Path(__file__).parent.parent / 'config' / 'provider_specialty_layout.json'
        
        self.config_path = Path(config_path)
        self.field_definitions = self._load_field_definitions()
        
    def _load_field_definitions(self) -> Dict:
        """Load specialty field definitions from configuration file."""
        try:
            with open(self.config_path, 'r') as f:
                config = json.load(f)
            logger.info(f"Loaded {len(config['standard_fields'])} specialty field definitions")
            return config
        except Exception as e:
            logger.error(f"Failed to load specialty field definitions from {self.config_path}: {e}")
            raise
    
    def _apply_transformation(self, value: Any, transformation: str, length: int, field_name: str = "") -> str:
        """
        Apply transformation to a field value.
        
        Args:
            value: Raw field value
            transformation: Transformation type
            length: Target field length
            field_name: Field name for context
            
        Returns:
            Formatted string value with EXACT field length
        """        
        try:
            if transformation == 'string_pad':
                return self._string_pad(str(value) if value is not None else '', length)
            
            elif transformation == 'string_pad_upper':
                return self._string_pad(str(value).upper() if value is not None else '', length)
            
            elif transformation == 'specialty_description_mapping':
                return self._specialty_description_mapping(value, length)
            
            elif transformation == 'raps_indicator_mapping':
                return self._raps_indicator_mapping(value, length)
            
            else:
                logger.warning(f"Unknown transformation: {transformation}")
                return self._string_pad(str(value) if value is not None else '', length)
                
        except Exception as e:
            logger.error(f"Error applying transformation {transformation} to value '{value}': {e}")
            return ' ' * length

    def _string_pad(self, value: str, length: int) -> str:
        """Pad string with spaces to EXACT specified length."""
        if not value or value.strip() == '':
            return ' ' * length
        
        # Clean the value
        clean_value = str(value).strip()
        
        # Truncate if too long
        if len(clean_value) > length:
            logger.warning(f"Truncating value '{clean_value}' to {length} characters")
            return clean_value[:length]
        
        # Pad with spaces to exact length
        return clean_value.ljust(length)

    def _specialty_description_mapping(self, specialty_data: Any, length: int) -> str:
        """
        Map specialty code to description using provided description or lookup.
        
        Args:
            specialty_data: Dictionary containing specialty_code and specialty_code_description
            length: Target field length (120 characters)
            
        Returns:
            Specialty description padded to exact length
        """
        # If specialty_data is a dict, extract description and code
        if isinstance(specialty_data, dict):
            provided_description = specialty_data.get('specialty_code_description', '').strip()
            specialty_code = specialty_data.get('specialty_code', '').strip()
        else:
            # Fallback if not a dict
            provided_description = ''
            specialty_code = str(specialty_data).strip() if specialty_data else ''
        
        # Use provided description if available and not empty
        if provided_description:
            logger.debug(f"Using provided description for {specialty_code}: {provided_description}")
            return self._string_pad(provided_description.upper(), length)
        
        # Map from specialty code if no description provided
        if specialty_code:
            specialty_codes = self.field_definitions.get('specialty_codes', {})
            mapped_description = specialty_codes.get(specialty_code, '')
            
            if mapped_description:
                logger.debug(f"Mapped specialty code {specialty_code} to description: {mapped_description}")
                return self._string_pad(mapped_description, length)
            else:
                logger.warning(f"No description mapping found for specialty code: {specialty_code}")
                # Use a generic description based on the code
                return self._string_pad(f"SPECIALTY CODE {specialty_code}", length)
        
        # Default description if no code
        logger.warning("No specialty code or description provided")
        return self._string_pad("UNKNOWN SPECIALTY", length)

    def _raps_indicator_mapping(self, specialty_code: Any, length: int = 1) -> str:
        """
        Map specialty code to RAPS indicator.
        
        Args:
            specialty_code: Specialty code to map
            length: Target field length (usually 1)
            
        Returns:
            RAPS indicator: 'Y' or 'N'
        """
        if not specialty_code:
            return self._string_pad('N', length)
        
        # Extract specialty code if it's a dict
        if isinstance(specialty_code, dict):
            code = specialty_code.get('specialty_code', '')
        else:
            code = str(specialty_code).strip()
        
        raps_indicators = self.field_definitions.get('raps_indicator', {})
        raps_value = raps_indicators.get(code, 'N')  # Default to 'N'
        
        logger.debug(f"RAPS indicator for specialty {code}: {raps_value}")
        return self._string_pad(raps_value, length)

    def map_specialty_to_file(self, specialty_data: Dict[str, Any]) -> Dict[int, str]:
        """
        Map specialty data to specialty import fields.
        
        Args:
            specialty_data: Dictionary containing specialty record data
            
        Returns:
            Dictionary mapping field numbers to formatted values
        """
        specialty_record = {}
        
        for field_def in self.field_definitions['standard_fields']:
            field_num = field_def['field_number']
            field_name = field_def['field_name']
            
            try:
                # Store current field definition for transformation methods
                self._current_field_def = field_def
                
                # Get raw value from specialty data or use default
                raw_value = self._get_source_value(field_def, specialty_data)
                
                # Apply transformation
                formatted_value = self._apply_transformation(
                    raw_value, 
                    field_def['transformation'], 
                    field_def['length'],
                    field_name
                )
                
                specialty_record[field_num] = formatted_value
                
            except Exception as e:
                logger.error(f"Error mapping field {field_num} ({field_name}): {e}")
                # Use empty string padded to field length as fallback
                specialty_record[field_num] = ' ' * field_def['length']
            finally:
                # Clean up field definition reference
                if hasattr(self, '_current_field_def'):
                    delattr(self, '_current_field_def')
        
        return specialty_record

    def _get_source_value(self, field_def: Dict, specialty_data: Dict[str, Any]) -> Any:
        """
        Get source value from specialty data based on field definition.
        """
        if not field_def['source_field']:
            return field_def['default_value']

        source_field = field_def['source_field']
        field_name = field_def['field_name']
        
        # Special handling for fields that need the full specialty data
        if field_name in ['specialty_code_description', 'raps_indicator']:
            return specialty_data
        
        # Regular field mapping for provider_specialty_code
        value = specialty_data.get(source_field)
        return value if value is not None else field_def.get('default_value')

    def get_record_length(self) -> int:
        """Get total record length based on field definitions."""
        if not self.field_definitions['standard_fields']:
            return 0
            
        last_field = max(self.field_definitions['standard_fields'], 
                        key=lambda x: x['end_position'])
        return last_field['end_position']
