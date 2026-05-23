"""
MEA field mapping and transformation module.
Maps enrollment_data fields to MEA file format with appropriate transformations.
"""

import json
import logging
import re
from datetime import datetime, date
from pathlib import Path
from typing import Dict, List, Optional, Any
from app.utils.logging_utils import get_logger
from app.constants import should_use_mea_v2

logger = get_logger(__name__)


class MEAFieldMapper:
    """Maps enrollment data to MEA file format with transformations."""
    
    def __init__(self, config_path: Optional[str] = None, version: Optional[str] = None):
        """
        Initialize mapper with field definitions.
        
        Args:
            config_path: Path to MEA field configuration JSON file
            version: MEA layout version ("1.0" or "2.0"). If None, auto-detects based on date/environment
        """
        # Auto-detect version if not specified
        if version is None:
            version = "2.0" if should_use_mea_v2() else "1.0"
        
        if config_path is None:
            if version == "2.0":
                config_path = Path(__file__).parent.parent / 'config' / 'mea_layout_v2.json'
            else:
                config_path = Path(__file__).parent.parent / 'config' / 'mea_layout.json'
        
        self.config_path = Path(config_path)
        self.version = version
        self.field_definitions = self._load_field_definitions()
        
    def _load_field_definitions(self) -> Dict:
        """Load MEA field definitions from configuration file."""
        try:
            with open(self.config_path, 'r') as f:
                config = json.load(f)
            logger.info(f"Loaded {len(config['standard_fields'])} field definitions for MEA v{self.version}")
            return config
        except Exception as e:
            logger.error(f"Failed to load field definitions from {self.config_path}: {e}")
            raise
    
    def map_enrollment_to_mea(self, enrollment_data: Dict[str, Any]) -> Dict[int, str]:
        """
        Map enrollment data to MEA fields.
        
        Args:
            enrollment_data: Dictionary containing enrollment record data
            
        Returns:
            Dictionary mapping field numbers to formatted values
        """
        # Store current enrollment data for conditional transformations
        self._current_enrollment_data = enrollment_data
        
        mea_record = {}
        
        for field_def in self.field_definitions['standard_fields']:
            field_num = field_def['field_number']
            field_name = field_def['field_name']
            
            try:
                # Get raw value from enrollment data or use default
                raw_value = self._get_source_value(field_def, enrollment_data)
                
                # Apply transformation
                formatted_value = self._apply_transformation(
                    raw_value, 
                    field_def['transformation'], 
                    field_def['length']
                )
                
                mea_record[field_num] = formatted_value
                
            except Exception as e:
                logger.error(f"Error mapping field {field_num} ({field_name}): {e}")
                # Use empty string padded to field length as fallback
                mea_record[field_num] = ' ' * field_def['length']
        
        # Clean up temporary storage
        if hasattr(self, '_current_enrollment_data'):
            delattr(self, '_current_enrollment_data')
        
        return mea_record

    def _get_source_value(self, field_def: Dict, enrollment_data: Dict[str, Any]) -> Any:
        """
        Get source value from enrollment data based on field definition.
        Handles various transformation patterns including fallbacks and concatenation.
        """
        if not field_def['source_field']:
            return field_def['default_value']

        source_fields = [f.strip() for f in field_def['source_field'].split(',')]
        transformation = field_def.get('transformation', '')

        # Handle concatenation transformations
        if transformation == 'concatenate_underscore':
            values = [str(enrollment_data.get(f, '')).strip() for f in source_fields]
            values = [v for v in values if v]
            return '_'.join(values) if values else field_def['default_value']

        # Handle fallback transformations (try fields in order)
        if 'fallback' in transformation or len(source_fields) > 1:
            for field_name in source_fields:
                # Map MEA field names to enrollment_data model field names
                db_field_name = self._map_field_name(field_name)
                value = enrollment_data.get(db_field_name)
                if value is not None and str(value).strip():
                    return value
            return field_def['default_value']
        
        # Single field mapping
        field_name = source_fields[0]
        db_field_name = self._map_field_name(field_name)
        value = enrollment_data.get(db_field_name)
        return value if value is not None else field_def['default_value']
    
    def _map_field_name(self, mea_field_name: str) -> str:
        """
        Map MEA layout field names to enrollment_data model field names.
        
        Args:
            mea_field_name: Field name from MEA layout
            
        Returns:
            Corresponding field name in enrollment_data model
        """
        # Handle cases where MEA field names don't exactly match database field names
        field_mapping = {
            # MEA field name -> enrollment_data field name
            'ssn': 'applicant_ssn',
            'phone_number2': 'applicant_phone',  # fallback
            'phone_number_2_area_code': 'applicant_phone',
            'phone_number_2_country_code': 'applicant_phone',
            'filler': None,  # filler fields have no source
            'agent_writing_number': 'agent_id',  # if this is the mapping you want
            # Add mappings for boolean fields that come as true/false
            'premium_deducted': 'premium_deducted',
            'other_coverage': 'other_coverage',
            'email_opt_in': 'email_opt_in',
            # Handle work status mappings
            'work_status': 'work_status',
            'spouse_work_status': 'spouse_work_status',
        }
        
        # Return mapped field name or original if no mapping exists
        return field_mapping.get(mea_field_name, mea_field_name)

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
        if value is None:
            return ' ' * length
        
        try:
            if transformation == 'string_pad':
                return self._string_pad(str(value), length)
            
            elif transformation == 'string_pad_upper':
                return self._string_pad(str(value).upper(), length)
            
            elif transformation in ['string_pad_upper_fallback', 'string_pad_fallback']:
                return self._string_pad(str(value).upper(), length)
            
            elif transformation == 'zero_pad':
                return self._zero_pad(str(value), length)
            
            elif transformation == 'date_ccyymmdd':
                return self._format_date(value, length)
            
            elif transformation == 'concatenate_underscore':
                return self._string_pad(str(value), length)
            
            elif transformation == 'phone_area_code':
                return self._extract_area_code(str(value), length)
            
            elif transformation == 'phone_number':
                return self._extract_phone_number(str(value), length)
            
            elif transformation in ['zip_code_5', 'zip_code_5_fallback']:
                return self._extract_zip_5(str(value), length)
            
            elif transformation in ['zip_code_plus4', 'zip_code_plus4_fallback']:
                return self._extract_zip_plus4(str(value), length)
            
            elif transformation == 'extract_last_name':
                return self._extract_last_name(str(value), length)
            
            elif transformation == 'extract_first_name':
                return self._extract_first_name(str(value), length)
            
            elif transformation == 'boolean_yn':
                return self._boolean_to_yn(value, length, allow_empty=False)
            
            elif transformation == 'boolean_yn_optional':
                return self._boolean_to_yn(value, length, allow_empty=True)
            
            elif transformation == 'boolean_yn_pad':
                return self._boolean_to_yn_padded(value, length)
            
            elif transformation == 'race_code_to_yn':
                return self._race_code_to_yn(value, length)
            
            elif transformation == 'race_code_to_letter':
                return self._race_code_to_letter(value, length)
            
            elif transformation == 'ethnicity_code_to_letter':
                return self._ethnicity_code_to_letter(value, length)
            
            elif transformation == 'language_code_mapping':
                return self._language_code_mapping(value, length)
            
            # Conditional transformations for guardian fields
            elif transformation == 'extract_last_name_conditional':
                return self._extract_last_name_conditional(value, length)
            
            elif transformation == 'extract_first_name_conditional':
                return self._extract_first_name_conditional(value, length)
            
            elif transformation == 'string_pad_upper_conditional':
                return self._string_pad_upper_conditional(value, length)
            
            elif transformation == 'zip_code_5_conditional':
                return self._zip_code_5_conditional(value, length)
            
            elif transformation == 'zip_code_plus4_conditional':
                return self._zip_code_plus4_conditional(value, length)
            
            elif transformation == 'phone_area_code_conditional':
                return self._phone_area_code_conditional(value, length)
            
            elif transformation == 'phone_number_conditional':
                return self._phone_number_conditional(value, length)
            
            elif transformation == 'string_pad_conditional':
                return self._string_pad_conditional(value, length)
            
            elif transformation == 'guardian_signature_date_conditional':
                return self._guardian_signature_date_conditional(value, length)
            
            elif transformation == 'helped_relationship_code_mapping':
                return self._helped_relationship_code_mapping(value, length)
            
            elif transformation == 'premium_withhold_mapping':
                return self._premium_withhold_mapping(value, length)
            
            elif transformation == 'individual_signature_indicator_conditional':
                return self._individual_signature_indicator_conditional(value, length)
            
            elif transformation == 'individual_signature_date_conditional':
                return self._individual_signature_date_conditional(value, length)
            
            elif transformation == 'source_code_mapping':
                return self._source_code_mapping(value, length)
            
            elif transformation == 'open_enrollment_type_code_mapping':
                return self._open_enrollment_type_code_mapping(value, length)
            
            # NEW V2 TRANSFORMATIONS
            elif transformation == 'sex_code_transformation':
                return self._sex_code_transformation(value, length)
            
            elif transformation == 'oec_conditional_date':
                return self._oec_conditional_date(value, length)
            
            elif transformation == 'oec_conditional_string':
                return self._oec_conditional_string(value, length)
            
            else:
                logger.warning(f"Unknown transformation: {transformation}")
                return self._string_pad(str(value), length)
                
        except Exception as e:
            logger.error(f"Error applying transformation {transformation} to value '{value}': {e}")
            return ' ' * length

    def _source_code_mapping(self, value: Any, length: int) -> str:
        """
        Map source codes to specific values.
        
        Args:
            value: Source code from database (file_type field)
            length: Target field length (usually 10)
            
        Returns:
            Mapped code: CMS/CMS_API/OEC+=TPV, Otherwise=original value
        """
        if not value or str(value).strip() == '':
            # Use default value if blank or NULL
            return self._string_pad('OEC', length)
        
        # Convert to string and normalize
        source_code = str(value).strip().upper()
        
        # Source code mapping: CMS, CMS_API, OEC+ should be mapped to TPV
        source_mapping = {
            'CMS': 'OEC',
            'CMS_API': 'OEC',
            'OEC+': 'TPV'
        }
        
        # Get mapped value or return original value
        mapped_value = source_mapping.get(source_code, source_code)
        
        logger.debug(f"Source code mapping: {source_code} -> {mapped_value}")
        return self._string_pad(mapped_value, length)

    def _helped_relationship_code_mapping(self, value: Any, length: int) -> str:
        """
        Map individual representative relationship numeric codes to text descriptions.
        
        Args:
            value: Numeric relationship code from database (3, 5, 6, 7)
            length: Target field length (usually 10)
            
        Returns:
            Text description: SHIP Couns, Other, Self, or Null
        """
        if not value or str(value).strip() == '':
            # Default to Null if blank or NULL
            return self._string_pad('Null', length)
        
        # Convert to string and normalize
        relationship_code = str(value).strip()
        
        # Map numeric codes to text descriptions:
        # 3 = SHIP Couns, 5 = Other, 6 = Self, 7 = Null
        relationship_mapping = {
            '3': 'SHIP Couns',   # SHIP Counselor
            '5': 'Other',        # Other
            '6': 'Self',         # Self
            '7': 'Null',         # Null/None
            '0': 'Null',         # Treat 0 as Null
        }
        
        # Get mapped value or default to 'Other' for unrecognized codes
        mapped_value = relationship_mapping.get(relationship_code, 'Other')
        
        logger.debug(f"Helped relationship numeric mapping: {relationship_code} -> {mapped_value}")
        return self._string_pad(mapped_value, length)

    def _language_code_mapping(self, value: Any, length: int = 10) -> str:
        """
        Map language values to standard codes with default.
        
        Args:
            value: Language value from database
            length: Target field length (usually 10)
            
        Returns:
            'SPA', 'ENG', or default 'ENG' if blank/null
        """
        if not value or str(value).strip() == '':
            # Default to ENG if blank or NULL
            return self._string_pad('ENG', length)
        
        # Convert to string and normalize
        language_value = str(value).strip().upper()
        
        # Language mapping
        language_mapping = {
            'SPANISH': 'SPA',
            'SPA': 'SPA',
            'ES': 'SPA',
            'ESPANOL': 'SPA',
            'ESPAÑOL': 'SPA',
            'ENGLISH': 'ENG',
            'ENG': 'ENG',
            'EN': 'ENG'
        }
        
        # Get mapped value or default to ENG
        mapped_value = language_mapping.get(language_value, 'ENG')
        
        logger.debug(f"Language mapping: {language_value} -> {mapped_value}")
        return self._string_pad(mapped_value, length)

    def _race_code_to_yn(self, value: Any, length: int = 1) -> str:
        """
        Convert race codes to Y/N format for SEP questions.
        
        Args:
            value: Race code value
            length: Target field length (usually 1)
            
        Returns:
            'Y' if race is specified and not default/unknown, 'N' otherwise
        """
        if not value:
            return self._string_pad('N', length)
        
        # Convert to string and normalize
        race_code = str(value).strip()
        
        # Default/unknown race codes that should return 'N'
        default_codes = {'999', '0', '', 'unknown', 'not specified', 'nr'}
        
        if race_code.lower() in default_codes:
            return self._string_pad('N', length)
        else:
            # Any specific race code returns 'Y'
            return self._string_pad('Y', length)

    def _race_code_to_letter(self, value: Any, length: int = 1) -> str:
        """
        Convert race codes to specific letter values as per mapping.
        
        Args:
            value: Race code value from database
            length: Target field length (usually 1)
            
        Returns:
            Mapped letter value or blank if no mapping exists
        """
        if not value:
            return ' ' * length
        
        # Convert to string and normalize
        race_code = str(value).strip()
        
        # Race code to letter mapping
        race_mapping = {
            '101': 'A',
            '201': 'B', 
            '300': 'C',
            '401': 'D',
            '411': 'E',
            '421': 'F',
            '431': 'G',
            '441': 'H',
            '451': 'I',
            '499': 'J',
            '501': 'K',
            '511': 'L',
            '521': 'M',
            '599': 'N',
            '999': '1'
        }
        
        # Get mapped value or return blank
        mapped_value = race_mapping.get(race_code, '')
        
        logger.debug(f"Race code mapping: {race_code} -> {mapped_value}")
        return self._string_pad(mapped_value, length)

    def _ethnicity_code_to_letter(self, value: Any, length: int = 1) -> str:
        """
        Convert ethnicity codes to specific letter values as per mapping.
        
        Args:
            value: Ethnicity code value from database
            length: Target field length (usually 1)
            
        Returns:
            Mapped letter value or blank if no mapping exists
        """
        if not value:
            return ' ' * length
        
        # Convert to string and normalize
        ethnicity_code = str(value).strip().upper()
        
        # Ethnicity code to letter mapping
        ethnicity_mapping = {
            'NA': 'A',    # Native American
            'PR': 'B',    # Puerto Rican  
            'OTH': 'C',   # Other
            'MX': 'D',    # Mexican
            'CUB': 'E',   # Cuban
            'NR': '1'     # Not Reported
        }
        
        # Get mapped value or return blank
        mapped_value = ethnicity_mapping.get(ethnicity_code, '')
        
        logger.debug(f"Ethnicity code mapping: {ethnicity_code} -> {mapped_value}")
        return self._string_pad(mapped_value, length)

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
    
    def _format_date(self, value: Any, length: int = 8) -> str:
        """Format date to CCYYMMDD format with EXACT length."""
        if not value:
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
                        
                # Try parsing MMDDYYYY format from OEC files
                if len(value) == 8 and value.isdigit():
                    # MMDDYYYY -> CCYYMMDD
                    mm = value[:2]
                    dd = value[2:4]
                    yyyy = value[4:]
                    formatted = f"{yyyy}{mm}{dd}"
                    return self._string_pad(formatted, length)
                        
            elif isinstance(value, (date, datetime)):
                formatted = value.strftime('%Y%m%d')
                return self._string_pad(formatted, length)
                
            logger.warning(f"Could not format date: {value}")
            return ' ' * length
            
        except Exception as e:
            logger.error(f"Error formatting date '{value}': {e}")
            return ' ' * length
    
    def _extract_area_code(self, phone: str, length: int = 3) -> str:
        """Extract area code from phone number with EXACT length."""
        if not phone:
            return self._string_pad('000', length)
        
        # Remove non-digits
        digits = re.sub(r'[^\d]', '', phone)
        
        if len(digits) >= 10:
            area_code = digits[:3]
        elif len(digits) >= 3:
            area_code = digits[:3]
        else:
            area_code = '000'
        
        return self._string_pad(area_code, length)
    
    def _extract_phone_number(self, phone: str, length: int = 7) -> str:
        """Extract 7-digit phone number (without area code) with EXACT length."""
        if not phone:
            return self._string_pad('0000000', length)
        
        # Remove non-digits
        digits = re.sub(r'[^\d]', '', phone)
        
        if len(digits) >= 10:
            phone_num = digits[3:10]  # Skip area code, take next 7 digits
        elif len(digits) >= 7:
            phone_num = digits[:7]
        else:
            phone_num = '0000000'
        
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
    
    def _extract_last_name(self, full_name: str, length: int) -> str:
        """Extract last name from full name string with EXACT length."""
        if not full_name or full_name.strip() == '':
            return ' ' * length
        
        # Split on common delimiters and take the last part as last name
        name_parts = re.split(r'[,\s]+', full_name.strip())
        name_parts = [part.strip() for part in name_parts if part.strip()]
        
        if name_parts:
            last_name = name_parts[-1].upper()
            return self._string_pad(last_name, length)
        else:
            return ' ' * length
    
    def _extract_first_name(self, full_name: str, length: int) -> str:
        """Extract first name from full name string with EXACT length."""
        if not full_name or full_name.strip() == '':
            return ' ' * length
        
        # Split on common delimiters and take the first part as first name
        name_parts = re.split(r'[,\s]+', full_name.strip())
        name_parts = [part.strip() for part in name_parts if part.strip()]
        
        if name_parts:
            first_name = name_parts[0].upper()
            return self._string_pad(first_name, length)
        else:
            return ' ' * length

    def _boolean_to_yn(self, value: Any, length: int = 1, allow_empty: bool = False) -> str:
        """
        Convert various boolean representations to Y/N format.
        
        Args:
            value: Boolean value in various formats
            length: Target field length (usually 1)
            allow_empty: Whether to allow empty string as valid value
            
        Returns:
            'Y', 'N', or '' (if allow_empty=True) padded to exact length
        """
        if value is None or value == '':
            if allow_empty:
                return ' ' * length
            else:
                return self._string_pad('N', length)
        
        # Convert to string and normalize
        str_value = str(value).strip().lower()
        
        # Handle empty string after stripping
        if not str_value:
            if allow_empty:
                return ' ' * length
            else:
                return self._string_pad('N', length)
        
        # Map various boolean representations
        true_values = {'true', 'yes', 'y', '1', 'on', 'enabled', 'active'}
        false_values = {'false', 'no', 'n', '0', 'off', 'disabled', 'inactive'}
        
        if str_value in true_values:
            return self._string_pad('Y', length)
        elif str_value in false_values:
            return self._string_pad('N', length)
        elif str_value == 'y':
            return self._string_pad('Y', length)
        elif str_value == 'n':
            return self._string_pad('N', length)
        else:
            # If value doesn't match known patterns, log warning and default
            logger.warning(f"Unknown boolean value '{value}', defaulting to N")
            return self._string_pad('N', length)
    
    def _boolean_to_yn_padded(self, value: Any, length: int) -> str:
        """
        Convert boolean to Y/N and pad to specified length (for longer fields).
        
        Args:
            value: Boolean value in various formats
            length: Target field length
            
        Returns:
            'Y' or 'N' padded to exact length
        """
        yn_value = self._boolean_to_yn(value, length=1, allow_empty=False)
        yn_char = yn_value.strip() or 'N'
        return self._string_pad(yn_char, length)

    def get_record_length(self) -> int:
        """Get total record length based on field definitions."""
        if not self.field_definitions['standard_fields']:
            return 0
            
        last_field = max(self.field_definitions['standard_fields'], 
                        key=lambda x: x['end_position'])
        return last_field['end_position']
    
    def validate_mapped_record(self, mea_record: Dict[int, str]) -> List[str]:
        """
        Validate mapped MEA record.
        
        Args:
            mea_record: Dictionary of field numbers to values
            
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
            
            if field_num not in mea_record:
                errors.append(f"Missing field {field_num} ({field_name})")
                continue
            
            value = mea_record[field_num]
            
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
            
            # V2 specific validations
            if self.version == "2.0":
                # Gender field validation - no Unknown option allowed in v2
                if field_name == "gender_code" and value.strip() and value.strip() not in ['M', 'F']:
                    errors.append(f"Field {field_num} ({field_name}) invalid for MEA v2: '{value.strip()}' (only M/F allowed)")
        
        return errors

    def _has_authorized_rep(self) -> bool:
        """Check if there's an authorized representative by checking if authorized_rep_name has a value."""
        if not hasattr(self, '_current_enrollment_data'):
            return False
        
        authorized_rep_name = self._current_enrollment_data.get('authorized_rep_name')
        return bool(authorized_rep_name and str(authorized_rep_name).strip())

    def _extract_last_name_conditional(self, value: Any, length: int) -> str:
        """Extract last name only if authorized rep exists."""
        if not self._has_authorized_rep():
            return ' ' * length
        return self._extract_last_name(str(value), length)

    def _extract_first_name_conditional(self, value: Any, length: int) -> str:
        """Extract first name only if authorized rep exists."""
        if not self._has_authorized_rep():
            return ' ' * length
        return self._extract_first_name(str(value), length)

    def _string_pad_upper_conditional(self, value: Any, length: int) -> str:
        """Pad with uppercase only if authorized rep exists."""
        if not self._has_authorized_rep():
            return ' ' * length
        return self._string_pad(str(value).upper(), length)

    def _zip_code_5_conditional(self, value: Any, length: int) -> str:
        """Extract 5-digit zip only if authorized rep exists."""
        if not self._has_authorized_rep():
            return ' ' * length
        return self._extract_zip_5(str(value), length)

    def _zip_code_plus4_conditional(self, value: Any, length: int) -> str:
        """Extract zip+4 only if authorized rep exists."""
        if not self._has_authorized_rep():
            return ' ' * length
        return self._extract_zip_plus4(str(value), length)

    def _phone_area_code_conditional(self, value: Any, length: int) -> str:
        """Extract area code only if authorized rep exists."""
        if not self._has_authorized_rep():
            return ' ' * length
        return self._extract_area_code(str(value), length)

    def _phone_number_conditional(self, value: Any, length: int) -> str:
        """Extract phone number only if authorized rep exists."""
        if not self._has_authorized_rep():
            return ' ' * length
        return self._extract_phone_number(str(value), length)

    def _string_pad_conditional(self, value: Any, length: int) -> str:
        """Pad string only if authorized rep exists."""
        if not self._has_authorized_rep():
            return ' ' * length
        return self._string_pad(str(value), length)

    def _guardian_signature_date_conditional(self, value: Any, length: int) -> str:
        """Set guardian signature date to submit_date if authorized rep exists, otherwise blank."""
        if not self._has_authorized_rep():
            return ' ' * length
        
        # Use submit_date if authorized rep exists
        submit_date = self._current_enrollment_data.get('submit_date')
        if submit_date:
            return self._format_date(submit_date, length)
        else:
            return ' ' * length

    def _premium_withhold_mapping(self, value: Any, length: int) -> str:
        """
        Map premium withhold codes to specific values.
        
        Args:
            value: Premium withhold code from database
            length: Target field length (usually 10)
            
        Returns:
            Mapped code: SSI=S, RRB=R, Otherwise=N
        """
        if not value or str(value).strip() == '':
            # Default to N if blank or NULL
            return self._string_pad('N', length)
        
        # Convert to string and normalize
        withhold_code = str(value).strip().upper()
        
        # Premium withhold mapping: SSI=S, RRB=R, Otherwise=N
        withhold_mapping = {
            'SSI': 'S',
            'RRB': 'R'
        }
        
        # Get mapped value or default to N for all other values
        mapped_value = withhold_mapping.get(withhold_code, 'N')
        
        logger.debug(f"Premium withhold mapping: {withhold_code} -> {mapped_value}")
        return self._string_pad(mapped_value, length)

    def _individual_signature_indicator_conditional(self, value: Any, length: int) -> str:
        """
        Set individual signature indicator based on authorized rep presence.
        
        Args:
            value: authorized_rep_name value
            length: Target field length (usually 1)
            
        Returns:
            'Y' if no authorized rep exists, 'N' if authorized rep exists
        """
        # Check if authorized rep exists (opposite logic from guardian fields)
        if self._has_authorized_rep():
            # Authorized rep exists, so individual did NOT sign
            return self._string_pad('N', length)
        else:
            # No authorized rep, so individual signed
            return self._string_pad('Y', length)

    def _individual_signature_date_conditional(self, value: Any, length: int) -> str:
        """
        Set individual signature date only if no authorized rep exists.
        
        Args:
            value: submit_date value
            length: Target field length (usually 8)
            
        Returns:
            submit_date if no authorized rep exists, blank otherwise
        """
        # Only set signature date if individual signed (no authorized rep)
        if not self._has_authorized_rep():
            # No authorized rep, so individual signed - use submit_date
            submit_date = self._current_enrollment_data.get('submit_date')
            if submit_date:
                return self._format_date(submit_date, length)
            else:
                return ' ' * length
        else:
            # Authorized rep exists, so individual did not sign
            return ' ' * length

    # NEW V2 TRANSFORMATION METHODS

    def _sex_code_transformation(self, value: Any, length: int = 1) -> str:
        """
        Transform gender to sex code for MEA v2 (no Unknown option).
        
        Args:
            value: Gender value from database
            length: Target field length (usually 1)
            
        Returns:
            'M' for male, 'F' for female, blank for invalid/unknown values
        """
        if not value or str(value).strip() == '':
            return ' ' * length
        
        # Convert to string and normalize
        gender_value = str(value).strip().lower()
        
        # Gender to sex code mapping (v2 - no Unknown option)
        sex_mapping = {
            'male': 'M',
            'female': 'F',
            'm': 'M',
            'f': 'F',
            '1': 'M',    # Numeric codes
            '2': 'F',
            'man': 'M',
            'woman': 'F'
        }
        
        # Get mapped value or return blank for unknown values
        mapped_value = sex_mapping.get(gender_value, '')
        
        if not mapped_value:
            logger.warning(f"Unknown gender value '{value}' - MEA v2 does not support Unknown option")
            return ' ' * length
        
        logger.debug(f"Sex code transformation: {gender_value} -> {mapped_value}")
        return self._string_pad(mapped_value, length)

    def _oec_conditional_date(self, value: Any, length: int = 8) -> str:
        """
        Return formatted date only if OEC flag is Y.
        
        Args:
            value: Date value from source field
            length: Target field length (usually 8)
            
        Returns:
            Formatted date if OEC flag = 'Y', blank otherwise
        """
        if not self._has_oec_flag():
            return ' ' * length
        
        # OEC flag is Y, format the date
        return self._format_date(value, length)

    def _oec_conditional_string(self, value: Any, length: int) -> str:
        """
        Return padded string only if OEC flag is Y.
        
        Args:
            value: String value from source field
            length: Target field length
            
        Returns:
            Padded string if OEC flag = 'Y', blank otherwise
        """
        if not self._has_oec_flag():
            return ' ' * length
        
        # OEC flag is Y, pad the string
        return self._string_pad(str(value), length)

    def _has_oec_flag(self) -> bool:
        """
        Check if OEC flag is set to 'Y'.
        
        Returns:
            True if oec_flag field is 'Y', False otherwise
        """
        if not hasattr(self, '_current_enrollment_data'):
            return False
        
        oec_flag = self._current_enrollment_data.get('oec_flag')
        return bool(oec_flag and str(oec_flag).strip().upper() == 'Y')

    def validate_oec_conditional_fields(self, enrollment_data: Dict[str, Any]) -> List[str]:
        """
        Validate OEC conditional fields for MEA v2.
        OEC application date and number are required when OEC flag = Y.
        
        Args:
            enrollment_data: Enrollment record data
            
        Returns:
            List of validation error messages
        """
        errors = []
        
        # Only validate OEC fields for v2
        if self.version != "2.0":
            return errors
        
        oec_flag = enrollment_data.get('oec_flag')
        if oec_flag and str(oec_flag).strip().upper() == 'Y':
            # OEC flag is Y, check required fields
            oec_application_date = enrollment_data.get('oec_application_date')
            oec_application_number = enrollment_data.get('oec_application_number')
            
            if not oec_application_date or str(oec_application_date).strip() == '':
                errors.append("OEC Application Date is required when OEC Flag = Y")
            
            if not oec_application_number or str(oec_application_number).strip() == '':
                errors.append("OEC Application Number is required when OEC Flag = Y")
        
        return errors

    def _open_enrollment_type_code_mapping(self, value: Any, length: int = 10) -> str:
        """
        Map submit_date to open enrollment type code based on date ranges.
        
        Args:
            value: submit_date from database
            length: Target field length (usually 10)
            
        Returns:
            'A' for dates 10/01 - 12/07, 'P' for dates 12/08 - 03/31
        """
        if not value:
            # Default to 'A' if no date provided
            logger.debug("No submit_date provided, defaulting to 'A'")
            return self._string_pad('A', length)
        
        try:
            # Parse the date
            if isinstance(value, str):
                submit_date = datetime.strptime(value, '%Y-%m-%d').date()
            elif isinstance(value, datetime):
                submit_date = value.date()
            elif isinstance(value, date):
                submit_date = value
            else:
                logger.warning(f"Unknown date type for submit_date: {type(value)}")
                return self._string_pad('A', length)
            
            # Extract month and day
            month = submit_date.month
            day = submit_date.day
            
            # Determine enrollment type code based on date range
            # 10/01 - 12/07 -> 'A'
            # 12/08 - 03/31 -> 'P'
            if (month == 10) or (month == 11) or (month == 12 and day <= 7):
                enrollment_type = 'A'
            elif (month == 12 and day >= 8) or (month == 1) or (month == 2) or (month == 3):
                enrollment_type = 'P'
            else:
                # For months 4-9, default to 'A'
                logger.warning(f"submit_date {submit_date} outside typical enrollment periods, defaulting to 'A'")
                enrollment_type = 'A'
            
            logger.debug(f"Open enrollment type code mapping: {submit_date} ({month}/{day}) -> {enrollment_type}")
            return self._string_pad(enrollment_type, length)
            
        except Exception as e:
            logger.error(f"Error parsing submit_date for open_enrollment_type_code: {e}")
            return self._string_pad('A', length)

def create_benefit_plan_name(contract_id: str, plan_id: str) -> str:
    """
    Create benefit plan name by concatenating contract ID and plan ID.
    
    Args:
        contract_id: Contract ID (e.g., 'H8879')
        plan_id: Plan ID (e.g., '001')
        
    Returns:
        Benefit plan name (e.g., 'H8879_001')
    """
    if not contract_id or not plan_id:
        return ''
    
    return f"{contract_id}_{plan_id}"