from datetime import datetime
from typing import Dict, Any, Optional
import logging
import re
import json
import os

class NationsBenefitTransformer:
    """Transformer for Nations Benefit eligibility data"""
    
    def __init__(self, layout_config_path: Optional[str] = None):
        self.logger = logging.getLogger(__name__)
        self.field_mappings = self._load_field_mappings(layout_config_path)
    
    def _load_field_mappings(self, config_path: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        """Load field mappings from layout configuration"""
        if not config_path:
            # Default path relative to this file
            current_dir = os.path.dirname(__file__)
            config_path = os.path.join(current_dir, '..', 'config', 'nations_benefit_layout.json')
        
        try:
            with open(config_path, 'r') as f:
                layout_config = json.load(f)
                field_mappings = layout_config.get('field_mappings', {})
                return field_mappings
        except FileNotFoundError:
            self.logger.error(f"Layout config file not found at: {config_path}")
            self.logger.warning("Using empty field mappings - transformations may fail")
            return {}
        except json.JSONDecodeError as e:
            self.logger.error(f"Invalid JSON in layout config file: {e}")
            self.logger.warning("Using empty field mappings - transformations may fail")
            return {}
        except Exception as e:
            self.logger.error(f"Unexpected error loading field mappings from {config_path}: {e}")
            self.logger.warning("Using empty field mappings - transformations may fail")
            return {}
    
    def _get_source_value(self, field_name: str, member_data: Dict[str, Any]) -> Any:
        """Get value from member_data using field mapping"""
        field_config = self.field_mappings.get(field_name, {})
        source_field = field_config.get('source', field_name.lower())
        default_value = field_config.get('default', '')

        value = member_data.get(source_field)
        if value is None or value == '':
            value = default_value
        return value
    
    def transform(self, member_data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform member data to Nations Benefit format"""
        transformed = {}
        
        # Transform all fields using field mappings
        for field_name in self.field_mappings.keys():
            raw_value = self._get_source_value(field_name, member_data)
            transformed_value = self._transform_field(field_name, raw_value, member_data)
            transformed[field_name] = transformed_value
        
        return transformed
    
    def _transform_field(self, field_name: str, value: Any, member_data: Dict[str, Any]) -> str:
        """Transform individual field based on its type and requirements"""
        field_config = self.field_mappings.get(field_name, {})
        
        # Handle special cases first
        if field_name == 'MemberID':
            return self._get_member_id(member_data)
        elif field_name == 'SubscriberID':
            return self._get_subscriber_id(member_data)
        elif field_name == 'FamilyLinkID':
            return self._get_family_link_id(member_data)
        elif field_name == 'AlternateID':
            return self._get_alternate_id(member_data)
        elif field_name == 'MiddleInitial':
            return self._get_middle_initial(member_data)
        
        # Apply transformations based on field type
        field_format = field_config.get('format', '')
        
        if field_format == 'YYYYMMDD':
            return self._format_date(value)
        elif field_format == '10_digits':
            return self._format_phone(value)
        elif field_name == 'Gender':
            return self._format_gender(value)
        elif field_name in ['SSBCI_IND']:
            return self._format_ssbci_indicator(value)
        elif field_name in ['IsResidentialForeign', 'IsMailingForeign']:
            return self._format_foreign_indicator(value)
        elif field_name.endswith('Name') or field_name in ['FirstName', 'LastName', 'CaregiverName']:
            return self._format_name(value)
        elif 'Address' in field_name:
            return self._format_address(value)
        elif field_name.endswith('City'):
            return self._format_city(value)
        elif field_name.endswith('State'):
            return self._format_state(value)
        elif field_name.endswith('Zipcode'):
            return self._format_zipcode(value)
        elif field_name == 'PCP_NPI':
            return self._format_npi(value)
        elif field_name == 'MemberLanguage':
            return self._format_language(value)
        
        # Default transformation
        return str(value).strip() if value else ''
    
    def _get_member_id(self, data: Dict[str, Any]) -> str:
        """Get or generate member ID"""
        member_id = self._get_source_value('MemberID', data)
        if not member_id:
            member_id = data.get('id', '')
        return str(member_id) if member_id else ''
    
    def _get_subscriber_id(self, data: Dict[str, Any]) -> str:
        """Get subscriber ID, default to member ID if not provided"""
        subscriber_id = self._get_source_value('SubscriberID', data)
        if not subscriber_id:
            member_id = self._get_member_id(data)
            # Remove the last two characters if present (e.g., "01" suffix)
            subscriber_id = member_id[:-2] if len(member_id) > 2 and member_id.endswith('01') else member_id
        return str(subscriber_id)
    
    def _get_family_link_id(self, data: Dict[str, Any]) -> str:
        """Get family link ID, default to subscriber ID"""
        family_link_id = self._get_source_value('FamilyLinkID', data)
        return family_link_id if family_link_id else self._get_subscriber_id(data)
    
    def _get_alternate_id(self, data: Dict[str, Any]) -> str:
        """Get alternate ID, default to subscriber ID"""
        alternate_id = self._get_source_value('AlternateID', data)
        return alternate_id if alternate_id else self._get_subscriber_id(data)
    
    def _get_middle_initial(self, data: Dict[str, Any]) -> str:
        """Get middle initial"""
        middle = self._get_source_value('MiddleInitial', data)
        if not middle:
            # Fallback to middle_initial if middle_name mapping doesn't work
            middle = data.get('middle_initial', '')
        return middle[0].upper() if middle else ''
    
    def _format_gender(self, gender: str) -> str:
        """Format gender to M/F"""
        if not gender:
            return ''
        gender = str(gender).strip().upper()
        if gender.startswith('M'):
            return 'M'
        elif gender.startswith('F'):
            return 'F'
        return ''
    
    def _format_date(self, date_value) -> str:
        """Format date to YYYYMMDD"""
        if not date_value:
            return ''
        
        # If already in YYYYMMDD format, validate it
        if isinstance(date_value, str) and len(date_value) == 8 and date_value.isdigit():
            try:
                year = int(date_value[:4])
                month = int(date_value[4:6])
                day = int(date_value[6:8])
                # Validate the date by trying to create a datetime object
                datetime(year, month, day)
                return date_value
            except (ValueError, TypeError):
                return ''
        
        # Try to parse various date formats
        try:
            if isinstance(date_value, str):
                # Remove common separators
                date_str = re.sub(r'[-/\s]', '', date_value)
                
                if len(date_str) == 8 and date_str.isdigit():
                    # Validate that it's a reasonable date before returning
                    try:
                        year = int(date_str[:4])
                        month = int(date_str[4:6])
                        day = int(date_str[6:8])
                        # Basic validation - check for reasonable ranges
                        if 1900 <= year <= 2100 and 1 <= month <= 12 and 1 <= day <= 31:
                            # Try to create a date to validate it's real
                            datetime(year, month, day)
                            return date_str
                    except (ValueError, TypeError):
                        return ''
                
                # Try parsing with datetime - this will properly validate dates
                for fmt in ['%Y-%m-%d', '%m/%d/%Y', '%Y/%m/%d', '%m-%d-%Y']:
                    try:
                        dt = datetime.strptime(date_value, fmt)
                        return dt.strftime('%Y%m%d')
                    except ValueError:
                        continue
            
            elif hasattr(date_value, 'strftime'):
                return date_value.strftime('%Y%m%d')
        
        except Exception as e:
            self.logger.warning(f"Could not format date '{date_value}': {e}")
        
        return ''
    
    def _format_language(self, language: str) -> str:
        """Format language preference"""
        return str(language).strip().title() if language else 'English'
    
    def _format_phone(self, phone: str) -> str:
        """Format phone number to 10 digits"""
        if not phone:
            return ''
        
        # Remove all non-digit characters
        digits = re.sub(r'\D', '', str(phone))
        
        # Handle different phone number lengths
        if len(digits) == 11 and digits.startswith('1'):
            digits = digits[1:]
        elif len(digits) == 10:
            pass  # Already correct length
        elif len(digits) < 10:
            # Pad with 9s if too short (as seen in sample data)
            digits = digits + '9' * (10 - len(digits))
        else:
            digits = digits[:10]
        
        return digits if len(digits) == 10 else ''
    
    def _format_ssbci_indicator(self, indicator: str) -> str:
        """Format SSBCI indicator"""
        if not indicator:
            return ''
        indicator = str(indicator).strip().upper()
        return 'Y' if indicator in ['Y', 'YES', 'TRUE', '1'] else ''
    
    def _format_address(self, address: str) -> str:
        """Format address field"""
        return str(address).strip().upper() if address else ''
    
    def _format_city(self, city: str) -> str:
        """Format city name"""
        return str(city).strip().upper() if city else ''
    
    def _format_state(self, state: str) -> str:
        """Format state abbreviation"""
        if not state:
            return ''
        state = str(state).strip().upper()
        # Ensure it's a valid 2-character state code
        return state[:2] if len(state) >= 2 else state
    
    def _format_zipcode(self, zipcode: str) -> str:
        """Format ZIP code"""
        if not zipcode:
            return ''
        
        # Remove non-digit characters except hyphens
        zipcode = re.sub(r'[^\d-]', '', str(zipcode))
        
        # Handle ZIP+4 format
        if '-' in zipcode:
            parts = zipcode.split('-')
            if len(parts) == 2 and len(parts[0]) == 5 and len(parts[1]) == 4:
                return parts[0] + parts[1]
        
        # Return first 5 or 9 digits
        digits = re.sub(r'\D', '', zipcode)
        if len(digits) >= 9:
            return digits[:9]
        elif len(digits) >= 5:
            return digits[:5]
        
        return digits
    
    def _format_foreign_indicator(self, indicator: str) -> str:
        """Format foreign address indicator"""
        if not indicator:
            return 'N'
        indicator = str(indicator).strip().upper()
        return 'Y' if indicator in ['Y', 'YES', 'TRUE', '1'] else 'N'
    
    def _format_npi(self, npi: str) -> str:
        """Format NPI number"""
        if not npi:
            return ''
        
        # Remove non-digit characters
        digits = re.sub(r'\D', '', str(npi))
        
        # NPI should be 10 digits
        return digits if len(digits) == 10 else ''
    
    def _format_name(self, name: str) -> str:
        """Format name fields"""
        return str(name).strip().upper() if name else ''
    
    def _get_medicaid_id(self, data: Dict[str, Any]) -> str:
        """Get Medicaid ID"""
        return self._get_source_value('MedicaidID', data)
    
    def _get_medicare_id(self, data: Dict[str, Any]) -> str:
        """Get Medicare ID - generate if not provided"""
        medicare_id = self._get_source_value('MedicareID', data)
        if not medicare_id and data.get('generate_medicare_id', False):
            # Generate a Medicare-like ID (example format)
            import random
            import string
            medicare_id = ''.join(random.choices(string.ascii_uppercase + string.digits, k=11))
        return medicare_id
