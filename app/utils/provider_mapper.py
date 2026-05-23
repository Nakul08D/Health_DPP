"""
Provider field mapping and transformation module.
Maps provider data fields to provider import file format with appropriate transformations.
"""

import json
import logging
import re
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Optional, Any
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class ProviderFieldMapper:
    """Maps provider data to provider import file format with transformations."""
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize mapper with field definitions.
        
        Args:
            config_path: Path to provider field configuration JSON file
        """
        if config_path is None:
            config_path = Path(__file__).parent.parent / 'config' / 'provider_layout.json'
        
        self.config_path = Path(config_path)
        self.field_definitions = self._load_field_definitions()
        
    def _load_field_definitions(self) -> Dict:
        """Load provider field definitions from configuration file."""
        try:
            with open(self.config_path, 'r') as f:
                config = json.load(f)
            logger.info(f"Loaded {len(config['standard_fields'])} provider field definitions")
            return config
        except Exception as e:
            logger.error(f"Failed to load provider field definitions from {self.config_path}: {e}")
            raise
    
    def _apply_transformation(self, value: Any, transformation: str, length: int) -> str:
        """
        Apply transformation to a field value.
        
        Args:
            value: Raw field value
            transformation: Transformation type
            length: Target field length
            
        Returns:
            Formatted string value with EXACT field length
        """        
        try:
            if transformation == 'string_pad':
                return self._string_pad(str(value) if value is not None else '', length)
            
            elif transformation == 'string_pad_upper':
                return self._string_pad(str(value).upper() if value is not None else '', length)
            
            elif transformation == 'date_ccyymmdd':
                return self._format_date(value, length)
            
            elif transformation == 'date_ccyymmdd_required':
                return self._format_date_required(value, length)
            
            elif transformation == 'phone_area_code':
                return self._extract_area_code(str(value) if value is not None else '', length)
            
            elif transformation == 'phone_number':
                return self._extract_phone_number(str(value) if value is not None else '', length)
            
            elif transformation == 'zip_code_5':
                return self._extract_zip_5(str(value) if value is not None else '', length)
            
            elif transformation == 'zip_code_plus4':
                return self._extract_zip_plus4(str(value) if value is not None else '', length)
            
            elif transformation == 'provider_type_mapping':
                return self._provider_type_mapping(value, length)
            
            elif transformation == 'address_type_mapping':
                return self._address_type_mapping(value, length)
            
            elif transformation == 'specialty_code_mapping':
                return self._specialty_code_mapping(value, length)
            
            else:
                logger.warning(f"Unknown transformation: {transformation}")
                return self._string_pad(str(value) if value is not None else '', length)
                
        except Exception as e:
            logger.error(f"Error applying transformation {transformation} to value '{value}': {e}")
            # For required date fields, still try to apply defaults
            if transformation == 'date_ccyymmdd_required':
                if hasattr(self, '_current_field_def') and self._current_field_def:
                    default_value = self._current_field_def.get('default_value')
                    if default_value:
                        return self._string_pad(str(default_value), length)
                return self._string_pad('19000101', length)
            return ' ' * length

    def _format_date_required(self, value: Any, length: int = 8) -> str:
        """Format date to CCYYMMDD format with required defaults for empty values."""
        if value and str(value).strip():
            formatted_date = self._format_date(value, length)
            if formatted_date and formatted_date.strip():
                return formatted_date
        
        if hasattr(self, '_current_field_def') and self._current_field_def:
            default_value = self._current_field_def.get('default_value')
            if default_value:
                logger.debug(f"Using default date value: {default_value}")
                return self._string_pad(str(default_value), length)
        
        logger.debug("Using fallback default date: 19000101")
        return self._string_pad('19000101', length)
        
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
    
    def _format_date(self, value: Any, length: int = 8) -> str:
        """Format date to CCYYMMDD format with EXACT length."""
        if not value or str(value).strip() == '':
            return ' ' * length
        
        try:
            if isinstance(value, str):
                # Try to parse various date formats
                for fmt in ['%Y-%m-%d', '%m/%d/%Y', '%m-%d-%Y', '%Y/%m/%d']:
                    try:
                        date_obj = datetime.strptime(value, fmt).date()
                        formatted = date_obj.strftime('%Y%m%d')
                        return self._string_pad(formatted, length)
                    except ValueError:
                        continue
                        
            elif isinstance(value, (date, datetime)):
                formatted = value.strftime('%Y%m%d')
                return self._string_pad(formatted, length)
                
            logger.warning(f"Could not format date: {value}")
            return ' ' * length
            
        except Exception as e:
            logger.error(f"Error formatting date '{value}': {e}")
            return ' ' * length
    
    def _format_phone(self, phone: str, length: int) -> str:
        """Format phone number removing non-digits and padding with EXACT length."""
        if not phone:
            return ' ' * length
        
        # Remove non-digits
        digits = re.sub(r'[^\d]', '', phone)
        
        if not digits:
            return ' ' * length
        
        # Truncate if too long
        if len(digits) > length:
            digits = digits[:length]
        
        return self._string_pad(digits, length)
    
    def _boolean_to_yn(self, value: Any, length: int = 1) -> str:
        """
        Convert various boolean representations to Y/N format.
        
        Args:
            value: Boolean value in various formats
            length: Target field length (usually 1)
            
        Returns:
            'Y' or 'N' padded to exact length
        """
        if value is None or value == '':
            return self._string_pad('N', length)
        
        # Convert to string and normalize
        str_value = str(value).strip().lower()
        
        # Handle empty string after stripping
        if not str_value:
            return self._string_pad('N', length)
        
        # Map various boolean representations
        true_values = {'true', 'yes', 'y', '1', 'on', 'enabled', 'active'}
        false_values = {'false', 'no', 'n', '0', 'off', 'disabled', 'inactive'}
        
        if str_value in true_values:
            return self._string_pad('Y', length)
        elif str_value in false_values:
            return self._string_pad('N', length)
        else:
            # If value doesn't match known patterns, log warning and default to N
            logger.warning(f"Unknown boolean value '{value}', defaulting to N")
            return self._string_pad('N', length)

    def _zero_pad(self, value: str, length: int) -> str:
        """Pad numeric string with zeros to EXACT specified length."""
        if not value or value.strip() == '':
            return ' ' * length
        
        # Remove non-numeric characters
        numeric_value = re.sub(r'[^\d]', '', str(value))
        if not numeric_value:
            return ' ' * length
            
        # Truncate if too long
        if len(numeric_value) > length:
            logger.warning(f"Truncating numeric value '{numeric_value}' to {length} characters")
            return numeric_value[:length]
            
        # Pad with zeros to exact length
        return numeric_value.zfill(length)

    def _provider_type_mapping(self, value: Any, length: int) -> str:
        """
        Map provider type values to standard codes.
        
        Args:
            value: Provider type value from database
            length: Target field length (usually 15)
            
        Returns:
            Mapped provider type: INSTITUTIONAL, PROFESSIONAL, or PHARMACY
        """
        if not value or str(value).strip() == '':
            # Default to PROFESSIONAL if blank
            return self._string_pad('PROFESSIONAL', length)
        
        # Convert to string and normalize
        provider_type = str(value).strip().upper()
        
        # Provider type mapping
        type_mapping = {
            'INSTITUTION': 'INSTITUTIONAL',
            'INSTITUTIONAL': 'INSTITUTIONAL',
            'HOSPITAL': 'INSTITUTIONAL',
            'FACILITY': 'INSTITUTIONAL',
            'PROF': 'PROFESSIONAL',
            'PROFESSIONAL': 'PROFESSIONAL',
            'PHYSICIAN': 'PROFESSIONAL', 
            'DOCTOR': 'PROFESSIONAL',
            'MD': 'PROFESSIONAL',
            'DO': 'PROFESSIONAL',
            'NURSE': 'PROFESSIONAL',
            'THERAPIST': 'PROFESSIONAL',
            'PHARMACY': 'PHARMACY',
            'PHARM': 'PHARMACY',
            'PHARMACIST': 'PHARMACY',
            'DRUG': 'PHARMACY'
        }
        
        # Get mapped value or default to PROFESSIONAL
        mapped_value = type_mapping.get(provider_type, 'PROFESSIONAL')
        
        logger.debug(f"Provider type mapping: {provider_type} -> {mapped_value}")
        return self._string_pad(mapped_value, length)

    def _address_type_mapping(self, value: Any, length: int) -> str:
        """
        Map address types from API to provider file format.
        
        Args:
            value: Address type from API (PHYSICAL, BILLING, MAILING)
            length: Target field length (usually 10)
            
        Returns:
            Mapped address type: PHYSICAL->OFFICE1, others remain the same
        """
        if not value or str(value).strip() == '':
            return self._string_pad('OFFICE1', length)
        
        # Convert to string and normalize
        address_type = str(value).strip().upper()
        
        # Address type mapping per specification
        address_mapping = {
            'PHYSICAL': 'OFFICE1',
            'BILLING': 'BILLING',
            'MAILING': 'MAILING',
            'OFFICE': 'OFFICE1',
            'OFFICE1': 'OFFICE1'
        }
        
        # Get mapped value or default to OFFICE1
        mapped_value = address_mapping.get(address_type, 'OFFICE1')
        
        logger.debug(f"Address type mapping: {address_type} -> {mapped_value}")
        return self._string_pad(mapped_value, length)

    def _specialty_code_mapping(self, value: Any, length: int) -> str:
        """
        Map specialty codes from descriptions to specialty codes.
        Handles both description-to-code mapping and code-to-code validation.
        Preserves valid specialty codes as-is.
        
        Args:
            value: Specialty description or code from API
            length: Target field length (usually 10)
            
        Returns:
            Specialty code (numeric or alphanumeric code as string)
        """
        if not value or str(value).strip() == '':
            return ' ' * length
        
        # Convert to string and normalize
        specialty_value = str(value).strip().upper()
        
        # Load specialty mapping from config if not already loaded
        if not hasattr(self, '_specialty_config'):
            try:
                import json
                from pathlib import Path
                config_path = Path(__file__).parent.parent / 'config' / 'provider_specialty_layout.json'
                with open(config_path, 'r') as f:
                    self._specialty_config = json.load(f)
            except Exception as e:
                logger.error(f"Failed to load specialty config: {e}")
                self._specialty_config = {}
        
        specialty_codes = self._specialty_config.get('specialty_codes', {})
        reverse_mapping = self._specialty_config.get('specialty_codes_reverse', {})
        
        # First check if it's already a valid specialty code - if so, keep it as-is
        if specialty_value in specialty_codes:
            logger.debug(f"Valid specialty code found: {specialty_value}")
            return self._string_pad(specialty_value, length)
        
        # Check if it's a numeric code that should be preserved even if not in our mapping
        # This handles cases like 1004, 1110, etc. that are valid codes but not in our predefined list
        if specialty_value.isdigit() and len(specialty_value) <= 4:
            logger.debug(f"Preserving numeric specialty code: {specialty_value}")
            return self._string_pad(specialty_value, length)
        
        # Check if it's an alphanumeric code pattern (like NP11, NPMN, etc.)
        import re
        if re.match(r'^[A-Z]{1,4}[0-9]{0,3}$', specialty_value):
            logger.debug(f"Preserving alphanumeric specialty code: {specialty_value}")
            return self._string_pad(specialty_value, length)
        
        # Now check if it's a description that can be mapped to a code
        if specialty_value in reverse_mapping:
            mapped_value = reverse_mapping[specialty_value]
            logger.debug(f"Specialty description mapping: {specialty_value} -> {mapped_value}")
            return self._string_pad(mapped_value, length)
        
        # Fallback mappings for common variations
        fallback_mapping = {
            'FAMILY MEDICINE': '1012',
            'INTERNAL MED': '1013', 
            'CARDIO': '1025',
            'ORTHO': '1036',
            'ORTHOPEDIC': '1036',
            'SURGERY': '1024',
            'PEDS': '1038',
            'PEDIATRIC': '1038',
            'EMERGENCY': '1031',
            'ER': '1031',
            'PSYCH': '1060',
            'DERM': '1030',
            'NEURO': '1044',
            'OPHTHAL': '1048',
            'ENT': '1049',
            'RAD': '1054',
            'PATH': '1058',
            'URO': '1081',
            'PT': '1099',
            'OT': '1100',
            'ST': '1104',
            'SPEECH': '1104',
            'NP': 'NP11',
            'NURSE PRAC': 'NP11',
            'PA': '91',
            'PHYSICIAN ASST': '91'
        }
        
        # Check fallback mappings
        for key, code in fallback_mapping.items():
            if key in specialty_value:
                logger.debug(f"Specialty fallback mapping: {specialty_value} -> {code}")
                return self._string_pad(code, length)
        
        # Only log warning and default for actual descriptions/unknown values, not valid codes
        logger.warning(f"No specialty mapping found for '{specialty_value}', defaulting to 1012 (Family Practice)")
        return self._string_pad('1012', length)

    def map_provider_to_file(self, provider_data: Dict[str, Any]) -> Dict[int, str]:
        """
        Map provider data to provider import fields.
        
        Args:
            provider_data: Dictionary containing provider record data
            
        Returns:
            Dictionary mapping field numbers to formatted values
        """
        provider_record = {}
        
        for field_def in self.field_definitions['standard_fields']:
            field_num = field_def['field_number']
            field_name = field_def['field_name']
            
            try:
                # Store current field definition for transformation methods
                self._current_field_def = field_def
                
                # Get raw value from provider data or use default
                raw_value = self._get_source_value(field_def, provider_data)
                
                # Apply transformation
                formatted_value = self._apply_transformation(
                    raw_value, 
                    field_def['transformation'], 
                    field_def['length']
                )
                
                provider_record[field_num] = formatted_value
                
            except Exception as e:
                logger.error(f"Error mapping field {field_num} ({field_name}): {e}")
                # Use empty string padded to field length as fallback
                provider_record[field_num] = ' ' * field_def['length']
            finally:
                # Clean up field definition reference
                if hasattr(self, '_current_field_def'):
                    delattr(self, '_current_field_def')
        
        return provider_record

    def _get_source_value(self, field_def: Dict, provider_data: Dict[str, Any]) -> Any:
        """
        Get source value from provider data based on field definition.
        """
        if not field_def['source_field']:
            return field_def['default_value']

        source_field = field_def['source_field']
        field_name = field_def['field_name']
        
        mapped_field = self._map_field_name(source_field)
        value = provider_data.get(mapped_field)
        
        if field_name == 'phone_type':
            return field_def.get('default_value', 'OFFICE1')
        
        if (field_def.get('transformation') == 'date_ccyymmdd_required' and 
            (not value or str(value).strip() == '')):
            return None
        
        return value if value is not None else field_def.get('default_value')
    
    def _map_field_name(self, field_name: str) -> str:
        """
        Map provider field names to database field names if needed.
        
        Args:
            field_name: Field name from provider layout
            
        Returns:
            Corresponding field name in provider data
        """
        # Updated field mapping to match actual API response structure
        field_mapping = {
            'provider_id': 'provider_id',
            'provider_group_id': 'provider_group_id',
            'provider_last_name': 'provider_last_name', 
            'provider_first_name': 'provider_first_name',
            'provider_middle_name': 'provider_middle_name',
            'provider_suffix': 'provider_suffix',
            'provider_title': 'provider_title',
            'provider_type': 'provider_type',
            'address_type': 'address_type',
            'address_effective_date': 'address_effective_date',
            'address_end_date': 'address_end_date',
            'street_address1': 'street_address1',
            'street_address2': 'street_address2',
            'city': 'city',
            'county': 'county',
            'state_code': 'state_code',
            'zip_code': 'zip_code',
            'email_address': 'email_address',
            'facility_type': 'facility_type',
            'phone_type': 'phone_type',
            'phone_effective_date': 'phone_effective_date',
            'phone_end_date': 'phone_end_date',
            'phone_country_code': 'phone_country_code',
            'phone_number': 'phone_number',
            'phone_extension': 'phone_extension',
            'specialty_code': 'specialty_code',
            'alt_id_type': 'alt_id_type',  # Keep original case mapping
            'alternative_id': 'TaxID',  # Map to TaxID field from API
            'effective_start_date': 'effective_start_date',
            'effective_end_date': 'effective_end_date'
        }
        
        return field_mapping.get(field_name, field_name)

    def validate_mapped_record(self, provider_record: Dict[int, str]) -> List[str]:
        """
        Validate mapped provider record.
        
        Args:
            provider_record: Dictionary of field numbers to values
            
        Returns:
            List of validation error messages
        """
        errors = []
        
        for field_def in self.field_definitions['standard_fields']:
            field_num = field_def['field_number']
            field_name = field_def['field_name']
            required = field_def['required']
            length = field_def['length']
            valid_values = field_def.get('valid_values', [])
            
            if field_num not in provider_record:
                errors.append(f"Missing field {field_num} ({field_name})")
                continue
            
            value = provider_record[field_num]
            
            # Check length
            if len(value) != length:
                errors.append(f"Field {field_num} ({field_name}) has incorrect length: "
                            f"expected {length}, got {len(value)}")
            
            # Check required fields
            if required == 'R' and (not value or value.strip() == ''):
                errors.append(f"Required field {field_num} ({field_name}) is empty")
            
            # Check valid values if specified
            if valid_values and value.strip():
                if value.strip() not in valid_values:
                    errors.append(f"Field {field_num} ({field_name}) has invalid value: "
                                f"'{value.strip()}', expected one of {valid_values}")
        
        return errors

    def _extract_area_code(self, phone: str, length: int = 3) -> str:
        """Extract area code from phone number with EXACT length."""
        if not phone:
            return self._string_pad('999', length)  # Default per CSV specification
        
        # Remove non-digits
        digits = re.sub(r'[^\d]', '', phone)
        
        if len(digits) >= 10:
            area_code = digits[:3]
        elif len(digits) >= 3:
            area_code = digits[:3]
        else:
            area_code = '999'  # Default per CSV specification
        
        return self._string_pad(area_code, length)
    
    def _extract_phone_number(self, phone: str, length: int = 7) -> str:
        """Extract 7-digit phone number (without area code) with EXACT length."""
        if not phone:
            return self._string_pad('9999999', length)  # Default per CSV specification
        
        # Remove non-digits
        digits = re.sub(r'[^\d]', '', phone)
        
        if len(digits) >= 10:
            phone_num = digits[3:10]  # Skip area code, take next 7 digits
        elif len(digits) >= 7:
            phone_num = digits[:7]
        else:
            phone_num = '9999999'  # Default per CSV specification
        
        return self._string_pad(phone_num, length)
    
    def _extract_zip_5(self, zip_code: str, length: int = 5) -> str:
        """Extract 5-digit zip code with EXACT length."""
        if not zip_code:
            return ' ' * length
        
        # Remove non-digits
        digits = re.sub(r'[^\d]', '', str(zip_code))
        
        if len(digits) >= 5:
            zip_5 = digits[:5]
            return self._string_pad(zip_5, length)
        else:
            return ' ' * length
    
    def _extract_zip_plus4(self, zip_code: str, length: int = 4) -> str:
        """Extract +4 portion of zip code with EXACT length."""
        if not zip_code:
            return ' ' * length
        
        # Remove non-digits  
        digits = re.sub(r'[^\d]', '', str(zip_code))
        
        if len(digits) > 5 and len(digits) >= 9:
            zip_plus4 = digits[5:9]
            return self._string_pad(zip_plus4, length)
        else:
            return ' ' * length

    def get_record_length(self) -> int:
        """Get total record length based on field definitions."""
        if not self.field_definitions['standard_fields']:
            return 0
            
        last_field = max(self.field_definitions['standard_fields'], 
                        key=lambda x: x['end_position'])
        return last_field['end_position']
