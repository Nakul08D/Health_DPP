"""
Data Mapper for Reveleer 837P Professional EDI Template
=======================================================

This module maps database query results to the Reveleer 837P template structure,
ensuring all required fields are properly formatted and organized.

Created: August 2025
Purpose: Map 837P query data to Jinja2 template variables for Reveleer vendor
"""

from datetime import datetime
from typing import Dict, List, Any, Optional
import json


class Reveleer837PMapper:
    """
    Enhanced 837P mapper for Reveleer vendor that implements intelligent usage controls
    based on actual data availability following 837P EDI standards.
    
    This mapper uses a data-driven approach where segments are only marked for 
    inclusion ('R' or 'W') when they contain meaningful data, preventing 
    bad/incomplete/irrelevant segments from entering EDI files.
    
    Usage Codes:
    - 'R': Required/Used - segment has required data and will be included
    - 'W': Situational/Written - segment has optional data and will be included
    - 'N/U': Not Used - segment lacks meaningful data and will be excluded
    """
    """Maps 837P query results to Reveleer template-ready data structure"""
    
    def __init__(self):
        self.mapped_data = {}
    
    def map_query_result(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """
        Maps a single query result row to the 837P template structure with intelligent usage controls
        
        Args:
            row: Dictionary containing query results from 837P query
            
        Returns:
            Dictionary mapped to 837P template structure with usage controls
        """
        # Build the complete mapped structure
        mapped_data = {
            # Header
            'isa': self._build_isa_data(row),
            'gs': self._build_gs_data(row),
            'st': self._build_st_data(row),
            'bht': self._build_bht_data(row),
            
            # Submitter/Receiver
            'hl_1000a': self._build_hl_1000a_data(row),
            'submitter': self._build_submitter_data(row),
            'per_submitter': self._build_submitter_per_data(row),
            'hl_1000b': self._build_hl_1000b_data(row),
            'receiver': self._build_receiver_data(row),
            
            # Billing Provider
            'hl_2000a': self._build_hl_2000a_data(row),
            'prv_2000a': self._build_prv_2000a_data(row),
            'billing_provider': self._build_billing_provider_data(row),
            'pay_to_address': self._build_pay_to_address_data(row),
            'n3_2000a': self._build_billing_address_data(row),
            'n4_2000a': self._build_billing_location_data(row),
            'ref_2000a': self._build_billing_ref_data(row),
            'per_2000a': self._build_billing_per_data(row),
            
            # Subscriber
            'hl_2000b': self._build_hl_2000b_data(row),
            'sbr': self._build_sbr_data(row),
            'subscriber_name': self._build_subscriber_name_data(row),
            'subscriber_address': self._build_subscriber_address_data(row),
            'subscriber_location': self._build_subscriber_location_data(row),
            'subscriber_dmg': self._build_subscriber_dmg_data(row),
            'subscriber_ref': self._build_subscriber_ref_data(row),
            
            # Payer
            'payer_name': self._build_payer_name_data(row),
            'payer_address': self._build_payer_address_data(row),
            'payer_location': self._build_payer_location_data(row),
            'payer_per': self._build_payer_per_data(row),
            'payer_ref': self._build_payer_ref_data(row),
            
            # Patient (conditional - only if different from subscriber)
            'hl_2000c': self._build_patient_hierarchy_data(row),
            'pat': self._build_pat_data(row),
            'patient_name': self._build_patient_name_data(row),
            'patient_address': self._build_patient_address_data(row),
            'patient_location': self._build_patient_location_data(row),
            'patient_dmg': self._build_patient_dmg_data(row),
            'patient_ref': self._build_patient_ref_data(row),
            
            # Claim
            'hl_2300': self._build_hl_2300_data(row),
            'claim': self._build_claim_data(row),
            
            # Service Lines - check both possible field names
            'service_lines': self._parse_service_lines(row.get('service_lines') or row.get('service_lines_json', [])),
            
            # Other Payers (typically not used)
            'other_payer': self._build_other_payer_data(row),
            
            # Original Data Preservation
            'original_data': self._build_original_data(row),
            
            # Control Segments
            'se': self._build_se_data(row),
            'ge': self._build_ge_data(row),
            'iea': self._build_iea_data(row)
        }
        
        # Filter out unused segments
        filtered_data = self._filter_unused_segments(mapped_data)
        
        return filtered_data
    
    def _calculate_total_charge(self, row: Dict[str, Any]) -> float:
        """Calculate total charge amount from service lines or use provided total"""
        # First try to get from service lines (check both field names)
        service_lines_data = row.get('service_lines') or row.get('service_lines_json')
        if service_lines_data:
            try:
                if isinstance(service_lines_data, str):
                    import json
                    service_lines_data = json.loads(service_lines_data)
                
                total = 0
                for line in service_lines_data:
                    price = line.get('billed_price', 0)
                    if price:
                        total += float(price)
                return total
            except (json.JSONDecodeError, ValueError, TypeError):
                pass
        
        # Fall back to provided total amounts - try multiple field names from actual data
        return float(row.get('claim_clm_total_charge_amount', 0) or 
                    row.get('total_charge_amount', 0) or 
                    row.get('total_billed_amount', 0) or 0)

    def _get_usage_value(self, row: Dict[str, Any], usage_key: str, default: str = 'N/U') -> str:
        """Get usage value from row, defaulting to N/U if not provided"""
        return row.get(usage_key, default)
    
    def _has_data(self, *values) -> bool:
        """
        Check if any of the provided values contain actual meaningful data
        Returns True if any value is not None, not empty string, not 0, not 'N/A', and not just whitespace
        """
        for value in values:
            if value is not None and str(value).strip() not in ['', '0', 'N/A', 'NULL', 'null']:
                return True
        return False
    
    def _get_usage_code(self, has_required_data: bool, has_optional_data: bool = False, is_required_segment: bool = False) -> str:
        """
        Determine usage code based on data availability following 837P standards
        
        Args:
            has_required_data: Whether required fields have meaningful data
            has_optional_data: Whether optional fields have meaningful data  
            is_required_segment: Whether this is a mandatory segment per 837P standard
            
        Returns:
            'R' for required/present data, 'W' for situational with data, 'N/U' for not used
        """
        if is_required_segment and has_required_data:
            return 'R'
        elif has_required_data or has_optional_data:
            return 'W'
        else:
            return 'N/U'
    
    # ========== HEADER BUILDERS ==========
    
    def _build_isa_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ISA segment data with intelligent usage control"""
        sender_id = str(row.get('sender_id') or 'SENDER')
        receiver_id = str(row.get('receiver_id') or 'RECEIVER')
        
        # ISA is always required for valid 837P transaction
        has_required_data = self._has_data(sender_id, receiver_id)
        usage = self._get_usage_code(has_required_data, is_required_segment=True)
        
        return {
            'usage': usage,
            'sender_id': sender_id,
            'receiver_id': receiver_id, 
            'date': str(row.get('isa_date') or ''),
            'time': str(row.get('isa_time') or ''),
            'control_number': int(row.get('isa_control_number') or 1),
            'usage_indicator': str(row.get('usage_indicator') or 'P')
        }
    
    def _build_gs_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build GS segment data with intelligent usage control"""
        sender_code = str(row.get('sender_code') or 'SENDER')
        receiver_code = str(row.get('receiver_code') or 'RECEIVER')
        
        # GS is always required for valid 837P transaction
        has_required_data = self._has_data(sender_code, receiver_code)
        usage = self._get_usage_code(has_required_data, is_required_segment=True)
        
        return {
            'usage': usage,
            'sender_code': sender_code,
            'receiver_code': receiver_code,
            'date': str(row.get('gs_date') or ''),
            'time': str(row.get('gs_time') or ''),
            'control_number': int(row.get('gs_control_number') or 1)
        }
    
    def _build_st_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ST segment data with intelligent usage control - ST is always required"""
        control_number = int(row.get('st_control_number') or 1)
        
        # ST is always required for valid 837P transaction
        has_required_data = self._has_data(control_number)
        usage = self._get_usage_code(has_required_data, is_required_segment=True)
        
        return {
            'usage': usage,
            'control_number': control_number
        }
    
    def _build_bht_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build BHT segment data with intelligent usage control - BHT is always required"""
        reference_id = row.get('reference_id', '')
        date = row.get('bht_date', '')
        time = row.get('bht_time', '')
        
        # BHT is always required for valid 837P transaction
        has_required_data = self._has_data(reference_id, date)
        usage = self._get_usage_code(has_required_data, is_required_segment=True)
        
        return {
            'usage': usage,
            'reference_id': reference_id,
            'date': date,
            'time': time
        }
    
    # ========== HIERARCHY BUILDERS ==========
    
    def _build_hl_1000a_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build HL 1000A hierarchy data"""
        return {
            'usage': self._get_usage_value(row, 'hl_1000a_usage', 'R'),
            'id': row.get('hl_1000a_id', 1),
            'parent_id': row.get('hl_1000a_parent_id', ''),
            'level_code': '20',
            'child_code': '1'
        }
    
    def _build_hl_1000b_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build HL 1000B hierarchy data"""
        return {
            'usage': self._get_usage_value(row, 'hl_1000b_usage', 'R'),
            'id': row.get('hl_1000b_id', 2),
            'parent_id': row.get('hl_1000b_parent_id', ''),
            'level_code': '21',
            'child_code': '1'
        }
    
    def _build_hl_2000a_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build HL 2000A hierarchy data"""
        return {
            'usage': self._get_usage_value(row, 'hl_2000a_usage', 'R'),
            'id': row.get('hl_2000a_id', 1),
            'parent_id': row.get('hl_2000a_parent_id', ''),
            'level_code': '20',
            'child_code': '1'
        }
    
    def _build_hl_2000b_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build HL 2000B hierarchy data"""
        return {
            'usage': self._get_usage_value(row, 'hl_2000b_usage', 'R'),
            'id': row.get('hl_2000b_id', 2),
            'parent_id': row.get('hl_2000b_parent_id', 1),
            'level_code': '22',
            'child_code': '0'
        }
    
    def _build_hl_2300_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build HL 2300 hierarchy data"""
        return {
            'usage': self._get_usage_value(row, 'hl_2300_usage', 'R'),
            'id': row.get('hl_2300_id', 3),
            'parent_id': row.get('hl_2300_parent_id', 2),
            'level_code': '23',
            'child_code': '0'
        }
    
    # ========== CONTROL BUILDERS ==========
    
    def _build_se_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build SE segment data with intelligent usage control - SE is always required"""
        segment_count = row.get('se01_segment_count', 1) or 1
        control_number = int(row.get('st_control_number') or 1)
        
        # SE is always required for valid 837P transaction
        has_required_data = self._has_data(segment_count, control_number)
        usage = self._get_usage_code(has_required_data, is_required_segment=True)
        
        return {
            'usage': usage,
            'segment_count': segment_count,
            'control_number': control_number
        }
    
    def _build_ge_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build GE segment data with intelligent usage control - GE is always required"""
        transaction_count = row.get('ge01_transaction_count', 1) or 1
        control_number = int(row.get('gs_control_number') or 1)
        
        # GE is always required for valid 837P transaction
        has_required_data = self._has_data(transaction_count, control_number)
        usage = self._get_usage_code(has_required_data, is_required_segment=True)
        
        return {
            'usage': usage,
            'transaction_count': transaction_count,
            'control_number': control_number
        }
    
    def _build_iea_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build IEA segment data with intelligent usage control - IEA is always required"""
        functional_group_count = row.get('iea01_group_count', 1) or 1
        control_number = int(row.get('isa_control_number') or 1)
        
        # IEA is always required for valid 837P transaction
        has_required_data = self._has_data(functional_group_count, control_number)
        usage = self._get_usage_code(has_required_data, is_required_segment=True)
        
        return {
            'usage': usage,
            'functional_group_count': functional_group_count,
            'control_number': control_number
        }
    
    # ========== CONTACT BUILDERS ==========
    
    def _build_submitter_per_data(self, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build submitter contact data only if available"""
        contact_name = row.get('submitter_contact_name', 'Qualexa Healthcare')
        contact_phone = row.get('submitter_contact_phone', '2199009129')
        if self._has_data(contact_name, contact_phone):
            return {
                'usage': 'R',
                'name': contact_name,
                'phone': contact_phone
            }
        return None
    
    def _get_usage_value(self, row: Dict[str, Any], usage_key: str, default: str = 'N/U') -> str:
        """Get usage value from row, defaulting to N/U if not provided"""
        return row.get(usage_key, default)
    
    def _has_data(self, *values) -> bool:
        """Check if any of the provided values has actual data (not None or empty string)"""
        return any(value is not None and str(value).strip() != '' for value in values)
    
    def _build_submitter_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build submitter data with intelligent usage controls based on data availability"""
        name = self._clean_name_field(row.get('submitter_name'))
        submitter_id = str(row.get('submitter_id') or '')
        address_line1 = str(row.get('submitter_address_line1') or '')
        address_line2 = str(row.get('submitter_address_line2') or '')
        city = str(row.get('submitter_city') or '')
        state = str(row.get('submitter_state') or '')
        postal_code = self._format_postal_code(row.get('submitter_postal_code') or '')
        contact_name = self._clean_name_field(row.get('submitter_contact_name'))
        contact_phone = str(row.get('submitter_contact_phone') or '')
        
        # Determine usage based on actual data availability
        has_nm1_data = self._has_data(name, submitter_id)
        has_address_data = self._has_data(address_line1, city, state, postal_code)
        has_contact_data = self._has_data(contact_name, contact_phone)
        
        return {
            # NM1 is required for submitter (1000A loop)
            'usage_nm1': self._get_usage_code(has_nm1_data, is_required_segment=True),
            # N3/N4 are situational - only if address data is available
            'usage_n3': self._get_usage_code(has_address_data, is_required_segment=False),
            'usage_n4': self._get_usage_code(has_address_data, is_required_segment=False),
            # PER is situational - only if contact data is available
            'usage_per': self._get_usage_code(has_contact_data, is_required_segment=False),
            'name': name,
            'id': submitter_id,
            'address_line1': self._clean_address_field(address_line1),
            'address_line2': self._clean_address_field(address_line2),
            'city': self._clean_address_field(city),
            'state': self._clean_address_field(state),
            'postal_code': postal_code,
            'contact_name': contact_name,
            'contact_phone': contact_phone
        }
    
    def _build_receiver_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build receiver data only if we have actual data"""
        return {
            'usage_nm1': self._get_usage_value(row, 'receiver_usage_nm1', 'R'),
            'usage_n3': 'N/U',  # Address typically not provided for receiver
            'usage_n4': 'N/U',  # Location typically not provided for receiver
            'usage_per': 'N/U',  # Contact typically not provided for receiver
            'name': str(row.get('receiver_name') or ''),
            'id': str(row.get('receiver_id_value') or ''),
            'address_line1': '',
            'address_line2': '',
            'city': '',
            'state': '',
            'postal_code': '',
            'contact_name': '',
            'contact_phone': ''
        }
    
    def _build_prv_2000a_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build PRV 2000A data only if we have specialty code"""
        specialty_code = row.get('prv_2000a_taxonomy_code')
        
        return {
            'usage': self._get_usage_value(row, 'prv_2000a_usage', 'R') if self._has_data(specialty_code) else 'N/U',
            'specialty_code': specialty_code
        }
    
    def _build_billing_provider_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build billing provider data with intelligent usage controls based on 837P requirements"""
        # Use correct field names from actual API data with service facility fallbacks
        name = self._clean_name_field(row.get('billing_provider_name', '') or 
                row.get('billing_provider_org_name', '') or
                row.get('claim_facility_nm1_name', ''))
        npi = self._format_npi(row.get('billing_provider_npi', '') or 
                              row.get('service_facility_npi', ''))
        address_line1 = (row.get('billing_provider_address_line1', '') or 
                        row.get('billing_provider_address_1', '') or
                        row.get('service_facility_address_line1', ''))
        address_line2 = (row.get('billing_provider_address_line2', '') or 
                        row.get('billing_provider_address_2', '') or
                        row.get('service_facility_address_line2', ''))
        city = (row.get('billing_provider_city', '') or
                row.get('service_facility_city', ''))
        state = (row.get('billing_provider_state', '') or
                 row.get('service_facility_state', ''))
        postal_code = self._format_postal_code(row.get('billing_provider_postal_code', '') or 
                                             row.get('billing_provider_zip', '') or
                                             row.get('service_facility_zip_code', ''))
        contact_name = self._clean_name_field(row.get('billing_provider_contact_name', '') or
                       row.get('service_facility_contact_name', ''))
        contact_phone = (row.get('billing_provider_contact_phone', '') or 
                        row.get('billing_provider_phone', '') or
                        row.get('service_facility_phone', ''))
        ref_id = (row.get('billing_provider_ref_id', '') or
                 row.get('billing_provider_federal_tax_id', '') or
                 row.get('billing_provider_tax_id', '') or
                 row.get('service_facility_taxonomy_code', ''))
        
        # Determine usage based on actual data availability and 837P requirements
        has_nm1_data = self._has_data(name, npi)
        has_address_data = self._has_data(address_line1, city, state, postal_code)
        has_contact_data = self._has_data(contact_name, contact_phone)
        has_ref_data = self._has_data(ref_id)
        
        return {
            # NM1 is required for billing provider (2010AA loop)
            'usage_nm1': self._get_usage_code(has_nm1_data, is_required_segment=True),
            # N3 is situational - only if address line is available
            'usage_n3': self._get_usage_code(self._has_data(address_line1), is_required_segment=False),
            # N4 is situational - only if city/state/postal are available
            'usage_n4': self._get_usage_code(has_address_data, is_required_segment=False),
            # PER is situational - only if contact data is available
            'usage_per': self._get_usage_code(has_contact_data, is_required_segment=False),
            # REF is situational - only if reference ID is available
            'usage_ref': self._get_usage_code(has_ref_data, is_required_segment=False),
            'name': name,
            'npi': npi,
            'address_line1': self._clean_address_field(address_line1),
            'address_line2': self._clean_address_field(address_line2),
            'city': self._clean_address_field(city),
            'state': self._clean_address_field(state),
            'postal_code': postal_code,
            'contact_name': contact_name,
            'contact_phone': contact_phone,
            'ref_id': ref_id
        }
    
    def _build_billing_address_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build billing provider address data with service facility fallback"""
        address_data = {
            'usage': self._get_usage_value(row, 'billing_provider_usage_n3', 'N/U'),
            'line1': self._clean_address_field((row.get('billing_provider_address_line1', '') or 
                     row.get('billing_provider_address_1', '') or
                     row.get('service_facility_address_line1', ''))),
            'line2': self._clean_address_field((row.get('billing_provider_address_line2', '') or 
                     row.get('billing_provider_address_2', '') or
                     row.get('service_facility_address_line2', '')))
        }
        
        # Set to R if we have address data
        if self._has_data(address_data['line1']):
            address_data['usage'] = 'R'
            
        return address_data
    
    def _build_billing_location_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build billing provider location data with service facility fallback"""
        location_data = {
            'usage': self._get_usage_value(row, 'billing_provider_usage_n4', 'N/U'),
            'city': self._clean_address_field(row.get('billing_provider_city', '') or
                    row.get('service_facility_city', '')),
            'state': self._clean_address_field(row.get('billing_provider_state', '') or
                     row.get('service_facility_state', '')),
            'postal_code': self._format_postal_code(row.get('billing_provider_postal_code', '') or 
                                                  row.get('billing_provider_zip', '') or
                                                  row.get('service_facility_zip_code', ''))
        }
        
        # Set to R if we have location data
        if self._has_data(location_data['city'], location_data['state']):
            location_data['usage'] = 'R'
            
        return location_data
    
    def _build_billing_ref_data(self, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build billing provider reference data with service facility fallback"""
        ref_id = (row.get('billing_provider_ref_id', '') or
                 row.get('billing_provider_federal_tax_id', '') or
                 row.get('billing_provider_tax_id', '') or
                 row.get('service_facility_taxonomy_code', ''))
        if self._has_data(ref_id):
            return {
                'usage': 'R',
                'qualifier': row.get('billing_ref_qualifier', 'EI'),
                'id': ref_id
            }
        return {'usage': 'N/U', 'qualifier': '', 'id': ''}
    
    def _build_billing_per_data(self, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build billing provider contact data with service facility fallback"""
        contact_name = (row.get('billing_provider_contact_name', '') or
                       row.get('service_facility_contact_name', ''))
        contact_phone = (row.get('billing_provider_contact_phone', '') or 
                        row.get('billing_provider_phone', '') or
                        row.get('service_facility_phone', ''))
        if self._has_data(contact_name, contact_phone):
            return {
                'usage': 'R',
                'name': contact_name,
                'phone': contact_phone,
                'email': row.get('billing_provider_email', '') or row.get('service_facility_email', '')
            }
        return None
    
    def _build_pay_to_address_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build pay-to address data (Loop 2010AB) with intelligent usage controls"""
        # Get pay-to address data from multiple possible field names
        org_name = self._clean_name_field(row.get('billing_provider_pay_to_org_name', '') or 
                                         row.get('pay_to_provider_name', ''))
        first_name = self._clean_name_field(row.get('billing_provider_pay_to_first_name', '') or 
                                           row.get('pay_to_provider_first_name', ''))
        middle_name = self._clean_name_field(row.get('billing_provider_pay_to_middle_name', '') or 
                                            row.get('pay_to_provider_middle_name', ''))
        name_prefix = self._clean_name_field(row.get('billing_provider_pay_to_name_prefix', '') or 
                                            row.get('pay_to_provider_name_prefix', ''))
        name_suffix = self._clean_name_field(row.get('billing_provider_pay_to_name_suffix', '') or 
                                            row.get('pay_to_provider_name_suffix', ''))
        provider_id = row.get('billing_provider_pay_to_provider_id', '') or row.get('pay_to_provider_id', '')
        id_qualifier = row.get('billing_provider_pay_to_id_qualifier', '') or row.get('pay_to_provider_id_qualifier', '')
        
        address_line1 = self._clean_address_field(row.get('billing_provider_pay_to_address_line1', '') or 
                                                 row.get('billing_provider_pay_to_address_1', ''))
        address_line2 = self._clean_address_field(row.get('billing_provider_pay_to_address_line2', '') or 
                                                 row.get('billing_provider_pay_to_address_2', ''))
        city = self._clean_address_field(row.get('billing_provider_pay_to_city', ''))
        state = self._clean_address_field(row.get('billing_provider_pay_to_state', ''))
        postal_code = self._format_postal_code(row.get('billing_provider_pay_to_postal_code', '') or 
                                              row.get('billing_provider_pay_to_zip', ''))
        country_code = row.get('billing_provider_pay_to_country_code')
        
        # Only include this loop if we have address data (the main purpose of pay-to address)
        has_address_data = self._has_data(address_line1, city, state, postal_code)
        
        # If we have address data, then:
        # - NM1 is required (only NM101=87 and NM102=2 are mandatory, rest are N/U)
        # - N3 is situational - required if we have address line
        # - N4 is situational - required if we have city/state/postal
        if has_address_data:
            usage_nm1 = 'R'  # Required when pay-to address loop is used
            usage_n3 = 'R' if self._has_data(address_line1) else 'N/U'
            usage_n4 = 'R' if self._has_data(city, state, postal_code) else 'N/U'
        else:
            # No address data means no pay-to address loop needed
            usage_nm1 = 'N/U'
            usage_n3 = 'N/U'
            usage_n4 = 'N/U'
        
        return {
            # NM1 segment - required when loop is used, only NM101 & NM102 are mandatory
            'usage_nm1': usage_nm1,
            'entity_identifier_code': '87',  # Required: Pay-to Address
            'entity_type_qualifier': '2',    # Required: Non-person entity
            'org_name': org_name,            # N/U per spec but may have data
            'first_name': first_name,        # N/U per spec but may have data  
            'middle_name': middle_name,      # N/U per spec but may have data
            'name_prefix': name_prefix,      # N/U per spec but may have data
            'name_suffix': name_suffix,      # N/U per spec but may have data
            'id_qualifier': id_qualifier,    # N/U per spec but may have data
            'provider_id': provider_id,      # N/U per spec but may have data
            
            # N3 segment - situational, required if address line exists
            'usage_n3': usage_n3,
            'address_line1': address_line1,  # Required if N3 is used
            'address_line2': address_line2,  # Situational
            
            # N4 segment - situational, required if city/state/postal exist
            'usage_n4': usage_n4,
            'city': city,                    # Required if N4 is used
            'state': state,                  # Required if N4 is used
            'postal_code': postal_code,      # Required if N4 is used
            'country_code': country_code     # Situational
        }

    def _build_sbr_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build SBR data - always required"""
        return {
            'usage': self._get_usage_value(row, 'sbr_usage', 'R'),
            'payer_sequence': row.get('sbr_payer_sequence', ''),
            'relationship_code': row.get('sbr_relationship_code', ''),
            'group_number': row.get('sbr_group_number', ''),
            'policy_code': row.get('sbr_policy_code', ''),
            'plan_code': row.get('sbr_plan_code', ''),
            'insurance_type': row.get('sbr_insurance_type', ''),
            'cob_code': row.get('sbr_cob_code', ''),
            'claim_filing_indicator': row.get('sbr_claim_filing_indicator', '')
        }
    
    def _build_subscriber_name_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build subscriber name data with intelligent usage controls based on 837P requirements"""
        last_name = self._clean_name_field(row.get('subscriber_last_name'))
        first_name = self._clean_name_field(row.get('subscriber_first_name'))
        middle_name = self._clean_name_field(row.get('subscriber_middle_name',''))
        
        # If subscriber data is missing, use patient data as fallback (common in 837P)
        if not self._has_data(last_name) and not self._has_data(first_name):
            last_name = self._clean_name_field(row.get('patient_last_name') or row.get('patient_name_last'))
            first_name = self._clean_name_field(row.get('patient_first_name') or row.get('patient_name_first'))
            middle_name = self._clean_name_field(row.get('patient_middle_name') or row.get('patient_name_middle'))
        
        # Get policy number - try multiple field names
        policy_number = row.get('subscriber_policy_number') 
        
        # Determine usage based on data availability - subscriber name is required for 837P (2010BA loop)
        has_required_data = self._has_data(last_name, first_name)
        usage = self._get_usage_code(has_required_data, is_required_segment=True)
        
        return {
            'usage': usage,
            'last': last_name,
            'first': first_name,
            'middle': middle_name,
            'id': str(policy_number or '')
        }
    
    def _build_subscriber_address_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build subscriber address data"""
        address_data = {
            'usage': self._get_usage_value(row, 'subscriber_address_usage', 'R'),
            'line1': self._clean_address_field(row.get('subscriber_address_1', '') or row.get('patient_address_1', '')),
            'line2': self._clean_address_field(row.get('subscriber_address_2', '') or row.get('patient_address_2', ''))
        }
        
        # Update usage based on actual data
        if not self._has_data(address_data['line1']):
            address_data['usage'] = 'N/U'
            
        return address_data
    
    def _build_subscriber_location_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build subscriber location data"""
        location_data = {
            'usage': self._get_usage_value(row, 'subscriber_location_usage', 'R'),
            'city': self._clean_address_field(row.get('subscriber_city', '') or row.get('patient_city', '')),
            'state': self._clean_address_field(row.get('subscriber_state', '') or row.get('patient_state', '')),
            'postal_code': self._format_postal_code(row.get('subscriber_zip', '') or row.get('patient_zip', ''))
        }
        
        # Update usage based on actual data
        if not self._has_data(location_data['city'], location_data['state']):
            location_data['usage'] = 'N/U'
            
        return location_data
    
    def _build_subscriber_dmg_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build subscriber demographics data"""
        dob = row.get('subscriber_dob', '') or row.get('patient_dob', '')
        gender = row.get('subscriber_gender', '') or row.get('patient_gender', '')
        
        dmg_data = {
            'usage': self._get_usage_value(row, 'subscriber_dmg_usage', 'R'),
            'dob': self._format_service_date(dob),  # Format date to YYYYMMDD
            'gender': gender
        }
        
        # Update usage based on actual data
        if not self._has_data(dmg_data['dob'], dmg_data['gender']):
            dmg_data['usage'] = 'N/U'
            
        return dmg_data
    
    def _build_subscriber_ref_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build subscriber reference data"""
        ref_data = {
            'usage': self._get_usage_value(row, 'subscriber_ref_usage', 'R'),
            'qualifier': 'SY',  # Standard qualifier for subscriber
            'id': row.get('subscriber_ref_id')
        }
        
        # Update usage based on actual data
        if not self._has_data(ref_data['id']):
            ref_data['usage'] = 'N/U'
            
        return ref_data
    
    # ========== PAYER BUILDERS ==========
    
    def _build_payer_name_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build payer name data"""
        return {
            'usage_nm1': self._get_usage_value(row, 'payer_name_usage_nm1', 'R'),
            'name': row.get('payer_name', ''),
            'suffix': row.get('payer_name_suffix', ''),
            'id': row.get('payer_name_id', '')
        }
    
    def _build_payer_address_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build payer address data"""
        address_data = {
            'usage_n3': self._get_usage_value(row, 'payer_address_usage_n3', 'N/U'),
            'line1': self._clean_address_field(row.get('payer_address_line1', '') or row.get('payer_address_1', '')),
            'line2': self._clean_address_field(row.get('payer_address_line2', '') or row.get('payer_address_2', ''))
        }
        
        # Keep as N/U unless we actually have address data
        if self._has_data(address_data['line1']):
            address_data['usage_n3'] = 'R'
            
        return address_data
    
    def _build_payer_location_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build payer location data"""
        location_data = {
            'usage_n4': self._get_usage_value(row, 'payer_location_usage_n4', 'N/U'),
            'city': self._clean_address_field(row.get('payer_location_city', '') or row.get('payer_city', '')),
            'state': self._clean_address_field(row.get('payer_location_state', '') or row.get('payer_state', '')),
            'postal_code': self._format_postal_code(row.get('payer_location_postal_code', '') or row.get('payer_zip', ''))
        }
        
        # Keep as N/U unless we actually have location data
        if self._has_data(location_data['city'], location_data['state']):
            location_data['usage_n4'] = 'R'
            
        return location_data
    
    def _build_payer_per_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build payer contact data"""
        per_data = {
            'usage': self._get_usage_value(row, 'payer_per_usage', 'N/U'),
            'name': row.get('payer_per_name', ''),
            'phone': row.get('payer_per_phone', '')
        }
        
        # Keep as N/U unless we actually have contact data
        if self._has_data(per_data['name'], per_data['phone']):
            per_data['usage'] = 'R'
            
        return per_data
    
    def _build_payer_ref_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build payer reference data"""
        ref_data = {
            'usage': self._get_usage_value(row, 'payer_ref_usage', 'N/U'),
            'qualifier': row.get('payer_ref_qualifier', '2U'),
            'id': row.get('payer_ref_id', '')
        }
        
        # Keep as N/U unless we actually have reference data
        if self._has_data(ref_data['qualifier'], ref_data['id']):
            ref_data['usage'] = 'R'
            
        return ref_data
    
    # ========== PATIENT BUILDERS ==========
    
    def _build_patient_hierarchy_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build patient hierarchy data - only if patient differs from subscriber"""
        # Check if patient is different from subscriber
        patient_different = (
            row.get('patient_last_name') != row.get('subscriber_last_name') or
            row.get('patient_first_name') != row.get('subscriber_first_name') or
            row.get('patient_account') != row.get('subscriber_policy_number')
        )
        
        if patient_different and self._has_data(row.get('patient_last_name')):
            return {
                'usage': self._get_usage_value(row, 'hl_2000c_usage', 'R'),
                'id': row.get('hl_2000c_id', 3),
                'parent_id': row.get('hl_2000c_parent_id', 2),
                'level_code': '23',
                'child_code': '0'
            }
        return {'usage': 'N/U', 'id': '', 'parent_id': '', 'level_code': '', 'child_code': ''}
    
    def _build_pat_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build PAT segment data - only if patient differs from subscriber"""
        patient_different = (
            row.get('patient_last_name') != row.get('subscriber_last_name') or
            row.get('patient_first_name') != row.get('subscriber_first_name')
        )
        
        if patient_different and self._has_data(row.get('patient_last_name')):
            return {
                'usage': self._get_usage_value(row, 'pat_usage', 'R'),
                'relationship_code': row.get('pat_relationship_code', '') or row.get('relationship', '19'),
                'patient_location_code': row.get('pat_patient_location_code', ''),
                'employment_status_code': row.get('pat_employment_status_code', ''),
                'student_status_code': row.get('pat_student_status_code', ''),
                'date_time_period_format_qualifier': row.get('pat_date_time_period_format_qualifier', ''),
                'patient_death_date': row.get('pat_patient_death_date', ''),
                'unit_or_basis_for_measurement_code': row.get('pat_unit_or_basis_for_measurement_code', ''),
                'patient_weight': row.get('pat_patient_weight', ''),
                'pregnancy_indicator': row.get('pat_pregnancy_indicator', '')
            }
        return {
            'usage': 'N/U', 
            'relationship_code': '', 
            'patient_location_code': '', 
            'employment_status_code': '', 
            'student_status_code': '',
            'date_time_period_format_qualifier': '',
            'patient_death_date': '',
            'unit_or_basis_for_measurement_code': '',
            'patient_weight': '',
            'pregnancy_indicator': ''
        }
    
    def _build_patient_name_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build patient name data - only if patient differs from subscriber"""
        patient_different = (
            row.get('patient_last_name') != row.get('subscriber_last_name') or
            row.get('patient_first_name') != row.get('subscriber_first_name')
        )
        
        if patient_different and self._has_data(row.get('patient_last_name')):
            # Use patient_account if available, otherwise fall back to subscriber_policy_number
            patient_id = row.get('patient_account', '') or row.get('patient_name_id', '') or row.get('subscriber_policy_number', '')
            return {
                'usage': self._get_usage_value(row, 'patient_name_usage', 'R'),
                'last': self._clean_name_field(row.get('patient_last_name') or row.get('patient_name_last', '') or ''),
                'first': self._clean_name_field(row.get('patient_first_name') or row.get('patient_name_first', '') or ''),
                'middle': self._clean_name_field(row.get('patient_middle_name') or row.get('patient_name_middle')),
                'prefix': self._clean_name_field(row.get('patient_name_prefix') or ''),
                'suffix': self._clean_name_field(row.get('patient_name_suffix') or row.get('patient_suffix', '') or ''),
                'id': str(patient_id or '')
            }
        return {'usage': 'N/U', 'last': '', 'first': '', 'middle': '', 'prefix': '', 'suffix': '', 'id': ''}
    
    def _build_patient_address_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build patient address data - only if patient differs from subscriber and has address"""
        patient_different = (
            row.get('patient_last_name') != row.get('subscriber_last_name') or
            row.get('patient_first_name') != row.get('subscriber_first_name')
        )
        
        if patient_different and self._has_data(row.get('patient_address_1') or row.get('patient_address_line1')):
            return {
                'usage': self._get_usage_value(row, 'patient_address_usage', 'R'),
                'line1': self._clean_address_field(row.get('patient_address_1', '') or row.get('patient_address_line1', '')),
                'line2': self._clean_address_field(row.get('patient_address_2', '') or row.get('patient_address_line2', ''))
            }
        return {'usage': 'N/U', 'line1': '', 'line2': ''}
    
    def _build_patient_location_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build patient location data - only if patient differs from subscriber and has location"""
        patient_different = (
            row.get('patient_last_name') != row.get('subscriber_last_name') or
            row.get('patient_first_name') != row.get('subscriber_first_name')
        )
        
        if patient_different and self._has_data(row.get('patient_city') or row.get('patient_location_city'), row.get('patient_state') or row.get('patient_location_state')):
            return {
                'usage': self._get_usage_value(row, 'patient_location_usage', 'R'),
                'city': self._clean_address_field(row.get('patient_city', '') or row.get('patient_location_city', '')),
                'state': self._clean_address_field(row.get('patient_state', '') or row.get('patient_location_state', '')),
                'postal_code': self._format_postal_code(row.get('patient_zip', '') or row.get('patient_location_postal_code', ''))
            }
        return {'usage': 'N/U', 'city': '', 'state': '', 'postal_code': ''}
    
    def _build_patient_dmg_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build patient demographics data - only if patient differs from subscriber"""
        patient_different = (
            row.get('patient_last_name') != row.get('subscriber_last_name') or
            row.get('patient_first_name') != row.get('subscriber_first_name')
        )
        
        if patient_different and self._has_data(row.get('patient_dob') or row.get('patient_dmg_dob'), row.get('patient_gender') or row.get('patient_dmg_gender')):
            dob = row.get('patient_dob', '') or row.get('patient_dmg_dob', '')
            gender = row.get('patient_gender', '') or row.get('patient_dmg_gender', '')
            
            return {
                'usage': self._get_usage_value(row, 'patient_dmg_usage', 'R'),
                'dob': self._format_service_date(dob),  # Format date to YYYYMMDD
                'gender': gender
            }
        return {'usage': 'N/U', 'dob': '', 'gender': ''}
    
    def _build_patient_ref_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build patient reference data - only if patient differs from subscriber"""
        patient_different = (
            row.get('patient_last_name') != row.get('subscriber_last_name') or
            row.get('patient_first_name') != row.get('subscriber_first_name')
        )
        
        if patient_different and self._has_data(row.get('patient_account') or row.get('patient_ref_id')):
            return {
                'usage': self._get_usage_value(row, 'patient_ref_usage', 'R'),
                'qualifier': row.get('patient_ref_qualifier', 'SY'),
                'id': row.get('patient_account', '') or row.get('patient_ref_id', '')
            }
        return {'usage': 'N/U', 'qualifier': '', 'id': ''}
    
    # ========== CLAIM BUILDERS ==========
    
    def _build_claim_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build comprehensive claim data with all segments"""
        return {
            'clm': self._build_clm_data(row),
            'dtp_from': self._build_claim_dtp_from_data(row),
            'dtp': self._build_claim_dtp_data(row),
            'ref_prior': self._build_claim_ref_prior_data(row),
            'ref': self._build_claim_ref_data(row),
            'amt': self._build_claim_amt_single_data(row),
            'qty': self._build_claim_qty_single_data(row),
            'crc': self._build_claim_crc_single_data(row),
            'pwk': self._build_claim_pwk_data(row),
            'cn1': self._build_claim_cn1_data(row),
            'k3': self._build_claim_k3_data(row),
            'nte': self._build_claim_nte_single_data(row),
            'cr1': self._build_claim_cr1_data(row),
            'cr2': self._build_claim_cr2_data(row),
            'hi': self._build_claim_hi_single_data(row),
            'hcp': self._build_claim_hcp_data(row),
            'render_nm1': self._build_claim_render_nm1_data(row),
            'render_prv': self._build_claim_render_prv_data(row),
            'render_ref': self._build_claim_render_ref_data(row),
            'render_per': self._build_claim_render_per_data(row),
            'facility_nm1': self._build_claim_facility_nm1_data(row),
            'facility_n3': self._build_claim_facility_n3_data(row),
            'facility_n4': self._build_claim_facility_n4_data(row),
            'facility_prv': self._build_claim_facility_prv_data(row),
            'facility_ref': self._build_claim_facility_ref_data(row),
            'facility_per': self._build_claim_facility_per_data(row),
            'srv_nm1': self._build_claim_srv_nm1_data(row),
            'srv_prv': self._build_claim_srv_prv_data(row),
            'srv_ref': self._build_claim_srv_ref_data(row),
            'srv_per': self._build_claim_srv_per_data(row),
            'hi_procedures': self._build_claim_hi_procedures_data(row),
            'hi_occurrence': self._build_claim_hi_occurrence_data(row),
            'hi_value': self._build_claim_hi_value_data(row),
            'hi_condition': self._build_claim_hi_condition_data(row),
            'hi_treatment': self._build_claim_hi_treatment_data(row),
            'services': self._build_claim_services_data(row),
            'sup_nm1': self._build_claim_sup_nm1_data(row),
            'sup_prv': self._build_claim_sup_prv_data(row),
            'sup_ref': self._build_claim_sup_ref_data(row),
            'sup_per': self._build_claim_sup_per_data(row),
            'amb_pickup_nm1': self._build_claim_amb_pickup_nm1_data(row),
            'amb_pickup_n3': self._build_claim_amb_pickup_n3_data(row),
            'amb_pickup_n4': self._build_claim_amb_pickup_n4_data(row),
            'amb_pickup_ref': self._build_claim_amb_pickup_ref_data(row),
            'amb_dropoff_nm1': self._build_claim_amb_dropoff_nm1_data(row),
            'amb_dropoff_n3': self._build_claim_amb_dropoff_n3_data(row),
            'amb_dropoff_n4': self._build_claim_amb_dropoff_n4_data(row),
            'amb_dropoff_ref': self._build_claim_amb_dropoff_ref_data(row),
            'original_data': {
                'claim_number': row.get('claim_number'),
                'total_charge_amount': row.get('total_charge_amount'),
                'place_of_service': row.get('place_of_service'),
                'claim_frequency_code': row.get('claim_frequency_code'),
                'provider_signature_indicator': row.get('provider_signature_indicator'),
                'medicare_assignment_code': row.get('medicare_assignment_code'),
                'benefits_assignment_indicator': row.get('benefits_assignment_indicator'),
                'release_info_code': row.get('release_info_code'),
                'related_causes_code': row.get('related_causes_code'),
                'special_program_code': row.get('special_program_code'),
                'patient_paid_amount': row.get('patient_paid_amount'),
                'service_authorization_exception_code': row.get('service_authorization_exception_code'),
                'delay_reason_code': row.get('delay_reason_code'),
                'claim_note': row.get('claim_note')
            }
        }
    
    def _build_claim_amt_single_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build single claim AMT segment for main amount"""
        patient_paid = row.get('patient_paid_amount') or row.get('claim_amt_amount')
        if self._has_data(patient_paid):
            return {
                'usage': 'R',
                'qualifier': row.get('claim_amt_qualifier', 'F5'),
                'amount': self._format_amount(patient_paid)
            }
        return {
            'usage': 'N/U',
            'qualifier': '',
            'amount': ''
        }
    
    def _build_claim_qty_single_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build single claim QTY segment"""
        units = row.get('claim_qty_units')
        if self._has_data(units):
            return {
                'usage': 'R',
                'qualifier': 'PT',
                'units': units
            }
        return {
            'usage': 'N/U',
            'qualifier': '',
            'units': ''
        }
    
    def _build_claim_crc_single_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build single claim CRC segment"""
        category = row.get('claim_crc_category')
        indicator = row.get('claim_crc_indicator')
        code = row.get('claim_crc_code')
        if self._has_data(category, indicator, code):
            return {
                'usage': 'R',
                'category': category,
                'indicator': indicator,
                'code': code
            }
        return {
            'usage': 'N/U',
            'category': '',
            'indicator': '',
            'code': ''
        }
    
    def _build_claim_hi_single_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build single claim HI segment with diagnoses list using intelligent usage control"""
        # Try multiple possible field names for diagnoses
        diagnoses_data = row.get('claim_hi_diagnoses') or row.get('diagnoses', [])
        
        # Parse diagnoses from JSON if needed
        if isinstance(diagnoses_data, str):
            try:
                diagnoses_data = json.loads(diagnoses_data)
            except json.JSONDecodeError:
                diagnoses_data = []
        
        # Build diagnoses list
        diagnoses = []
        for diag in diagnoses_data:
            if diag and self._has_data(diag.get('code')):
                diagnoses.append({
                    'code': diag['code'],
                    'description': diag.get('description', '')
                })
        
        # HI segment is required if we have diagnosis data (typically required for 837P)
        has_diagnoses = len(diagnoses) > 0
        usage = self._get_usage_code(has_diagnoses, is_required_segment=True)
        
        return {
            'usage': usage,
            'diagnoses': diagnoses
        }
    
    def _build_claim_nte_single_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build single claim NTE segment"""
        claim_note = row.get('claim_note', '') or row.get('claim_nte_text', '')
        if self._has_data(claim_note):
            return {
                'usage': 'R',
                'code': row.get('claim_nte_code', 'ADD'),
                'text': claim_note
            }
        return {
            'usage': 'N/U',
            'code': '',
            'text': ''
        }
    
    def _build_claim_hcp_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim HCP (Claim Pricing/Repricing Information) data with intelligent usage control"""
        # Get HCP segment data from row
        plan_price_amount = row.get('plan_price_amount', 0)
        has_hcp_data = bool(plan_price_amount and float(plan_price_amount) > 0.0)
        return {        
            'usage': 'N/U',
            'repriced_allowed_amount': row.get('plan_price_amount', ''),
            'repriced_saving_amount': row.get('saving_amount', ''),
            'units': row.get('total_units', '')
            }
    
    def _build_claim_render_nm1_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim rendering provider NM1 data"""
        last_name = self._clean_name_field(row.get('claim_render_nm1_last'))
        first_name = self._clean_name_field(row.get('claim_render_nm1_first'))
        npi = row.get('claim_render_nm1_npi')
        
        if self._has_data(last_name, first_name, npi):
            return {
                'usage': 'R',
                'last': last_name,
                'first': first_name,
                'middle': self._clean_name_field(row.get('claim_render_nm1_middle')),
                'prefix': self._clean_name_field(row.get('claim_render_nm1_prefix')),
                'suffix': self._clean_name_field(row.get('claim_render_nm1_suffix')),
                'npi': self._format_npi(npi)
            }
        return {
            'usage': 'N/U',
            'last': '',
            'first': '',
            'middle': '',
            'prefix': '',
            'suffix': '',
            'npi': ''
        }
    
    def _build_claim_render_prv_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim rendering provider PRV data"""
        code = row.get('claim_render_prv_code')
        specialty = row.get('claim_render_prv_taxonomy')
        
        if self._has_data(code, specialty):
            return {
                'usage': 'R',
                'code': code,
                'specialty': specialty
            }
        return {
            'usage': 'N/U',
            'code': '',
            'specialty': ''
        }
    
    def _build_claim_render_ref_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim rendering provider REF data"""
        ref_id = row.get('claim_render_ref_id')
        
        if self._has_data(ref_id):
            return {
                'usage': 'R',
                'qualifier': 'EI',
                'id': ref_id
            }
        return {
            'usage': 'N/U',
            'qualifier': '',
            'id': ''
        }
    
    def _build_claim_render_per_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim rendering provider PER data"""
        name = row.get('claim_render_per_name')
        phone = row.get('claim_render_per_phone')
        
        if self._has_data(name, phone):
            return {
                'usage': 'R',
                'name': name,
                'phone': phone
            }
        return {
            'usage': 'N/U',
            'name': '',
            'phone': ''
        }
    
    def _build_claim_facility_nm1_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim facility NM1 data"""
        name = self._clean_name_field(row.get('claim_facility_nm1_name'))
        npi = row.get('claim_facility_nm1_npi')
        
        if self._has_data(name, npi):
            return {
                'usage': 'R',
                'name': name,
                'npi': self._format_npi(npi)
            }
        return {
            'usage': 'N/U',
            'name': '',
            'npi': ''
        }
    
    def _build_claim_facility_prv_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim facility PRV data"""
        code = row.get('claim_facility_prv_code')
        specialty = row.get('claim_facility_prv_specialty')
        
        if self._has_data(code, specialty):
            return {
                'usage': 'R',
                'code': code,
                'specialty': specialty
            }
        return {
            'usage': 'N/U',
            'code': '',
            'specialty': ''
        }
    
    def _build_claim_facility_ref_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim facility REF data"""
        ref_id = row.get('claim_facility_ref_id') or row.get('service_facility_taxonomy_code')
        
        if self._has_data(ref_id):
            return {
                'usage': 'R',
                'qualifier': 'EI',
                'id': ref_id
            }
        return {
            'usage': 'N/U',
            'qualifier': '',
            'id': ''
        }
    
    def _build_claim_facility_per_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim facility PER data"""
        name = row.get('claim_facility_per_name')
        phone = row.get('claim_facility_per_phone')
        
        if self._has_data(name, phone):
            return {
                'usage': 'R',
                'name': name,
                'phone': phone
            }
        return {
            'usage': 'N/U',
            'name': '',
            'phone': ''
        }
    
    def _build_claim_facility_n3_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim facility N3 address data"""
        address_line1 = row.get('claim_facility_n3_address_line1') or row.get('service_facility_address_line1', '')
        address_line2 = row.get('claim_facility_n3_address_line2') or row.get('service_facility_address_line2', '')
        
        if self._has_data(address_line1):
            return {
                'usage': 'R',
                'address_line1': self._clean_address_field(address_line1),
                'address_line2': self._clean_address_field(address_line2)
            }
        return {
            'usage': 'N/U',
            'address_line1': '',
            'address_line2': ''
        }
    
    def _build_claim_facility_n4_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim facility N4 location data"""
        city = row.get('claim_facility_n4_city') or row.get('service_facility_city', '')
        state = row.get('claim_facility_n4_state') or row.get('service_facility_state', '')
        postal_code = self._format_postal_code(row.get('claim_facility_n4_postal_code') or row.get('service_facility_zip_code', ''))
        country_code = row.get('claim_facility_n4_country_code') or row.get('service_facility_country_code', 'US')
        
        if self._has_data(city, state, postal_code):
            return {
                'usage': 'R',
                'city': self._clean_address_field(city),
                'state': self._clean_address_field(state),
                'postal_code': postal_code,
                'country_code': country_code
            }
        return {
            'usage': 'N/U',
            'city': '',
            'state': '',
            'postal_code': '',
            'country_code': ''
        }
    
    def _build_claim_srv_nm1_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim service facility NM1 data"""
        last_name = self._clean_name_field(row.get('claim_srv_nm1_last'))
        first_name = self._clean_name_field(row.get('claim_srv_nm1_first'))
        npi = row.get('claim_srv_nm1_npi')
        
        if self._has_data(last_name, first_name, npi):
            return {
                'usage': 'R',
                'last': last_name,
                'first': first_name,
                'middle': self._clean_name_field(row.get('claim_srv_nm1_middle')),
                'prefix': self._clean_name_field(row.get('claim_srv_nm1_prefix')),
                'suffix': self._clean_name_field(row.get('claim_srv_nm1_suffix')),
                'npi': self._format_npi(npi)
            }
        return {
            'usage': 'N/U',
            'last': '',
            'first': '',
            'middle': '',
            'prefix': '',
            'suffix': '',
            'npi': ''
        }
    
    def _build_claim_srv_prv_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim service facility PRV data"""
        code = row.get('claim_srv_prv_code')
        specialty = row.get('claim_srv_prv_specialty')
        
        if self._has_data(code, specialty):
            return {
                'usage': 'R',
                'code': code,
                'specialty': specialty
            }
        return {
            'usage': 'N/U',
            'code': '',
            'specialty': ''
        }
    
    def _build_claim_srv_ref_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim service facility REF data"""
        ref_id = row.get('claim_srv_ref_id')
        
        if self._has_data(ref_id):
            return {
                'usage': 'R',
                'qualifier': 'EI',
                'id': ref_id
            }
        return {
            'usage': 'N/U',
            'qualifier': '',
            'id': ''
        }
    
    def _build_claim_srv_per_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim service facility PER data"""
        name = row.get('claim_srv_per_name')
        phone = row.get('claim_srv_per_phone')
        
        if self._has_data(name, phone):
            return {
                'usage': 'R',
                'name': name,
                'phone': phone
            }
        return {
            'usage': 'N/U',
            'name': '',
            'phone': ''
        }
    
    def _build_claim_ref_prior_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim prior authorization reference data"""
        prior_auth = row.get('claim_ref_prior_id', '') or row.get('prior_authorization_number', '')
        if self._has_data(prior_auth):
            return {
                'usage': 'R',
                'qualifier': 'G1',
                'id': prior_auth
            }
        return {
            'usage': 'N/U',
            'qualifier': '',
            'id': ''
        }
    
    def _build_claim_dtp_from_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim DTP from date segment"""
        # Try multiple possible field names for service dates
        service_date_from = (row.get('service_date') )
        service_date_to = (row.get('service_date_thru'))
        
        # Only use this segment if service_date_to is greater than service_date_from
        if ((self._has_data(service_date_from) or 
            self._has_data(service_date_to)) and 
            ((row.get('facility_type_code') == '21') or row.get('inpatient_indicator')=='Y')):
            
            return {
                'usage': 'R',
                'qualifier': '435',
                'date_format': 'D8',
                'date': self._format_service_date(service_date_to) or self._format_service_date(service_date_from)
            }
        
        # No fallback - segment is not used if conditions aren't met
        return {
            'usage': 'N/U',
            'qualifier': '',
            'date_format': '',
            'date': '',
            'from_date': '',
            'to_date': ''
        }
    
    def _build_clm_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build CLM segment data with intelligent usage control - CLM is always required for 837P"""
        # Calculate total charge amount from service lines if available
        total_charge = self._calculate_total_charge(row)
        
        # Get claim number from multiple possible field names
        claim_number = row.get('claim_clm_claim_number')
        
        # CLM is required for any 837P transaction
        has_required_data = self._has_data(claim_number, total_charge)
        usage = self._get_usage_code(has_required_data, is_required_segment=True)
        
        return {
            'usage': usage,
            'claim_number': str(claim_number or ''),
            'total_charge_amount': self._format_amount(total_charge),
            'filing_indicator': row.get('claim_clm_filing_indicator', '') or row.get('filing_indicator', ''),
            'facility_code': row.get('facility_type_code', ''),
            'frequency_code': row.get('claim_clm_frequency_code', '') or row.get('claim_frequency_code', '1'),
            'provider_signature_indicator': row.get('claim_clm_provider_signature_indicator', '') or row.get('provider_signature_indicator', 'Y'),
            'assignment_code': row.get('claim_clm_assignment_code', '') or row.get('medicare_assignment_code', 'A'),
            'benefit_assignment_indicator': row.get('claim_clm_benefit_assignment_indicator', '') or row.get('benefits_assignment_indicator', 'Y'),
            'release_of_info_code': row.get('claim_clm_release_of_info_code', '') or row.get('release_info_code', 'Y'),
            'patient_signature_source': row.get('claim_clm_patient_signature_source', '') or row.get('patient_signature_source', ''),
            'related_causes': row.get('claim_clm_related_causes', '') or row.get('related_causes_code', ''),
            'special_program_indicator': row.get('claim_clm_special_program_indicator', '') or row.get('special_program_code', ''),
            'delay_reason_code': row.get('claim_clm_delay_reason_code', '') or row.get('delay_reason_code', ''),
            'place_of_service': row.get('place_of_service', ''),
            'patient_paid_amount': self._format_amount(row.get('patient_paid_amount', 0)),
            'service_authorization_exception_code': row.get('service_authorization_exception_code', ''),
            'claim_note': row.get('claim_note', '')
        }
    
    def _build_claim_dtp_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim DTP segments for various dates"""
        dtp_segments = []
        
        # Service date
        service_date = row.get('service_date_from')
        service_thru = row.get('service_date_to', service_date)
        if self._has_data(service_date):
            dtp_segments.append({
                'usage': 'R',
                'qualifier': '472',
                'date_format': 'D8' if service_date == service_thru else 'RD8',
                'date': self._format_service_date(service_date) if service_date == service_thru else f"{self._format_service_date(service_date)}-{self._format_service_date(service_thru)}"
            })
        
        # Onset date
        onset_date = row.get('onset_date')
        if self._has_data(onset_date):
            dtp_segments.append({
                'usage': 'R',
                'qualifier': '431',
                'date_format': 'D8',
                'date': self._format_service_date(onset_date)
            })
        
        # Last seen date
        last_seen_date = row.get('last_seen_date')
        if self._has_data(last_seen_date):
            dtp_segments.append({
                'usage': 'R',
                'qualifier': '304',
                'date_format': 'D8',
                'date': self._format_service_date(last_seen_date)
            })
        
        # Acute manifestation date
        acute_date = row.get('acute_manifestation_date')
        if self._has_data(acute_date):
            dtp_segments.append({
                'usage': 'R',
                'qualifier': '453',
                'date_format': 'D8',
                'date': self._format_service_date(acute_date)
            })
        
        # Accident date
        accident_date = row.get('accident_date')
        if self._has_data(accident_date):
            dtp_segments.append({
                'usage': 'R',
                'qualifier': '439',
                'date_format': 'D8',
                'date': self._format_service_date(accident_date)
            })
        
        return dtp_segments if dtp_segments else [{'usage': 'N/U'}]
    
    def _build_claim_pwk_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim PWK (paperwork) data with intelligent usage control"""
        report_type = row.get('claim_pwk_report_type_code', '') or row.get('claim_pwk_report_type', '')
        report_transmission_code = row.get('claim_pwk_transmission_code', '') or row.get('claim_pwk_sbsc_code', '')
        report_copies_needed = row.get('claim_pwk_copies_needed', '')
        entity_identifier = row.get('claim_pwk_entity_identifier', '')
        identification_code_qualifier = row.get('claim_pwk_id_qualifier', '')
        identification_code = row.get('claim_pwk_id_code', '') or row.get('claim_pwk_control_number', '')
        
        # PWK is situational - only use when we have meaningful paperwork data
        has_pwk_data = self._has_data(report_type, report_transmission_code, identification_code)
        usage = self._get_usage_code(has_pwk_data, is_required_segment=False)
        
        return {
            'usage': usage,
            'report_type': report_type,
            'report_transmission_code': report_transmission_code,
            'report_copies_needed': report_copies_needed,
            'entity_identifier': entity_identifier,
            'identification_code_qualifier': identification_code_qualifier,
            'identification_code': identification_code
        }
    
    def _build_claim_cn1_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim CN1 (contract information) data"""
        cn1_data = {
            'usage': self._get_usage_value(row, 'claim_cn1_usage', 'N/U'),
            'contract_type_code': row.get('claim_cn1_contract_type', ''),
            'contract_amount': self._format_amount(row.get('claim_cn1_contract_amount', 0)),
            'contract_percent': row.get('claim_cn1_contract_percent', ''),
            'contract_code': row.get('claim_cn1_contract_code', ''),
            'terms_discount_percent': row.get('claim_cn1_terms_discount', ''),
            'contract_version_identifier': row.get('claim_cn1_version_id', '')
        }
        
        # Set to R if we have contract type
        if self._has_data(cn1_data['contract_type_code']):
            cn1_data['usage'] = 'R'
            
        return cn1_data
    
    def _build_claim_ref_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim REF segments for various reference numbers"""
        ref_segments = []
        
        # Prior authorization number
        prior_auth = row.get('prior_authorization_number')
        if self._has_data(prior_auth):
            ref_segments.append({
                'usage': 'R',
                'qualifier': 'G1',
                'id': prior_auth
            })
        
        # Referral number
        referral_number = row.get('referral_number')
        if self._has_data(referral_number):
            ref_segments.append({
                'usage': 'R',
                'qualifier': '9F',
                'id': referral_number
            })
        
        # Original reference number
        original_ref = row.get('original_reference_number')
        if self._has_data(original_ref):
            ref_segments.append({
                'usage': 'R',
                'qualifier': 'F8',
                'id': original_ref
            })
        
        # Medicare cross-over identifier
        medicare_crossover = row.get('medicare_crossover_id')
        if self._has_data(medicare_crossover):
            ref_segments.append({
                'usage': 'R',
                'qualifier': 'H9',
                'id': medicare_crossover
            })
        
        # Mammography certification number
        mammography_cert = row.get('mammography_cert_number')
        if self._has_data(mammography_cert):
            ref_segments.append({
                'usage': 'R',
                'qualifier': 'EW',
                'id': mammography_cert
            })
        
        # Clinical laboratory improvement amendment number
        clia_number = row.get('clia_number')
        if self._has_data(clia_number):
            ref_segments.append({
                'usage': 'R',
                'qualifier': 'X4',
                'id': clia_number
            })
        
        # Repriced claim number
        repriced_claim = row.get('repriced_claim_number')
        if self._has_data(repriced_claim):
            ref_segments.append({
                'usage': 'R',
                'qualifier': '9A',
                'id': repriced_claim
            })
        
        # Adjusted repriced claim number
        adjusted_repriced = row.get('adjusted_repriced_claim_number')
        if self._has_data(adjusted_repriced):
            ref_segments.append({
                'usage': 'R',
                'qualifier': '9C',
                'id': adjusted_repriced
            })
        
        return ref_segments if ref_segments else [{'usage': 'N/U'}]
    
    def _build_claim_k3_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim K3 segments for file information"""
        k3_segments = []
        
        # File information
        file_info = row.get('claim_file_information')
        if self._has_data(file_info):
            if isinstance(file_info, list):
                for info in file_info:
                    if self._has_data(info):
                        k3_segments.append({
                            'usage': 'R',
                            'fixed_format_information': info
                        })
            else:
                k3_segments.append({
                    'usage': 'R',
                    'fixed_format_information': file_info
                })
        
        return k3_segments if k3_segments else [{'usage': 'N/U'}]
    
    def _build_claim_nte_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim NTE segments for notes"""
        nte_segments = []
        
        # Claim note
        claim_note = row.get('claim_note')
        if self._has_data(claim_note):
            nte_segments.append({
                'usage': 'R',
                'note_reference_code': 'ADD',
                'description': claim_note
            })
        
        # Third party organization notes
        third_party_note = row.get('third_party_organization_note')
        if self._has_data(third_party_note):
            nte_segments.append({
                'usage': 'R',
                'note_reference_code': 'TPO',
                'description': third_party_note
            })
        
        return nte_segments if nte_segments else [{'usage': 'N/U'}]
    
    def _build_claim_cr1_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim CR1 (ambulance transport information) data"""
        cr1_data = {
            'usage': self._get_usage_value(row, 'claim_cr1_usage', 'N/U'),
            'unit_basis_measurement_code': row.get('claim_cr1_unit_basis', ''),
            'weight': row.get('claim_cr1_weight', ''),
            'ambulance_transport_code': row.get('claim_cr1_transport_code', ''),
            'ambulance_transport_reason_code': row.get('claim_cr1_transport_reason', ''),
            'unit_basis_measurement_code_distance': row.get('claim_cr1_distance_unit', ''),
            'transport_distance': row.get('claim_cr1_transport_distance', ''),
            'address_information': row.get('claim_cr1_address_info', ''),
            'address_information_2': row.get('claim_cr1_address_info_2', '')
        }
        
        # Set to R if we have transport code
        if self._has_data(cr1_data['ambulance_transport_code']):
            cr1_data['usage'] = 'R'
            
        return cr1_data
    
    def _build_claim_cr2_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build claim CR2 (spinal manipulation service information) data"""
        cr2_data = {
            'usage': self._get_usage_value(row, 'claim_cr2_usage', 'N/U'),
            'count': row.get('claim_cr2_count', ''),
            'quantity': row.get('claim_cr2_quantity', ''),
            'subluxation_level_code': row.get('claim_cr2_subluxation_level', ''),
            'subluxation_level_code_2': row.get('claim_cr2_subluxation_level_2', ''),
            'unit_basis_measurement_code': row.get('claim_cr2_unit_basis', ''),
            'quantity_2': row.get('claim_cr2_quantity_2', ''),
            'quantity_3': row.get('claim_cr2_quantity_3', ''),
            'nature_of_condition_code': row.get('claim_cr2_nature_condition', ''),
            'yes_no_condition_response_code': row.get('claim_cr2_yes_no_response', '')
        }
        
        # Set to R if we have count
        if self._has_data(cr2_data['count']):
            cr2_data['usage'] = 'R'
            
        return cr2_data
    
    def _build_claim_hi_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim HI segments for diagnosis codes"""
        diagnoses_data = row.get('diagnoses', [])
        if not diagnoses_data:
            return [{'usage': 'N/U'}]
        
        hi_segments = []
        diagnosis_segment = {
            'usage': 'R',
            'code_list_qualifier_code': 'ABK',
            'industry_code_1': '',
            'industry_code_2': '',
            'industry_code_3': '',
            'industry_code_4': '',
            'industry_code_5': '',
            'industry_code_6': '',
            'industry_code_7': '',
            'industry_code_8': '',
            'industry_code_9': '',
            'industry_code_10': '',
            'industry_code_11': '',
            'industry_code_12': ''
        }
        
        # Parse diagnoses from JSON if needed
        if isinstance(diagnoses_data, str):
            try:
                diagnoses_data = json.loads(diagnoses_data)
            except json.JSONDecodeError:
                diagnoses_data = []
        
        # Add up to 12 diagnosis codes
        for i, diag in enumerate(diagnoses_data[:12], 1):
            if diag and diag.get('code'):
                diagnosis_segment[f'industry_code_{i}'] = diag['code']
        
        if any(diagnosis_segment[f'industry_code_{i}'] for i in range(1, 13)):
            hi_segments.append(diagnosis_segment)
        
        return hi_segments if hi_segments else [{'usage': 'N/U'}]
    
    def _build_claim_hi_procedures_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim HI segments for procedure codes"""
        procedures_data = row.get('procedures', [])
        if not procedures_data:
            return [{'usage': 'N/U'}]
        
        hi_segments = []
        
        # Parse procedures from JSON if needed
        if isinstance(procedures_data, str):
            try:
                procedures_data = json.loads(procedures_data)
            except json.JSONDecodeError:
                procedures_data = []
        
        for proc in procedures_data:
            if proc and proc.get('code'):
                hi_segments.append({
                    'usage': 'R',
                    'code_list_qualifier_code': 'BBR',
                    'industry_code_1': proc['code'],
                    'date_time_period_format_qualifier': 'D8',
                    'date_time_period': self._format_service_date(proc.get('date', ''))
                })
        
        return hi_segments if hi_segments else [{'usage': 'N/U'}]
    
    def _build_claim_hi_occurrence_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim HI segments for occurrence codes"""
        occurrence_data = row.get('occurrence_codes', [])
        if not occurrence_data:
            return [{'usage': 'N/U'}]
        
        hi_segments = []
        
        # Parse occurrence codes from JSON if needed
        if isinstance(occurrence_data, str):
            try:
                occurrence_data = json.loads(occurrence_data)
            except json.JSONDecodeError:
                occurrence_data = []
        
        for occ in occurrence_data:
            if occ and occ.get('code'):
                hi_segments.append({
                    'usage': 'R',
                    'code_list_qualifier_code': 'BH',
                    'industry_code_1': occ['code'],
                    'date_time_period_format_qualifier': 'D8',
                    'date_time_period': self._format_service_date(occ.get('date', ''))
                })
        
        return hi_segments if hi_segments else [{'usage': 'N/U'}]
    
    def _build_claim_hi_value_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim HI segments for value codes"""
        value_data = row.get('value_codes', [])
        if not value_data:
            return [{'usage': 'N/U'}]
        
        hi_segments = []
        
        # Parse value codes from JSON if needed
        if isinstance(value_data, str):
            try:
                value_data = json.loads(value_data)
            except json.JSONDecodeError:
                value_data = []
        
        for val in value_data:
            if val and val.get('code'):
                hi_segments.append({
                    'usage': 'R',
                    'code_list_qualifier_code': 'BE',
                    'industry_code_1': val['code'],
                    'monetary_amount': self._format_amount(val.get('amount', 0))
                })
        
        return hi_segments if hi_segments else [{'usage': 'N/U'}]
    
    def _build_claim_hi_condition_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim HI segments for condition codes"""
        condition_data = row.get('condition_codes', [])
        if not condition_data:
            return [{'usage': 'N/U'}]
        
        hi_segments = []
        condition_segment = {
            'usage': 'R',
            'code_list_qualifier_code': 'BG',
            'industry_code_1': '',
            'industry_code_2': '',
            'industry_code_3': '',
            'industry_code_4': '',
            'industry_code_5': '',
            'industry_code_6': '',
            'industry_code_7': '',
            'industry_code_8': '',
            'industry_code_9': '',
            'industry_code_10': '',
            'industry_code_11': ''
        }
        
        # Parse condition codes from JSON if needed
        if isinstance(condition_data, str):
            try:
                condition_data = json.loads(condition_data)
            except json.JSONDecodeError:
                condition_data = []
        
        # Add up to 11 condition codes
        for i, cond in enumerate(condition_data[:11], 1):
            if cond and cond.get('code'):
                condition_segment[f'industry_code_{i}'] = cond['code']
        
        if any(condition_segment[f'industry_code_{i}'] for i in range(1, 12)):
            hi_segments.append(condition_segment)
        
        return hi_segments if hi_segments else [{'usage': 'N/U'}]
    
    def _build_claim_hi_treatment_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim HI segments for treatment codes"""
        treatment_data = row.get('treatment_codes', [])
        if not treatment_data:
            return [{'usage': 'N/U'}]
        
        hi_segments = []
        
        # Parse treatment codes from JSON if needed
        if isinstance(treatment_data, str):
            try:
                treatment_data = json.loads(treatment_data)
            except json.JSONDecodeError:
                treatment_data = []
        
        for treat in treatment_data:
            if treat and treat.get('code'):
                hi_segments.append({
                    'usage': 'R',
                    'code_list_qualifier_code': 'BO',
                    'industry_code_1': treat['code']
                })
        
        return hi_segments if hi_segments else [{'usage': 'N/U'}]
    
    def _build_claim_services_data(self, row: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build claim services/service lines data for Loop 2400"""
        # Check if we have service_lines data (try both field names)
        service_lines_data = row.get('service_lines') or row.get('service_lines_json')
        
        if service_lines_data:
            # Parse service lines if available
            return self._parse_service_lines(service_lines_data)
        
        # Otherwise create a single default service line
        service_line = {
            'lx': {
                'usage': 'R',
                'assigned_number': '1'
            },
            'sv1': {
                'usage': 'R',
                'procedure_code': '99213',  # Default procedure code
                'procedure_modifier': '',
                'charge_amount': self._format_amount(row.get('claim_clm_total_charge_amount', 0)),
                'unit_count': '1',
                'facility_code': '',
                'service_type_code': '',
                'diagnosis_pointer': '1'
            },
            'ref': {
                'usage': 'N/U',
                'id': ''
            },
            'dtp': {
                'usage': 'N/U',
                'date_format': 'D8',
                'date': ''
            },
            'svd': {
                'usage': 'N/U',
                'paid_amount': '',
                'submitted_charge': '',
                'procedure_code': '',
                'unit_count': ''
            },
            'dtp_check': {
                'usage': 'N/U',
                'date': ''
            },
            'cas': {
                'usage': 'N/U',
                'group_code': '',
                'reason_code': '',
                'amount': ''
            },
            'amt': {
                'usage': 'N/U',
                'qualifier': '',
                'amount': ''
            },
            'crc': {
                'usage': 'N/U',
                'category': '',
                'indicator': '',
                'code': ''
            }
        }
        
        return [service_line]
    
    def _build_claim_sup_nm1_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build supervising provider name data"""
        return {
            'usage': 'N/U',
            'last': '',
            'first': '',
            'middle': '',
            'prefix': '',
            'suffix': '',
            'npi': ''
        }
    
    def _build_claim_sup_prv_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build supervising provider PRV data"""
        return {
            'usage': 'N/U',
            'code': '',
            'specialty': ''
        }
    
    def _build_claim_sup_ref_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build supervising provider reference data"""
        return {
            'usage': 'N/U',
            'id': ''
        }
    
    def _build_claim_sup_per_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build supervising provider contact data"""
        return {
            'usage': 'N/U',
            'name': '',
            'phone': ''
        }
    
    def _build_claim_amb_pickup_nm1_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ambulance pickup location NM1 data - per TR3 spec NM103-NM109 are N/U"""
        # Check if we have pickup address data (name is N/U per spec)
        has_pickup_address = self._has_data(
            row.get('amb_pickup_address_1') or row.get('ambulance_pickup_address_line1'),
            row.get('amb_pickup_city') or row.get('ambulance_pickup_city')
        )
        
        # Only include this loop if we have actual address data
        usage = self._get_usage_code(has_pickup_address, is_required_segment=False)
        
        return {
            'usage': usage
            # Per TR3 spec: NM103-NM109 are ALL N/U for ambulance pickup location
            # Only NM101='PW' and NM102='2' are used in template
        }
    
    def _build_claim_amb_pickup_n3_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ambulance pickup address data with intelligent usage control"""
        address_line1 = self._clean_address_field(row.get('amb_pickup_address_1', '') or 
                                                  row.get('ambulance_pickup_address_line1', ''))
        address_line2 = self._clean_address_field(row.get('amb_pickup_address_2', '') or 
                                                  row.get('ambulance_pickup_address_line2', ''))
        
        # N3 is required if we have pickup location
        has_address = self._has_data(address_line1)
        usage = self._get_usage_code(has_address, is_required_segment=False)
        
        return {
            'usage': usage,
            'address_line1': address_line1,
            'address_line2': address_line2
        }
    
    def _build_claim_amb_pickup_n4_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ambulance pickup location data with intelligent usage control"""
        city = self._clean_address_field(row.get('amb_pickup_city', '') or 
                                         row.get('ambulance_pickup_city', ''))
        state = self._clean_address_field(row.get('amb_pickup_state', '') or 
                                          row.get('ambulance_pickup_state', ''))
        postal_code = self._format_postal_code(row.get('amb_pickup_zip', '') or 
                                              row.get('ambulance_pickup_postal_code', ''))
        
        # N4 is required if we have pickup location
        has_location = self._has_data(city, state, postal_code)
        usage = self._get_usage_code(has_location, is_required_segment=False)
        
        return {
            'usage': usage,
            'city': city,
            'state': state,
            'postal_code': postal_code
        }
    
    def _build_claim_amb_pickup_ref_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ambulance pickup reference data - typically not used"""
        ref_id = row.get('amb_pickup_ref_id', '') or row.get('ambulance_pickup_reference_id', '')
        
        has_ref = self._has_data(ref_id)
        usage = self._get_usage_code(has_ref, is_required_segment=False)
        
        return {
            'usage': usage,
            'qualifier': 'LU',  # Location Number
            'id': ref_id
        }

    def _build_claim_amb_dropoff_nm1_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ambulance dropoff location NM1 data - per TR3 spec NM103-NM109 are N/U"""
        # Check if we have dropoff address data (name is N/U per spec)
        has_dropoff_address = self._has_data(
            row.get('amb_dropoff_address_1') or row.get('ambulance_dropoff_address_line1'),
            row.get('amb_dropoff_city') or row.get('ambulance_dropoff_city')
        )
        
        # Only include this loop if we have actual address data
        usage = self._get_usage_code(has_dropoff_address, is_required_segment=False)
        
        return {
            'usage': usage,
            'name': row.get('amb_dropoff_name', '') 
            # Per TR3 spec: NM103-NM109 are ALL N/U for ambulance dropoff location
            # Only NM101='45' and NM102='2' are used in template
        }
    
    def _build_claim_amb_dropoff_n3_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ambulance dropoff address data with intelligent usage control"""
        address_line1 = self._clean_address_field(row.get('amb_dropoff_address_1', '') or 
                                                  row.get('ambulance_dropoff_address_line1', ''))
        address_line2 = self._clean_address_field(row.get('amb_dropoff_address_2', '') or 
                                                  row.get('ambulance_dropoff_address_line2', ''))
        
        # N3 is required if we have dropoff location
        has_address = self._has_data(address_line1)
        usage = self._get_usage_code(has_address, is_required_segment=False)
        
        return {
            'usage': usage,
            'address_line1': address_line1,
            'address_line2': address_line2
        }
    
    def _build_claim_amb_dropoff_n4_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ambulance dropoff location data with intelligent usage control"""
        city = self._clean_address_field(row.get('amb_dropoff_city', '') or 
                                         row.get('ambulance_dropoff_city', ''))
        state = self._clean_address_field(row.get('amb_dropoff_state', '') or 
                                          row.get('ambulance_dropoff_state', ''))
        postal_code = self._format_postal_code(row.get('amb_dropoff_zip', '') or 
                                              row.get('ambulance_dropoff_postal_code', ''))
        
        # N4 is required if we have dropoff location
        has_location = self._has_data(city, state, postal_code)
        usage = self._get_usage_code(has_location, is_required_segment=False)
        
        return {
            'usage': usage,
            'city': city,
            'state': state,
            'postal_code': postal_code
        }
    
    def _build_claim_amb_dropoff_ref_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build ambulance dropoff reference data - typically not used"""
        ref_id = row.get('amb_dropoff_ref_id', '') or row.get('ambulance_dropoff_reference_id', '')
        
        has_ref = self._has_data(ref_id)
        usage = self._get_usage_code(has_ref, is_required_segment=False)
        
        return {
            'usage': usage,
            'qualifier': 'LU',  # Location Number
            'id': ref_id
        }
    
    
    def _build_other_payer_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build other payer data - typically not used in 837P"""
        return {
            'usage': 'N/U',
            'sbr': {
                'usage': 'R',
                'payer_sequence': 'P',
                'relationship': '18',
                'group_number': '',
                'policy_code': '',
                'plan_code': '',
                'insurance_type': '',
                'cob_code': '16'
            },
            'pat': {
                'usage': 'N/U',
                'relationship': '',
                'filing_indicator': ''
            },
            'ref': {
                'usage': 'N/U',
                'qualifier': '',
                'id': ''
            },
            'dtp': {
                'usage': 'N/U',
                'date_format': '',
                'date': ''
            },
            'amt': {
                'usage': 'W',
                'qualifier': 'D',
                'amount': row.get('paid_amount')
            },
            'oi': {
                'usage': 'W',
                'benefit_assignment_certification': '',
                'patient_signature_source': '',
                'provider_agreement': 'Y',
                'release_of_information': ''
            },
            'cas': {
                'usage': 'N/U',
                'group_code': '',
                'reason_code': '',
                'amount': ''
            },
            'subscriber_nm1': {
                'usage': 'R',
                'last': self._clean_name_field(row.get('subscriber_last_name', '')),
                'first': self._clean_name_field(row.get('subscriber_first_name', '')),
                'middle': self._clean_name_field(row.get('subscriber_middle_name', '')),
                'id': row.get('secondary_subscriber_id')
            },
            'subscriber_n3': {
                'usage': 'N/U',
                'address_line1': '',
                'address_line2': ''
            },
            'subscriber_n4': {
                'usage': 'N/U',
                'city': '',
                'state': '',
                'postal_code': ''
            },
            'payer_nm1': {
                'usage': 'W',
                'name': 'Healthy Mississippi, Inc.',
                'id': 'H8879'
            },
            'payer_n3': {
                'usage': 'W',
                'address_line1': self._clean_address_field('10996 Four Seasons Place'),
                'address_line2': self._clean_address_field('Ste 100C')
            },
            'payer_n4': {
                'usage': 'W',
                'city': self._clean_address_field('Crown Point'),
                'state': self._clean_address_field('IN'),
                'postal_code': self._format_postal_code('46307')
            },
            'payer_ref': {
                'usage': 'W',
                'qualifier': 'T4',
                'id': 'Y'
            },
            'payer_name': '',
            'payer_id': '',
            'payer_responsibility_sequence': '',
            'coordination_of_benefits_payer_paid_amount': '',
            'coordination_of_benefits_total_non_covered_amount': '',
            'coordination_of_benefits_remaining_patient_liability': ''
        }
    
    def _build_original_data(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """Build original data preservation section"""
        return {
            'raw_query_row': dict(row),
            'processing_timestamp': datetime.now().isoformat(),
            'mapper_version': '2.0',
            'vendor': 'Reveleer',
            'transaction_type': '837P'
        }
    
    def _filter_unused_segments(self, mapped_data: Dict[str, Any]) -> Dict[str, Any]:
        """Filter out segments with usage = 'N/U' to clean up the data structure"""
        # Keep all variables for now since the template checks usage values
        # Instead of filtering, let the template handle the usage logic
        return mapped_data
    
    def _parse_diagnoses(self, diagnoses_data: List[Dict]) -> List[Dict]:
        """Parse diagnoses data with usage controls"""
        if not diagnoses_data:
            return []
        
        parsed_diagnoses = []
        for diag in diagnoses_data:
            # Only include diagnoses that have actual data
            if self._has_data(diag.get('code')):
                parsed_diagnoses.append({
                    'usage': 'R',
                    'code': diag.get('code', ''),
                    'qualifier': diag.get('qualifier', 'ABK'),
                    'present_on_admission': diag.get('present_on_admission', '')
                })
        
        return parsed_diagnoses
    
    def _prepare_service_lines_data(self, service_lines_data: Any) -> List[Dict]:
        """Prepare and validate service lines data"""
        if not service_lines_data:
            return []
        
        # Handle JSON string input
        if isinstance(service_lines_data, str):
            try:
                import json
                return json.loads(service_lines_data)
            except json.JSONDecodeError:
                return []
        
        return service_lines_data

    def _build_service_line_modifiers(self, line: Dict) -> str:
        """Build modifiers string for service line"""
        modifiers = line.get('modifiers', [])
        if modifiers:
            # Filter out None/null values from modifiers array
            modifiers = [str(m) for m in modifiers if m is not None and str(m).strip() and str(m).strip().lower() != 'null']
            return ':'.join(modifiers[:4]) if modifiers else ''
        return ''

    def _build_service_line_dates(self, line: Dict) -> tuple:
        """Build service dates for service line"""
        service_date = self._format_service_date(line.get('service_date'))
        service_thru = self._format_service_date(line.get('service_thru', line.get('service_date')))
        return service_date, service_thru

    def _build_service_line_sv1(self, line: Dict, procedure_code: str, modifiers: str, line_number: str) -> Dict:
        """Build SV1 segment for service line"""
        return {
            'usage': 'R',
            'procedure_code': procedure_code,
            'procedure_modifier': modifiers,
            'charge_amount': self._format_amount(line.get('billed_price', 0)),
            'unit_count': self._format_units(line.get('units', 1)),
            'diagnosis_pointer': self._format_diagnosis_pointer(line.get('diagnosis_pointer')),
            'place_of_service': line.get('place_of_service', ''),
            'facility_code': line.get('facility_code', ''),
            'service_type_code': line.get('service_type_code', ''),
            'emergency_indicator': line.get('emergency_indicator', ''),
            'copay_status': line.get('copay_status', ''),
            'provider_signature_indicator': '',
            'assignment_indicator': '',
            'benefits_assignment_indicator': '',
            'release_of_info_indicator': '',
            'revenue_code': line.get('revenue_code', '')
        }

    def _build_service_cas_data(self, line: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build service line CAS (Claim Adjustment Segment) data for adjustments"""
        # Build adjustment segments based on available adjustment types
        adjustments = []
        
        # Contractual adjustments (CO)
        cas_co_amount = line.get('cas_co_contractual_adjustment', 0)
        if cas_co_amount and float(cas_co_amount) > 0:
            adjustments.append({
                'group_code': 'CO',
                'reason_code': '45',  # Standard contractual adjustment code
                'amount': self._format_amount(cas_co_amount),
                'quantity': ''  # Typically not used for monetary adjustments
            })
        
        # Patient responsibility (PR) 
        cas_pr_amount = line.get('cas_pr_patient_responsibility', 0)
        if cas_pr_amount and float(cas_pr_amount) > 0:
            adjustments.append({
                'group_code': 'PR',
                'reason_code': '1',   # Standard deductible code
                'amount': self._format_amount(cas_pr_amount),
                'quantity': ''
            })
        
        # Other adjustments (OA)
        cas_oa_amount = line.get('cas_oa_other_adjustments', 0)
        if cas_oa_amount and float(cas_oa_amount) > 0:
            adjustments.append({
                'group_code': 'OA',
                'reason_code': '23',  # Standard other adjustment code
                'amount': self._format_amount(cas_oa_amount),
                'quantity': ''
            })
        
        # Payer reductions (PI)
        cas_pi_amount = line.get('cas_pi_payer_reductions', 0)
        if cas_pi_amount and float(cas_pi_amount) > 0:
            adjustments.append({
                'group_code': 'PI',
                'reason_code': '3',   # Standard payer reduction code
                'amount': self._format_amount(cas_pi_amount),
                'quantity': ''
            })
        
        # Return CAS data if we have any adjustments
        if adjustments:
            return {
                'usage': 'W',
                'adjustments': adjustments,
                'total_adjustments': len(adjustments)
            }
        
        return {
            'usage': 'N/U',
            'adjustments': [],
            'total_adjustments': 0
        }

    def _build_service_amt_eaf_data(self, line: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build service line AMT segment for remaining patient liability (EAF)"""
        remaining_liability = line.get('remaining_patient_liability', 0)
        
        # Only include AMT segment if there's a remaining patient liability > 0
        if remaining_liability and float(remaining_liability) > 0:
            return {
                'usage': 'W',
                'qualifier': 'EAF',  # Remaining Patient Liability
                'amount': self._format_amount(remaining_liability)
            }
        
        return {
            'usage': 'N/U',
            'qualifier': '',
            'amount': ''
        }

    def _build_service_dtp_check_data(self, line: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build service line DTP segment for check/remittance date (573)"""
        check_date = line.get('service_thru') or line.get('service_date')
        
        # DTP 573 is required when SVD is present (per EDI spec)
        if check_date:
            return {
                'usage': 'R',
                'qualifier': '573',
                'date_format': 'D8',
                'date': self._format_service_date(check_date)
            }
        
        return {
            'usage': 'N/U',
            'qualifier': '',
            'date_format': '',
            'date': ''
        }

    def _parse_service_lines(self, service_lines_data: Any) -> List[Dict]:
        """Parse service lines data with usage controls and comprehensive formatting"""
        # Prepare and validate data
        prepared_data = self._prepare_service_lines_data(service_lines_data)
        if not prepared_data:
            return []
        
        parsed_lines = []
        for i, line in enumerate(prepared_data, 1):
            # Only include service lines that have actual data
            if not self._has_data(line.get('procedure_code')):
                continue
            
            # Build service line components
            modifiers = self._build_service_line_modifiers(line)
            procedure_code = line.get('procedure_code', '')
            service_date, service_thru = self._build_service_line_dates(line)
            line_number = line.get('line_number', str(i).zfill(4))
            
            parsed_line = {
                'lx': {
                    'usage': 'R',
                    'assigned_number': str(i)
                },
                'sv1': self._build_service_line_sv1(line, procedure_code, modifiers, line_number),
                'ref': self._build_service_ref_data(line) or {'usage': 'N/U', 'id': ''},
                'dtp': self._build_service_dtp_data(line, service_date, service_thru) or {'usage': 'N/U', 'date_format': 'D8', 'date': ''},
                'svd': self._build_service_svd_data(line) or {'usage': 'N/U', 'paid_amount': '', 'submitted_charge': '', 'procedure_code': '', 'unit_count': ''},
                'dtp_check': self._build_service_dtp_check_data(line) or {'usage': 'N/U', 'date_format': 'D8', 'date': ''},
                'cas': self._build_service_cas_data(line) or {'usage': 'N/U', 'adjustments': [], 'total_adjustments': 0},
                'amt_eaf': self._build_service_amt_eaf_data(line) or {'usage': 'N/U', 'qualifier': '', 'amount': ''},
                'amt': self._build_service_amt_data(line) or {'usage': 'N/U', 'qualifier': '', 'amount': ''},
                'crc': {'usage': 'N/U', 'category': '', 'indicator': '', 'code': ''}
            }
            
            parsed_lines.append(parsed_line)
        
        return parsed_lines
    
    def _build_service_dtp_data(self, line: Dict[str, Any], service_date: str = None, service_thru: str = None) -> Optional[Dict[str, Any]]:
        """Build service line DTP data only if available"""
        if not service_date:
            service_date = self._format_service_date(line.get('service_date'))
        if not service_thru:
            service_thru = self._format_service_date(line.get('service_thru', line.get('service_date')))
            
        if self._has_data(service_date):
            return {
                'usage': 'R',
                'qualifier': '472',
                'date_format': 'D8' if service_date == service_thru else 'RD8',
                'date': service_date if service_date == service_thru else f"{service_date}-{service_thru}"
            }
        return None
    
    def _build_service_ref_data(self, line: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build service line REF data only if available"""
        ref_id = line.get('line_ref_id')
        if self._has_data(ref_id):
            return {
                'usage': 'R',
                'qualifier': line.get('line_ref_qualifier', ''),
                'id': ref_id
            }
        return None
    
    def _build_service_amt_data(self, line: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build service line AMT data only if available"""
        amount = line.get('line_amt_amount')
        if self._has_data(amount):
            return {
                'usage': 'R',
                'qualifier': line.get('line_amt_qualifier', 'B6'),
                'amount': amount
            }
        return None
    
    def _build_service_qty_data(self, line: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build service line QTY data only if available"""
        units = line.get('line_qty_units')
        if self._has_data(units):
            return {
                'usage': 'R',
                'qualifier': line.get('line_qty_qualifier', 'UN'),
                'units': units
            }
        return None
    
    def _build_service_note_data(self, line: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build service line note data only if available"""
        note_text = line.get('line_note_text')
        if self._has_data(note_text):
            return {
                'usage': 'R',
                'code': line.get('line_note_code', 'ADD'),
                'text': note_text
            }
        return None
    
    def _build_service_svd_data(self, line: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Build service line SVD data only if available"""
        paid_amount = line.get('paid_amount')
        submitted_charge = line.get('submitted_charge') or line.get('billed_price')
        procedure_code = line.get('procedure_code')
        unit_count = line.get('units', 1)
        has_paid_amount = paid_amount is not None
        revenue_code = str(line.get('revenue_code', ''))
        if revenue_code and len(revenue_code) < 4:
                    revenue_code = revenue_code.zfill(4)    
        if self._has_data(paid_amount):
            return {
                'usage': 'W' if has_paid_amount else 'N/U',
                'paid_amount': paid_amount,
                'submitted_charge': self._format_amount(submitted_charge),
                'procedure_code': procedure_code or '',
                'unit_count': self._format_units(unit_count),
                'modifier_1': line.get('modifiers', [None, None, None, None])[0] if line.get('modifiers') else '',
                'modifier_2': line.get('modifiers', [None, None, None, None])[1] if line.get('modifiers') else '',
                'modifier_3': line.get('modifiers', [None, None, None, None])[2] if line.get('modifiers') else '',
                'modifier_4': line.get('modifiers', [None, None, None, None])[3] if line.get('modifiers') else '',
                'revenue_code': revenue_code,
                'line_number': line.get('line_number', ''),
                'dtp_check': {'usage': 'W', 'date': self._format_service_date(line.get('service_thru'))}
            }
        return None

    # ========== SERVICE LINE FORMATTING HELPERS ==========
    
    def _format_amount(self, amount: Any) -> str:
        """Format monetary amount"""
        if amount is None or amount == '':
            return "0"
        
        try:
            float_amount = float(amount)
            if float_amount == int(float_amount):
                return str(int(float_amount))
            else:
                return f"{float_amount:.2f}"
        except (ValueError, TypeError):
            return "0"
    
    def _format_npi(self, npi: Any) -> str:
        """Format NPI to remove decimal points and ensure proper format"""
        if not npi:
            return ""
        
        try:
            # Convert to float first to handle string decimals, then to int to remove decimals
            npi_int = int(float(str(npi)))
            return str(npi_int)
        except (ValueError, TypeError):
            # If conversion fails, try to clean the string
            return str(npi).replace('.0', '').strip()

    @staticmethod
    def _format_postal_code(postal_code: str) -> str:
        """
        Format postal code according to EDI requirements:
        - xxxxx becomes xxxxx9998
        - xxxxx-xxxx becomes xxxxxxxxx
        - Empty/None remains empty
        """
        if not postal_code:
            return ''
        
        # Remove any spaces and convert to string
        postal_code = str(postal_code).strip()
        
        if not postal_code:
            return ''
        
        # Remove hyphens
        postal_code = postal_code.replace('-', '')
        
        # If 5 digits, append 9998
        if len(postal_code) == 5 and postal_code.isdigit():
            return postal_code + '9998'
        
        # If 9 digits, return as is
        if len(postal_code) == 9 and postal_code.isdigit():
            return postal_code
        
        # For any other format, return as is (no transformation)
        return postal_code
    
    def _format_units(self, units: Any) -> str:
        """Format service units"""
        if units is None or units == '':
            return "1"
        
        try:
            int_units = int(float(units))
            return str(int_units)
        except (ValueError, TypeError):
            return "1"
    
    def _format_diagnosis_pointer(self, pointer: Any) -> str:
        """
        Format diagnosis pointer with support for composite pointers
        
        Handles multiple formats:
        - Single pointer: '1' -> '1'
        - Letter pointer: 'J' -> '10', 'K' -> '11', 'L' -> '12'
        - Comma-separated: '1,2,3' -> '1:2:3'
        - Composite pointer: '1234' -> '1:2:3:4' (when > 12, treat as individual digits)
        - Mixed composite: '123J' -> '1:2:3:10'
        """
        if not pointer:
            return "1"  # Default to first diagnosis
        
        pointer_str = str(pointer).strip().upper()
        
        # Mapping for letters a-l to numbers 10-12 (case insensitive)
        letter_to_number = {
            'A': '1', 'B': '2', 'C': '3', 'D': '4', 'E': '5', 'F': '6',
            'G': '7', 'H': '8', 'I': '9', 'J': '10', 'K': '11', 'L': '12'
        }
        
        # Handle comma-separated pointers
        if ',' in pointer_str:
            pointers = []
            for p in pointer_str.split(','):
                p_clean = p.strip()
                if p_clean in letter_to_number:
                    pointers.append(letter_to_number[p_clean])
                else:
                    pointers.append(p_clean)
            return ':'.join(pointers[:4])  # Maximum 4 pointers
        
        # Handle single letter pointer (like 'J' -> '10')
        if len(pointer_str) == 1 and pointer_str in letter_to_number:
            return letter_to_number[pointer_str]
        
        # Handle composite pointer with mixed digits and letters (like '123J' -> '1:2:3:10')
        if len(pointer_str) > 1:
            individual_pointers = []
            for char in pointer_str:
                if char.isdigit():
                    individual_pointers.append(char)
                elif char in letter_to_number:
                    individual_pointers.append(letter_to_number[char])
                # Skip invalid characters
            
            if individual_pointers:
                return ':'.join(individual_pointers[:4])  # Maximum 4 pointers
        
        # Handle pure numeric composite pointer (existing logic)
        if pointer_str.isdigit():
            pointer_num = int(pointer_str)
            if pointer_num > 12 or len(pointer_str) > 2:
                # Split into individual digits
                individual_pointers = list(pointer_str)
                return ':'.join(individual_pointers[:4])  # Maximum 4 pointers
        
        # Single pointer (fallback)
        return pointer_str
    
    def _format_service_date(self, date_value: Any) -> str:
        """Format service date to YYYYMMDD"""
        if not date_value:
            return ""

        def _try_parse_date(date_str, fmt):
            from datetime import datetime
            try:
                return datetime.strptime(date_str, fmt).strftime('%Y%m%d')
            except ValueError:
                return None

        if isinstance(date_value, str):
            digits_only = ''.join(c for c in date_value if c.isdigit())
            if len(digits_only) == 8:
                return digits_only

            import re
            # Try YYYY-MM-DD
            if re.match(r'\d{4}-\d{2}-\d{2}', date_value):
                parsed = _try_parse_date(date_value, '%Y-%m-%d')
                if parsed:
                    return parsed
            # Try MM/DD/YYYY
            if re.match(r'\d{2}/\d{2}/\d{4}', date_value):
                parsed = _try_parse_date(date_value, '%m/%d/%Y')
                if parsed:
                    return parsed
            # Try YYYYMMDD
            if re.match(r'\d{8}', date_value):
                return date_value
            if len(digits_only) == 8:
                return digits_only
            return date_value

        try:
            return date_value.strftime('%Y%m%d')
        except AttributeError:
            return str(date_value)
    
    def _clean_name_field(self, value: Any) -> str:
        """
        Clean name fields to remove leading/trailing spaces and handle None, 'None' string, and empty values
        
        Args:
            value: The name field value from source data
            
        Returns:
            Empty string for None, 'None', or empty values; otherwise cleaned string with leading/trailing spaces removed
        """
        if value is None or value == '':
            return ''
        
        # Convert to string and strip leading/trailing whitespace
        cleaned_value = str(value).strip()
        
        # Check if the cleaned value is 'none' (case-insensitive) or empty after stripping
        if cleaned_value.lower() == 'none' or cleaned_value == '':
            return ''
            
        return cleaned_value
    
    def _clean_address_field(self, value: Any) -> str:
        """
        Clean address fields to remove leading/trailing spaces and handle None, 'None' string, and empty values
        
        Args:
            value: The address field value from source data
            
        Returns:
            Empty string for None, 'None', or empty values; otherwise cleaned string with leading/trailing spaces removed
        """
        if value is None or value == '':
            return ''
        
        # Convert to string and strip leading/trailing whitespace
        cleaned_value = str(value).strip()
        
        # Check if the cleaned value is 'none' (case-insensitive) or empty after stripping
        if cleaned_value.lower() == 'none' or cleaned_value == '':
            return ''
            
        return cleaned_value
    
    # ========== VALIDATION METHODS ==========
    
    def _validate_service_line_basic_fields(self, line: Dict[str, Any], line_num: int, errors: List[str], warnings: List[str]) -> None:
        """Validate basic required fields for a service line"""
        sv1 = line.get('sv1', {})
        
        # Required SV1 fields
        if not sv1.get('procedure_code'):
            errors.append(f"Line {line_num}: Procedure code is required")
        
        if not sv1.get('charge_amount') or sv1.get('charge_amount') == "0":
            warnings.append(f"Line {line_num}: Charge amount is missing or zero")

    def _validate_procedure_code(self, sv1: Dict[str, Any], line_num: int, warnings: List[str]) -> None:
        """Validate procedure code format"""
        proc_code = sv1.get('procedure_code', '')
        if proc_code and not proc_code.startswith('HC:'):
            warnings.append(f"Line {line_num}: Procedure code should start with 'HC:' qualifier")

    def _validate_modifiers(self, sv1: Dict[str, Any], line_num: int, errors: List[str]) -> None:
        """Validate modifiers count"""
        modifiers = sv1.get('modifiers', [])
        if len(modifiers) > 4:
            errors.append(f"Line {line_num}: Maximum 4 modifiers allowed, found {len(modifiers)}")

    def _validate_units(self, sv1: Dict[str, Any], line_num: int, errors: List[str]) -> None:
        """Validate units field"""
        units = sv1.get('units', '1')
        try:
            unit_value = int(units)
            if unit_value <= 0:
                errors.append(f"Line {line_num}: Units must be positive")
        except ValueError:
            errors.append(f"Line {line_num}: Units must be a valid number")

    def _validate_place_of_service(self, sv1: Dict[str, Any], line_num: int, warnings: List[str]) -> None:
        """Validate place of service format"""
        pos = sv1.get('place_of_service', '')
        if pos and (len(pos) != 2 or not pos.isdigit()):
            warnings.append(f"Line {line_num}: Place of service should be 2-digit code")

    def _validate_diagnosis_pointer(self, sv1: Dict[str, Any], line_num: int, errors: List[str], warnings: List[str]) -> None:
        """Validate diagnosis pointer format and range"""
        diag_pointer = sv1.get('diagnosis_pointer', '1')
        if diag_pointer:
            pointers = diag_pointer.split(':')
            for pointer in pointers:
                try:
                    pointer_val = int(pointer)
                    if pointer_val < 1 or pointer_val > 12:
                        warnings.append(f"Line {line_num}: Diagnosis pointer {pointer_val} out of range (1-12)")
                except ValueError:
                    errors.append(f"Line {line_num}: Invalid diagnosis pointer '{pointer}'")

    def validate_service_lines(self, service_lines: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validates 837P service lines for required fields and proper formatting
        
        Args:
            service_lines: List of mapped service line dictionaries
            
        Returns:
            Dictionary with validation results
        """
        errors = []
        warnings = []
        
        if not service_lines:
            errors.append("At least one service line is required")
            return {'errors': errors, 'warnings': warnings, 'is_valid': False}
        
        for i, line in enumerate(service_lines):
            line_num = i + 1
            sv1 = line.get('sv1', {})
            
            # Validate each aspect of the service line
            self._validate_service_line_basic_fields(line, line_num, errors, warnings)
            self._validate_procedure_code(sv1, line_num, warnings)
            self._validate_modifiers(sv1, line_num, errors)
            self._validate_units(sv1, line_num, errors)
            self._validate_place_of_service(sv1, line_num, warnings)
            self._validate_diagnosis_pointer(sv1, line_num, errors, warnings)
        
        return {
            'errors': errors,
            'warnings': warnings,
            'is_valid': len(errors) == 0
        }

# ========== UTILITY FUNCTIONS ==========

def validate_mapped_data(mapped_data: Dict[str, Any]) -> Dict[str, List[str]]:
    """
    Validates mapped data for required fields
    
    Args:
        mapped_data: Mapped data structure
        
    Returns:
        Dictionary with validation results
    """
    errors = []
    warnings = []
    
    # Required ISA fields
    if not mapped_data.get('isa', {}).get('sender_id'):
        errors.append("ISA: sender_id is required")
    if not mapped_data.get('isa', {}).get('receiver_id'):
        errors.append("ISA: receiver_id is required")
    
    # Required billing provider fields
    billing_provider = mapped_data.get('billing_provider', {})
    if not billing_provider.get('name'):
        errors.append("Billing Provider: name is required")
    if not billing_provider.get('npi'):
        errors.append("Billing Provider: NPI is required")
    
    # Required subscriber fields
    subscriber_name = mapped_data.get('subscriber_name', {})
    if not subscriber_name.get('last'):
        errors.append("Subscriber: last name is required")
    if not subscriber_name.get('first'):
        errors.append("Subscriber: first name is required")
    
    # Required claim fields
    claim_clm = mapped_data.get('claim', {}).get('clm', {})
    if not claim_clm.get('claim_number'):
        errors.append("Claim: claim number is required")
    if not claim_clm.get('total_charge_amount'):
        warnings.append("Claim: total charge amount is missing or zero")
    
    # Service lines validation
    service_lines = mapped_data.get('service_lines', [])
    if not service_lines:
        warnings.append("No service lines found for claim")
    else:
        for i, line in enumerate(service_lines):
            if not line.get('procedure_code'):
                errors.append(f"Service Line {i+1}: procedure code is required")
    
    return {
        'errors': errors,
        'warnings': warnings,
        'is_valid': len(errors) == 0
    }


def format_currency(amount: Any) -> str:
    """Format amount as currency string without decimal if whole number"""
    if amount is None:
        return "0"
    
    try:
        float_amount = float(amount)
        if float_amount == int(float_amount):
            return str(int(float_amount))
        else:
            return f"{float_amount:.2f}"
    except (ValueError, TypeError):
        return "0"


def format_date(date_obj: Any, format_type: str = 'YYYYMMDD') -> str:
    """Format date object to string"""
    if not date_obj:
        return ""
    
    if isinstance(date_obj, str):
        return date_obj
    
    try:
        if format_type == 'YYYYMMDD':
            return date_obj.strftime('%Y%m%d')
        elif format_type == 'YYMMDD':
            return date_obj.strftime('%y%m%d')
        elif format_type == 'HHMM':
            return date_obj.strftime('%H%M')
        else:
            return str(date_obj)
    except (AttributeError, ValueError):
        return str(date_obj)