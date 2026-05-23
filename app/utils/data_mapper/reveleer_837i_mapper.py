"""
Reveleer 837I REST API Response Mapper
Converts REST API response data to format expected by Reveleer_837I.j2 template
"""

from typing import Dict, List, Any, Optional
from datetime import datetime
import csv
import os
import logging

logger = logging.getLogger(__name__)


class Reveleer837IMapper:
    """Maps Reveleer 837I REST API response to template format"""

    # Procedure code correction lookup loaded from CSV.
    # Keyed by (claim_identifier, procedure_code_stripped) -> correct procedure code
    _procedure_code_lookup: Optional[Dict[tuple, str]] = None

    @classmethod
    def _load_procedure_code_lookup(cls) -> Dict[tuple, str]:
        """Load the MissingProcedureCodeReport CSV into a lookup dict (cached)."""
        if cls._procedure_code_lookup is not None:
            return cls._procedure_code_lookup

        cls._procedure_code_lookup = {}
        csv_path = os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'MissingProcedureCodeReport.csv')
        csv_path = os.path.normpath(csv_path)

        if not os.path.exists(csv_path):
            logger.warning('MissingProcedureCodeReport.csv not found at %s', csv_path)
            return cls._procedure_code_lookup

        with open(csv_path, newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter='\t')
            for row in reader:
                correct_code = (row.get('Procedure Code') or '').strip()
                if not correct_code:
                    continue
                faulty_code = str(row.get('procedure_code', '')).strip()
                # Index by both claim_number and patient_account so either can match
                for key_field in ('claim_number', 'patient_account'):
                    identifier = str(row.get(key_field, '')).strip()
                    if identifier:
                        cls._procedure_code_lookup[(identifier, faulty_code)] = correct_code

        logger.info('Loaded %d procedure code correction entries', len(cls._procedure_code_lookup))
        return cls._procedure_code_lookup
    
    @staticmethod
    def _safe_abs_units(value: Any, default: float = 1) -> float:
        """Safely coerce a units value to a non-negative float."""
        try:
            return abs(float(value))
        except (TypeError, ValueError):
            return float(default)

    @staticmethod
    def _parse_facility_type(claim_data: Dict[str, Any]) -> tuple:
        """Parse facility type code into (type_code, frequency_code) tuple."""
        raw = claim_data.get('facility_type_code')
        if not raw:
            return ('', '01')
        cleaned = str(raw).replace('.0', '')
        facility_type_code = cleaned[:2]
        frequency_code = cleaned[2:] if len(cleaned) > 2 else '01'
        return (facility_type_code, frequency_code)

    @staticmethod
    def _clean_name_field(value: Any) -> str:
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
    
    @staticmethod
    def _clean_address_field(value: Any) -> str:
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
    
    @staticmethod
    def _format_postal_code(postal_code: str) -> str:
        """
        Format postal code according to EDI requirements:
        - xxxxx becomes xxxxx0000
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

    @staticmethod
    def map_api_response_to_template(api_response: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Map the REST API response to the format expected by the Reveleer 837I template
        
        Args:
            api_response: The REST API response containing claims data
            
        Returns:
            List of mapped claim dictionaries ready for template rendering
        """
        try:
            # Extract claims from the API response
            claims_data = api_response.get('data', [])
            mapped_claims = []
            
            for claim_data in claims_data:
                mapped_claim = Reveleer837IMapper._map_single_claim(claim_data)
                mapped_claims.append(mapped_claim)
                
            return mapped_claims
            
        except Exception as e:
            logger.error(f"Error mapping API response: {str(e)}")
            raise
    
    @staticmethod
    def _map_single_claim(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map a single claim from API response to template format"""
        
        return {
            'isa': {
                'usage': claim_data.get('isa_usage', 'R'),
                'auth_info_qualifier': claim_data.get('auth_info_qualifier', '00'),
                'auth_information': claim_data.get('auth_information', ''),
                'security_info_qualifier': claim_data.get('security_info_qualifier', '00'),
                'security_information': claim_data.get('security_information', ''),
                'id_qualifier_sender': claim_data.get('id_qualifier_sender', 'ZZ'),
                'sender_id': claim_data.get('sender_id', 'HMSHEALTHMISS'),
                'id_qualifier_receiver': claim_data.get('id_qualifier_receiver', 'ZZ'),
                'receiver_id': claim_data.get('receiver_id', '80881'),
                'date': claim_data.get('isa_date', ''),
                'time': claim_data.get('isa_time', ''),
                'control_standards_id': claim_data.get('control_standards_id', '^'),
                'control_version': claim_data.get('control_version', '00501'),
                'control_number': claim_data.get('isa_control_number', 1),
                'acknowledgment_requested': claim_data.get('acknowledgment_requested', '0'),
                'usage_indicator': claim_data.get('usage_indicator', 'T'),
                'component_separator': claim_data.get('component_separator', ':')
            },
            
            'gs': {
                'usage': claim_data.get('gs_usage', 'R'),
                'functional_id_code': claim_data.get('functional_id_code', 'HC'),
                'sender_code': claim_data.get('sender_code', 'HMSHEALTHMISS'),
                'receiver_code': claim_data.get('receiver_code', '80881'),
                'date': claim_data.get('gs_date', ''),
                'time': claim_data.get('gs_time', ''),
                'control_number': claim_data.get('gs_control_number', 1),
                'responsible_agency_code': claim_data.get('responsible_agency_code', 'X'),
                'version_id': claim_data.get('version_id', '005010X223A2')
            },
            
            'st': {
                'usage': claim_data.get('st_usage', 'R'),
                'transaction_set_id': claim_data.get('transaction_set_id', '837'),
                'control_number': claim_data.get('st_control_number', 1),
                'implementation_convention': claim_data.get('implementation_convention', '005010X223A2')
            },
            
            'bht': {
                'usage': claim_data.get('bht_usage', 'R'),
                'hierarchical_structure_code': claim_data.get('hierarchical_structure_code', '0019'),
                'transaction_set_purpose': claim_data.get('transaction_set_purpose', '00'),
                'originator_application_transaction_id': claim_data.get('originator_application_transaction_id', ''),
                'transaction_set_creation_date': claim_data.get('transaction_set_creation_date', ''),
                'transaction_set_creation_time': claim_data.get('transaction_set_creation_time', ''),
                'claim_or_encounter_id': claim_data.get('claim_or_encounter_id', 'CH')
            },
            
            'submitter': {
                'usage_nm1': claim_data.get('submitter_usage_nm1', 'R'),
                'usage_per': claim_data.get('submitter_usage_per', 'R'),
                'entity_id_code': claim_data.get('submitter_entity_id_code', '41'),
                'entity_type_qualifier': claim_data.get('submitter_entity_type_qualifier', '2'),
                'submitter_last_or_org_name': Reveleer837IMapper._clean_name_field(claim_data.get('submitter_last_or_org_name', '')),
                'submitter_first_name': Reveleer837IMapper._clean_name_field(claim_data.get('submitter_first_name', '')),
                'submitter_middle_name': Reveleer837IMapper._clean_name_field(claim_data.get('submitter_middle_name', '')),
                'name_prefix': Reveleer837IMapper._clean_name_field(claim_data.get('submitter_name_prefix', '')),
                'name_suffix': Reveleer837IMapper._clean_name_field(claim_data.get('submitter_name_suffix', '')),
                'id_code_qualifier': claim_data.get('submitter_id_code_qualifier', '46'),
                'submitter_identifier': claim_data.get('submitter_identifier', ''),
                'contact_function_code': claim_data.get('submitter_contact_function_code', 'IC'),
                'contact_name': 'Qualexa Healthcare',
                'communication_number_qualifier': claim_data.get('submitter_communication_number_qualifier', 'TE'),
                'contact_phone': '2199009129',
                'communication_number_qualifier2': claim_data.get('submitter_communication_number_qualifier2', ''),
                'communication_number2': claim_data.get('submitter_communication_number2', ''),
                'communication_number_qualifier3': claim_data.get('submitter_communication_number_qualifier3', ''),
                'communication_number3': claim_data.get('submitter_communication_number3', '')
            },
            
            'receiver': {
                'usage_nm1': claim_data.get('receiver_usage_nm1', 'R'),
                'entity_id_code': claim_data.get('receiver_entity_id_code', '40'),
                'entity_type_qualifier': claim_data.get('receiver_entity_type_qualifier', '2'),
                'receiver_name': Reveleer837IMapper._clean_name_field('Reveleer'),
                'id_code_qualifier': claim_data.get('receiver_id_code_qualifier', '46'),
                'receiver_primary_identifier': claim_data.get('receiver_primary_identifier', '80881')
            },
            
            'hl_2000a': claim_data.get('hl_2000a', {
                'id': claim_data.get('hl_billing_id', 1),
                'parent_id': claim_data.get('hl_billing_parent_id', ''),
                'usage': claim_data.get('hl_2000a_usage', 'R')
            }),
            
            'hl_2000b': claim_data.get('hl_2000b', {
                'id': claim_data.get('hl_subscriber_id', 2),
                'parent_id': claim_data.get('hl_subscriber_parent_id', '1'),
                'usage': claim_data.get('hl_2000b_usage', 'R')
            }),
            
            'hl_2000c': claim_data.get('hl_2000c', {
                'id': claim_data.get('hl_patient_id', 3),
                'parent_id': claim_data.get('hl_patient_parent_id', '2'),
                'usage': claim_data.get('hl_2000c_usage', 'R')
            }),
            
            'prv_2000a': claim_data.get('prv_2000a', {
                'usage': claim_data.get('prv_2000a_usage', 'N/U'),
                'specialty_code': claim_data.get('billing_provider_taxonomy_code', '')
            }),
            
            'billing_provider': Reveleer837IMapper._map_billing_provider(claim_data),
            'pay_to_provider': Reveleer837IMapper._map_pay_to_provider(claim_data),
            
            'sbr': Reveleer837IMapper._map_sbr(claim_data),
            'subscriber_name': Reveleer837IMapper._map_subscriber_name(claim_data),
            'subscriber_address': Reveleer837IMapper._map_subscriber_address(claim_data),
            'subscriber_location': Reveleer837IMapper._map_subscriber_location(claim_data),
            'subscriber_dmg': Reveleer837IMapper._map_subscriber_dmg(claim_data),
            'subscriber_ref': Reveleer837IMapper._map_subscriber_ref(claim_data),
            
            'payer_name': Reveleer837IMapper._map_payer_name(claim_data),
            'payer_address': Reveleer837IMapper._map_payer_address(claim_data),
            'payer_location': Reveleer837IMapper._map_payer_location(claim_data),
            'payer_per': Reveleer837IMapper._map_payer_per(claim_data),
            'payer_ref': Reveleer837IMapper._map_payer_ref(claim_data),
            
            'pat': Reveleer837IMapper._map_pat(claim_data),
            'patient_nm1': Reveleer837IMapper._map_patient_nm1(claim_data),
            'patient_n3': Reveleer837IMapper._map_patient_n3(claim_data),
            'patient_n4': Reveleer837IMapper._map_patient_n4(claim_data),
            'patient_dmg': Reveleer837IMapper._map_patient_dmg(claim_data),
            'patient_ref': Reveleer837IMapper._map_patient_ref(claim_data),
            
            'billing_facility_nm1': Reveleer837IMapper._map_billing_facility_nm1(claim_data),
            'billing_facility_prv': Reveleer837IMapper._map_billing_facility_prv(claim_data),
            'billing_facility_ref': Reveleer837IMapper._map_billing_facility_ref(claim_data),
            
            'claim': Reveleer837IMapper._map_claim_information(claim_data),
            
            'services': Reveleer837IMapper._map_services(claim_data),
            
            'sup_nm1': Reveleer837IMapper._map_sup_nm1(claim_data),
            'sup_prv': Reveleer837IMapper._map_sup_prv(claim_data),
            'sup_ref': Reveleer837IMapper._map_sup_ref(claim_data),
            'sup_per': Reveleer837IMapper._map_sup_per(claim_data),
            
            'amb_pickup_nm1': Reveleer837IMapper._map_amb_pickup_nm1(claim_data),
            'amb_pickup_n3': Reveleer837IMapper._map_amb_pickup_n3(claim_data),
            'amb_pickup_n4': Reveleer837IMapper._map_amb_pickup_n4(claim_data),
            
            'amb_dropoff_nm1': Reveleer837IMapper._map_amb_dropoff_nm1(claim_data),
            'amb_dropoff_n3': Reveleer837IMapper._map_amb_dropoff_n3(claim_data),
            'amb_dropoff_n4': Reveleer837IMapper._map_amb_dropoff_n4(claim_data),
            
            'se': {
                'usage': claim_data.get('se_usage', 'R'),
                'segment_count': claim_data.get('segment_count', 35)
            },
            'ge': {
                'usage': claim_data.get('ge_usage', 'R'),
                'transaction_set_count': 1,
                'control_number': 1
            },
            'iea': {
                'usage': claim_data.get('iea_usage', 'R'),
                'functional_group_count': 1
            }
        }
    
    @staticmethod
    def _extract_billing_provider_data(claim_data: Dict[str, Any]) -> Dict[str, str]:
        """
        Extract billing provider data with fallbacks to service facility data.
        
        Returns:
            Dict containing extracted provider data fields
        """
        return {
            'name': Reveleer837IMapper._clean_name_field(claim_data.get('billing_provider_name') or claim_data.get('service_facility_name')),
            'npi': str(claim_data.get('billing_provider_npi', '') or claim_data.get('service_facility_npi', '')).replace('.0', '') if (claim_data.get('billing_provider_npi') or claim_data.get('service_facility_npi')) else '',
            'address_line1': Reveleer837IMapper._clean_address_field(claim_data.get('billing_provider_address_line1') or claim_data.get('service_facility_address_line1')),
            'address_line2': Reveleer837IMapper._clean_address_field(claim_data.get('billing_provider_address_line2') or claim_data.get('service_facility_address_line2')),
            'city': Reveleer837IMapper._clean_address_field(claim_data.get('billing_provider_city') or claim_data.get('service_facility_city')),
            'state': Reveleer837IMapper._clean_address_field(claim_data.get('billing_provider_state') or claim_data.get('service_facility_state')),
            'postal_code': Reveleer837IMapper._format_postal_code(claim_data.get('billing_provider_postal_code') or claim_data.get('service_facility_zip_code', '')),
            'contact_name': Reveleer837IMapper._clean_name_field(claim_data.get('billing_provider_contact_name') or claim_data.get('service_facility_contact_name')),
            'contact_phone': claim_data.get('billing_provider_contact_phone') or claim_data.get('service_facility_contact_phone', ''),
            'ref_id': claim_data.get('billing_provider_ref_id') or claim_data.get('billing_provider_federal_tax_id') or claim_data.get('billing_provider_tax_id') or claim_data.get('service_facility_taxonomy_code'),
            'specialty_code': claim_data.get('billing_provider_specialty_code', '261QA1903X')
        }

    @staticmethod
    def _determine_billing_provider_usage(provider_data: Dict[str, str]) -> Dict[str, str]:
        """
        Determine usage flags for billing provider segments based on available data.
        
        Args:
            provider_data: Dictionary containing provider data fields
            
        Returns:
            Dict containing usage flags for each segment
        """
        return {
            'usage_nm1': 'R' if provider_data['name'] and provider_data['npi'] else 'N/U',
            'usage_n3': 'W' if provider_data['address_line1'] else 'N/U',
            'usage_n4': 'W' if (provider_data['city'] or provider_data['state'] or provider_data['postal_code']) else 'N/U',
            'usage_per': 'W' if provider_data['contact_name'] else 'N/U',
            'usage_ref': 'W' if provider_data['ref_id'] else 'N/U'
        }

    @staticmethod
    def _map_billing_provider(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map billing provider information"""
        # Extract provider data with fallbacks
        provider_data = Reveleer837IMapper._extract_billing_provider_data(claim_data)
        
        # Determine usage flags
        usage_flags = Reveleer837IMapper._determine_billing_provider_usage(provider_data)
        
        # Combine usage flags with provider data
        result = {**usage_flags, **provider_data}
        
        # Add fallback reference ID
        if not result['ref_id']:
            result['ref_id'] = claim_data.get('service_facility_ref_id', '')
        
        return result

    @staticmethod
    def _map_pay_to_provider(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map pay-to provider information (2010AB)"""
        pay_to_address_line1 = claim_data.get('billing_provider_payto_address_line1', '')
        pay_to_city = claim_data.get('billing_provider_payto_city', '')
        pay_to_state = claim_data.get('billing_provider_payto_state', '')
        pay_to_postal_code = claim_data.get('billing_provider_payto_postal_code', '')

        # Determine if pay-to address is different from billing address
        has_pay_to_data = bool(pay_to_address_line1 or pay_to_city or pay_to_state or pay_to_postal_code)
        
        return {
            'usage_nm1': 'S' if has_pay_to_data else 'N/U',
            'usage_n3': 'R' if pay_to_address_line1 else 'N/U', 
            'usage_n4': 'R' if (pay_to_city or pay_to_state or pay_to_postal_code) else 'N/U',
            'entity_id_code': '87',
            'entity_type_qualifier': '2',
            'address_line1': Reveleer837IMapper._clean_address_field(pay_to_address_line1),
            'address_line2': Reveleer837IMapper._clean_address_field(claim_data.get('billing_provider_pay_to_address_2', '')),
            'city': Reveleer837IMapper._clean_address_field(pay_to_city),
            'state': Reveleer837IMapper._clean_address_field(pay_to_state),
            'postal_code': Reveleer837IMapper._format_postal_code(pay_to_postal_code)
        }
    
    @staticmethod
    def _map_sbr(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map Subscriber Benefits Related segment"""
        return {
            'usage': claim_data.get('sbr_usage', 'R'),
            'group_number': claim_data.get('sbr_group_number', ''),
            'policy_code': claim_data.get('sbr_policy_code', ''),
            'plan_code': claim_data.get('sbr_plan_code', ''),
            'insurance_type': claim_data.get('sbr_insurance_type', 'CI'),
            'cob_code': claim_data.get('sbr_cob_code', ''),
            'coordination_of_benefits': claim_data.get('sbr_coordination_of_benefits', ''),
            'coordination_of_benefits_code': claim_data.get('sbr_coordination_of_benefits_code', 'Y')
        }
    
    @staticmethod
    def _map_subscriber_name(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        subscriber_last = claim_data.get('subscriber_last_name') or ''
        subscriber_first = claim_data.get('subscriber_first_name') or ''
        subscriber_id = claim_data.get('subscriber_id_value') or ''
        
        if not subscriber_last or not subscriber_first:
            subscriber_last = claim_data.get('patient_last_name', '') or ''
            subscriber_first = claim_data.get('patient_first_name', '') or ''
        
        return {
            'usage': claim_data.get('subscriber_name_usage', 'R'),
            'last': Reveleer837IMapper._clean_name_field(subscriber_last),
            'first': Reveleer837IMapper._clean_name_field(subscriber_first),
            'middle': Reveleer837IMapper._clean_name_field(claim_data.get('subscriber_middle_name', '') or claim_data.get('patient_middle_name', '') or ''),
            'suffix': Reveleer837IMapper._clean_name_field(claim_data.get('subscriber_suffix', '') or ''),
            'prefix': Reveleer837IMapper._clean_name_field(claim_data.get('subscriber_prefix', '') or ''),
            'id': subscriber_id,
            'policy_number': claim_data.get('subscriber_policy_number', '') or ''
        }
    
    @staticmethod
    def _map_subscriber_address(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        subscriber_line1 = claim_data.get('subscriber_address_line1') or ''
        
        if not subscriber_line1:
            subscriber_line1 = claim_data.get('patient_address_line1', '') or ''
            subscriber_line2 = claim_data.get('patient_address_line2', '') or ''
        else:
            subscriber_line2 = claim_data.get('subscriber_address_line2', '') or ''
            
        return {
            'usage': claim_data.get('subscriber_address_usage', 'R'),
            'line1': Reveleer837IMapper._clean_address_field(subscriber_line1),
            'line2': Reveleer837IMapper._clean_address_field(subscriber_line2)
        }
    
    @staticmethod
    def _map_subscriber_location(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        subscriber_city = claim_data.get('subscriber_city') or ''
        subscriber_state = claim_data.get('subscriber_state') or ''
        subscriber_postal = Reveleer837IMapper._format_postal_code(claim_data.get('subscriber_postal_code') or claim_data.get('patient_postal_code', ''))
        
        if not subscriber_city:
            subscriber_city = claim_data.get('patient_city', '') or ''
            subscriber_state = claim_data.get('patient_state', '') or ''
            
        return {
            'usage': claim_data.get('subscriber_location_usage', 'R'),
            'city': Reveleer837IMapper._clean_address_field(subscriber_city),
            'state': Reveleer837IMapper._clean_address_field(subscriber_state),
            'postal_code': subscriber_postal
        }
    
    @staticmethod
    def _map_subscriber_dmg(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        subscriber_dob = claim_data.get('subscriber_dob') or ''
        subscriber_gender = claim_data.get('subscriber_gender') or ''
        
        if not subscriber_dob:
            subscriber_dob = claim_data.get('patient_dob', '') or ''
            
        if not subscriber_gender:
            subscriber_gender = claim_data.get('patient_gender', '') or ''
            
        return {
            'usage': claim_data.get('subscriber_dmg_usage', 'R'),
            'dob': subscriber_dob,
            'gender': subscriber_gender
        }
    
    @staticmethod
    def _map_subscriber_ref(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        subscriber_id = claim_data.get('subscriber_ref_id') or ''
        has_data = bool(subscriber_id)
        return {
            'usage': 'W' if has_data else 'N/U',
            'qualifier': 'SY',
            'id': subscriber_id
        }
    
    @staticmethod
    def _map_payer_name(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        return {
            'usage_nm1': claim_data.get('payer_name_usage_nm1', 'R'),
            'usage_n3': claim_data.get('payer_address_usage_n3', 'R'),
            'usage_n4': claim_data.get('payer_location_usage_n4', 'R'),
            'name': claim_data.get('payer_name_full', ''),
            'name_full': claim_data.get('payer_name_full', ''),
            'suffix': claim_data.get('payer_suffix', ''),
            'contact': claim_data.get('payer_contact', ''),
            'phone': claim_data.get('payer_phone', '')
        }
    
    @staticmethod
    def _map_payer_address(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        payer_address_line1 = claim_data.get('payer_address_line1', '') or claim_data.get('payer_address_1', '')
        payer_address_line2 = claim_data.get('payer_address_line2', '') or claim_data.get('payer_address_2', '')
        has_data = bool(payer_address_line1 or payer_address_line2)
        
        return {
            'usage_n3': 'W' if has_data else 'N/U',
            'line1': Reveleer837IMapper._clean_address_field(payer_address_line1),
            'line2': Reveleer837IMapper._clean_address_field(payer_address_line2),
            'address_1': claim_data.get('payer_address_1', ''),
            'address_2': claim_data.get('payer_address_2', '')
        }
    
    @staticmethod
    def _map_payer_location(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        payer_city = claim_data.get('payer_city', '') or claim_data.get('payer_city_raw', '')
        payer_state = claim_data.get('payer_state', '') or claim_data.get('payer_state_raw', '')
        payer_postal_code = Reveleer837IMapper._format_postal_code(claim_data.get('payer_postal_code', ''))
        has_data = bool(payer_city or payer_state or payer_postal_code)
        
        return {
            'usage_n4': 'W' if has_data else 'N/U',
            'city': Reveleer837IMapper._clean_address_field(payer_city),
            'state': Reveleer837IMapper._clean_address_field(payer_state),
            'postal_code': payer_postal_code,
            'city_raw': claim_data.get('payer_city_raw', ''),
            'state_raw': claim_data.get('payer_state_raw', ''),
            'zip': Reveleer837IMapper._format_postal_code(claim_data.get('payer_zip', ''))
        }
    
    @staticmethod
    def _map_payer_per(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        payer_contact = claim_data.get('payer_contact', '')
        payer_phone = claim_data.get('payer_phone', '')
        has_data = bool(payer_contact or payer_phone)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'name': payer_contact,
            'phone': payer_phone
        }
    
    @staticmethod
    def _map_payer_ref(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        payer_ref_id = claim_data.get('payer_ref_id', '')
        has_data = bool(payer_ref_id)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'qualifier': '2U' if has_data else '',
            'id': payer_ref_id
        }
    
    @staticmethod
    def _map_pat(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        patient_relationship = claim_data.get('patient_relationship')
        has_patient_data = bool(patient_relationship and patient_relationship != '18')
        
        return {
            'usage': 'R' if has_patient_data else 'N/U',
            'patient_relationship': claim_data.get('patient_relationship', '1'),
            'patient_group_number': '',
            'medical_record_number': claim_data.get('patient_medical_record_number', '')
        }
    
    @staticmethod
    def _map_patient_nm1(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        patient_relationship = claim_data.get('patient_relationship')
        has_patient_data = bool(patient_relationship and patient_relationship != '18')
        
        return {
            'usage': 'R' if has_patient_data else 'N/U',
            'last': Reveleer837IMapper._clean_name_field(claim_data.get('patient_last_name', '')),
            'first': Reveleer837IMapper._clean_name_field(claim_data.get('patient_first_name', '')),
            'middle': Reveleer837IMapper._clean_name_field(claim_data.get('patient_middle_name', '')),
            'id': claim_data.get('patient_id', ''),
            'last_raw': claim_data.get('patient_last_name_raw', ''),
            'first_raw': claim_data.get('patient_first_name_raw', ''),
            'middle_raw': claim_data.get('patient_middle_name_raw', ''),
            'suffix': Reveleer837IMapper._clean_name_field(claim_data.get('patient_suffix', '')),
            'ssn': claim_data.get('patient_ssn', ''),
            'phone': claim_data.get('patient_phone', ''),
            'relationship': claim_data.get('patient_relationship', '')
        }
    
    @staticmethod
    def _map_patient_n3(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        patient_relationship = claim_data.get('patient_relationship')
        has_patient_data = bool(patient_relationship and patient_relationship != '18')
        
        return {
            'usage': 'R' if has_patient_data else 'N/U',
            'address_line1': Reveleer837IMapper._clean_address_field(claim_data.get('patient_address_line1', '')),
            'address_line2': Reveleer837IMapper._clean_address_field(claim_data.get('patient_address_line2', '')),
            'address_1': Reveleer837IMapper._clean_address_field(claim_data.get('patient_address_1', '')),
            'address_2': Reveleer837IMapper._clean_address_field(claim_data.get('patient_address_2', ''))
        }
    
    @staticmethod
    def _map_patient_n4(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        patient_relationship = claim_data.get('patient_relationship')
        has_patient_data = bool(patient_relationship and patient_relationship != '18')
        
        return {
            'usage': 'R' if has_patient_data else 'N/U',
            'city': Reveleer837IMapper._clean_address_field(claim_data.get('patient_city', '')),
            'state': Reveleer837IMapper._clean_address_field(claim_data.get('patient_state', '')),
            'postal_code': Reveleer837IMapper._format_postal_code(claim_data.get('patient_postal_code', '')),
            'city_raw': claim_data.get('patient_city_raw', ''),
            'state_raw': claim_data.get('patient_state_raw', ''),
            'zip': Reveleer837IMapper._format_postal_code(claim_data.get('patient_zip', ''))
        }
    
    @staticmethod
    def _map_patient_dmg(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map patient demographics"""
        # Check if patient is different from subscriber
        patient_relationship = claim_data.get('patient_relationship')  # Fixed: correct field name from query
        has_patient_data = bool(patient_relationship and patient_relationship != '18')
        
        return {
            'usage': 'R' if has_patient_data else 'N/U',
            'dob': claim_data.get('patient_dob', ''),
            'gender': claim_data.get('patient_gender', ''),
            # Raw patient demographics
            'dob_raw': claim_data.get('patient_dob_raw', ''),
            'gender_raw': claim_data.get('patient_gender_raw', '')
        }
    
    @staticmethod
    def _map_patient_ref(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map patient reference information"""
        return {
            'usage': 'N/U',
            'qualifier': '1K',
            'id': claim_data.get('patient_id', '')
        }
    
    @staticmethod
    def _map_billing_facility_nm1(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map billing facility name information"""
        facility_name = claim_data.get('billing_facility_name', '')
        facility_npi = claim_data.get('billing_provider_npi', '')
        has_data = bool(facility_name or facility_npi)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'name': Reveleer837IMapper._clean_name_field(facility_name),
            'npi': facility_npi
        }
    
    @staticmethod
    def _map_billing_facility_prv(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map billing facility provider information"""
        specialty_code = claim_data.get('billing_provider_specialty_code', '261QA1903X')
        has_data = bool(specialty_code and specialty_code != '261QA1903X')
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'code': '',
            'specialty': specialty_code if has_data else ''
        }
    
    @staticmethod
    def _map_billing_facility_ref(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map billing facility reference information"""
        ref_id = (claim_data.get('billing_provider_ref_id', '') or
                 claim_data.get('billing_provider_federal_tax_id', '') or
                 claim_data.get('billing_provider_tax_id', '') or
                 claim_data.get('service_facility_taxonomy_code', ''))
        has_data = bool(ref_id)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'id': ref_id
        }
    
    @staticmethod
    def _map_claim_information(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map claim information (2300 segment group)"""
        # Combine all mapped segments
        basic_segments = Reveleer837IMapper._map_basic_claim_segments(claim_data)
        reference_segments = Reveleer837IMapper._map_reference_segments(claim_data)
        diagnosis_segments = Reveleer837IMapper._map_diagnosis_segments(claim_data)
        procedure_segments = Reveleer837IMapper._map_procedure_segments(claim_data)
        code_segments = Reveleer837IMapper._map_code_segments(claim_data)
        occurrence_value_segments = Reveleer837IMapper._map_occurrence_and_value_codes(claim_data)
        condition_treatment_segments = Reveleer837IMapper._map_condition_and_treatment_codes(claim_data)
        clinical_legacy_segments = Reveleer837IMapper._map_clinical_and_legacy_data(claim_data)
        provider_segments = Reveleer837IMapper._map_provider_segments(claim_data)

        # Combine all segments into final result
        result = {}
        result.update(basic_segments)
        result.update(reference_segments)
        result.update(diagnosis_segments)
        result.update(procedure_segments)
        result.update(code_segments)
        result.update(occurrence_value_segments)
        result.update(condition_treatment_segments)
        result.update(clinical_legacy_segments)
        result.update(provider_segments)

        return result

    @staticmethod
    def _map_basic_claim_segments(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map basic claim segments (CLM, CL1, DTP, REF, etc.)"""
        # Parse facility type code
        facility_type_code, frequency_code = Reveleer837IMapper._parse_facility_type(claim_data)
        
        # Get inpatient indicator
        inpatient_indicator = claim_data.get('inpatient_indicator', '')
        is_inpatient = bool(inpatient_indicator and inpatient_indicator.upper() == 'Y')
        
        # Get admission/discharge data
        admission_date = claim_data.get('admission_date', '')
        admission_hour = claim_data.get('admission_hour', '')
        discharge_hour = claim_data.get('discharge_hour', '')
        has_admission = is_inpatient and admission_date and admission_hour
        has_discharge = is_inpatient and discharge_hour
        
        return {
            'clm': {
                'usage': claim_data.get('clm_usage', 'R'),
                'claim_number': claim_data.get('claim_number', ''),
                'total_charge_amount': claim_data.get('claim_total_charge_amount', 0),
                'filing_indicator': claim_data.get('claim_filing_indicator', '11'),
                'patient_status': claim_data.get('claim_patient_status', '01'),
                'facility_type_code': facility_type_code,
                'frequency_code': frequency_code,
                'covered_days': claim_data.get('claim_covered_days', 0),
                'noncovered_days': claim_data.get('claim_noncovered_days', 0),
                'dlv': claim_data.get('claim_dlv', ''),
                'provider_related_billing': claim_data.get('claim_provider_related_billing', ''),
                'assignment_ind': claim_data.get('claim_assignment_ind', 'Y'),
                'release_of_info_code': claim_data.get('claim_release_of_info_code', 'A'),
                'preventive_indicator': claim_data.get('claim_preventive_indicator', '')
            },
            'cl1': {
                'usage': claim_data.get('cl1_usage', 'R'),
                'admission_type': claim_data.get('cl1_admission_type', '1'),
                'admission_source': claim_data.get('cl1_admission_source', '1'),
                'patient_status': claim_data.get('cl1_patient_status', '01')
            },
            'dtp_from': {
                'usage': claim_data.get('dtp_from_usage', 'R'),
                'from_date': str(claim_data.get('dtp_from_date', '')).replace('-', '') if claim_data.get('dtp_from_date') else str(claim_data.get('service_date', '')).replace('-', ''),
                'to_date': str(claim_data.get('dtp_to_date', '')).replace('-', '') if claim_data.get('dtp_to_date') else str(claim_data.get('service_thru', '')).replace('-', '')
            },
            'dtp_admission': {
                'usage': 'W' if has_admission else 'N/U',
                'qualifier': '435',
                'format': 'DT',
                'date': str(admission_date).replace('-', '') if has_admission else '',
                'time': str(admission_hour).zfill(4) if has_admission else ''
            },
            'dtp_discharge': {
                'usage': 'W' if has_discharge else 'N/U',
                'qualifier': '096',
                'format': 'TM',
                'time': str(discharge_hour).zfill(4) if has_discharge else ''
            },
            'hcp': {
                'usage': 'N/U',
                'repriced_allowed_amount': claim_data.get('plan_price_amount', ''),
                'repriced_saving_amount': claim_data.get('saving_amount', ''),
                'units': claim_data.get('total_units', '')
            }
        }

    @staticmethod
    def _map_reference_segments(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map reference and amount segments"""
        # Get facility type code and claim number for REF*F8 logic
        facility_type_code = str(claim_data.get('facility_type_code', '')).replace('.0', '') if claim_data.get('facility_type_code') else ''
        claim_number = claim_data.get('claim_number', '')
        
        # REF*F8 is REQUIRED based on the LAST DIGIT of the 3-digit facility type code:
        # - XX7 (e.g., 117, 137, 217): Replacement of Prior Claim - Mandatory
        # - XX8 (e.g., 118, 138, 218): Void/Cancel Prior Claim - Mandatory  
        # - XXF (e.g., 11F, 13F, 21F): Adjudicated Info - Situational (when present)
        
        # Check last character of facility type code
        last_digit = facility_type_code[-1] if facility_type_code else ''
        
        # Determine REF*F8 usage based on last digit
        if last_digit == '7' or last_digit == '8':
            # Mandatory for replacement (7) or void (8) claims
            has_ref_prior = bool(claim_number)
            ref_f8_usage = 'R' if has_ref_prior else 'N/U'
        elif last_digit.upper() == 'F':
            # Situational for adjudicated info (F)
            has_ref_prior = bool(claim_number)
            ref_f8_usage = 'W' if has_ref_prior else 'N/U'
        else:
            # Not required for other facility types
            ref_f8_usage = 'N/U'
        
        return {
            'ref_prior': {
                'usage': ref_f8_usage,
                'qualifier': 'F8',
                'id': claim_number if ref_f8_usage != 'N/U' else ''
            },
            'amt': {
                'usage': 'W' if claim_data.get('amt_amount') else 'N/U',
                'amount': claim_data.get('amt_amount', '')
            },
            'qty': {
                'usage': 'W' if claim_data.get('qty_units') else 'N/U',
                'units': claim_data.get('qty_units', '')
            },
            'crc': {
                'usage': 'W' if claim_data.get('crc_code') else 'N/U',
                'category': claim_data.get('crc_category', ''),
                'code': claim_data.get('crc_code', '')
            },
            'hi': {
                'usage': 'W' if claim_data.get('principal_diagnosis') else 'N/U',
                'pointer': claim_data.get('hi_pointer', '')
            },
            'nte': {
                'usage': 'W' if claim_data.get('nte_text') else 'N/U',
                'code': claim_data.get('nte_code', ''),
                'text': claim_data.get('nte_text', '')
            },
            'pwk': {
                'usage': 'W' if claim_data.get('pwk_control_number') else 'N/U',
                'report_type_code': claim_data.get('pwk_report_type_code', ''),
                'control_number': claim_data.get('pwk_control_number', ''),
                'sbsc_code': claim_data.get('pwk_sbsc_code', '')
            }
        }

    @staticmethod
    def _build_patient_reason_codes(claim_data: Dict[str, Any]) -> list:
        """Build patient reason for visit codes (APR) for outpatient claims."""
        inpatient_indicator = claim_data.get('inpatient_indicator', '')
        is_outpatient = bool(inpatient_indicator and inpatient_indicator.upper() == 'N')
        if not is_outpatient:
            return []

        added_codes = set()
        patient_reason_codes = []
        principal_diagnosis = claim_data.get('principal_diagnosis')

        for i in range(1, 4):
            reason_code = (claim_data.get(f'patient_reason_code{i}') or
                         claim_data.get(f'patient_reason_for_visit_{i}') or
                         claim_data.get(f'reason_for_visit_{i}'))
            if reason_code and reason_code not in added_codes and reason_code != principal_diagnosis:
                patient_reason_codes.append({'code': reason_code})
                added_codes.add(reason_code)

        if not patient_reason_codes and principal_diagnosis and principal_diagnosis not in added_codes:
            patient_reason_codes.append({'code': principal_diagnosis})

        return patient_reason_codes

    @staticmethod
    def _build_admitting_diagnosis(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Build admitting diagnosis (ABJ) - required when inpatient_indicator = 'Y'."""
        inpatient_indicator = claim_data.get('inpatient_indicator', '')
        if inpatient_indicator and inpatient_indicator.upper() == 'Y':
            admitting_code = claim_data.get('admitting_diagnosis') or claim_data.get('principal_diagnosis')
            if admitting_code:
                return {'usage': 'W', 'code': admitting_code}
        return {'usage': 'N/U', 'code': ''}

    @staticmethod
    def _map_diagnosis_segments(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map diagnosis-related segments"""
        # Build other diagnosis codes list
        other_codes = []
        
        # Loop through all diagnostic codes (1-24)
        for i in range(1, 25):
            code_field = f'diagnostic_code{i}'
            poa_field = f'diagnostic_code{i}_poa'
            
            diagnostic_code = claim_data.get(code_field)
            
            # Only add if code exists, is not null, and is not the same as principal diagnosis
            if diagnostic_code and diagnostic_code != claim_data.get('principal_diagnosis'):
                other_codes.append({
                    'code': diagnostic_code, 
                    'poa_indicator': claim_data.get(poa_field, '')
                })

        patient_reason_codes = Reveleer837IMapper._build_patient_reason_codes(claim_data)
        admitting_diagnosis = Reveleer837IMapper._build_admitting_diagnosis(claim_data)

        # Build principal procedure (BBR) - situational when procedure data is available
        principal_procedure = None
        principal_procedure_code = claim_data.get('principal_procedure_code')
        principal_procedure_date = claim_data.get('principal_procedure_date')
        
        if principal_procedure_code:
            principal_procedure = {
                'usage': 'W',
                'code': principal_procedure_code,
                'date': str(principal_procedure_date).replace('-', '') if principal_procedure_date else ''
            }
        else:
            principal_procedure = {
                'usage': 'N/U',
                'code': '',
                'date': ''
            }

        # Build value codes (BE) - situational when value data is available
        value_codes = []
        for i in range(1, 5):  # value_code1 through value_code4
            value_code = claim_data.get(f'value_code{i}')
            value_amount = claim_data.get(f'value_amount{i}')
            
            # Only add if BOTH code AND amount are present and non-empty
            if value_code and value_amount and str(value_code).strip() and str(value_amount).strip():
                value_codes.append({
                    'code': str(value_code).strip(),
                    'amount': str(value_amount).strip()
                })

        return {
            'principal_diagnosis': {
                'usage': 'R' if claim_data.get('principal_diagnosis') else 'N/U',
                'code': claim_data.get('principal_diagnosis', ''),
                'poa_indicator': claim_data.get('principal_diagnosis_poa', '')
            },
            'admitting_diagnosis': admitting_diagnosis,
            'principal_procedure': principal_procedure,
            'patient_reason_for_visit': {
                'usage': 'W' if patient_reason_codes else 'N/U',
                'codes': patient_reason_codes
            },
            'other_diagnosis_codes': {
                'usage': 'W' if other_codes else 'N/U',
                'codes': other_codes
            },
            'value_codes': {
                'usage': 'W' if value_codes else 'N/U',  # Will be N/U if list is empty
                'codes': value_codes
            },
            'drg_information': {
                'usage': 'W' if claim_data.get('drg_code') else 'N/U',
                'code': claim_data.get('drg_code', '')
            }
        }

    @staticmethod
    def _map_procedure_segments(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map procedure-related segments"""
        # Build other procedures list
        procedure_codes = []
        for i in range(1, 13):
            code_field = f'other_procedure_code{i}'
            date_field = f'other_procedure_date{i}'
            if claim_data.get(code_field):
                procedure_codes.append({
                    'code': claim_data.get(code_field, ''),
                    'date': str(claim_data.get(date_field, '')).replace('-', '') if claim_data.get(date_field) else ''
                })

        return {
            'principal_procedure': {
                'usage': 'W' if claim_data.get('principal_procedure') else 'N/U',
                'code': claim_data.get('principal_procedure', ''),
                'date': str(claim_data.get('principal_procedure_date', '')).replace('-', '') if claim_data.get('principal_procedure_date') else ''
            },
            'other_procedures': {
                'usage': 'W' if any([claim_data.get('other_procedure_code1'), claim_data.get('other_procedure_code2')]) else 'N/U',
                'codes': procedure_codes
            }
        }

    @staticmethod
    def _map_code_segments(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map various code segments (occurrence, value, condition, treatment, etc.)"""
        # Build patient reason codes
        patient_reason_codes = []
        for i in range(1, 4):
            code_field = f'patient_reason_code{i}'
            if claim_data.get(code_field):
                patient_reason_codes.append({'code': claim_data.get(code_field, '')})

        # Build external cause codes
        external_cause_codes = []
        for i in range(1, 13):
            code_field = f'external_cause_code{i}'
            poa_field = f'external_cause_poa{i}'
            if claim_data.get(code_field):
                external_cause_codes.append({
                    'code': claim_data.get(code_field, ''),
                    'poa_indicator': claim_data.get(poa_field, '')
                })

        return {
            'patient_reason_codes': {
                'usage': 'W' if patient_reason_codes else 'N/U',
                'codes': patient_reason_codes
            },
            'external_cause_codes': {
                'usage': 'W' if external_cause_codes else 'N/U',
                'codes': external_cause_codes
            },
            'occurrence_span_codes': {
                'usage': 'N/U',
                'codes': []
            }
        }

    @staticmethod
    def _build_occurrence_codes(claim_data: Dict[str, Any]) -> list:
        """Build occurrence codes from claim data."""
        codes = []
        for i in range(1, 9):
            code_field = f'occurrence_code{i}'
            date_field = f'occurrence_date{i}'
            if claim_data.get(code_field):
                codes.append({
                    'code': claim_data.get(code_field, ''),
                    'date': str(claim_data.get(date_field, '')).replace('-', '') if claim_data.get(date_field) else ''
                })
        return codes

    @staticmethod
    def _build_value_codes(claim_data: Dict[str, Any]) -> list:
        """Build value codes, cleaning A0 ZIP amounts and adding A0 from 054x revenue codes."""
        value_codes = []
        has_a0 = False
        for i in range(1, 13):
            code_field = f'value_code{i}'
            amount_field = f'value_amount{i}'
            if not claim_data.get(code_field):
                continue
            code = claim_data.get(code_field, '')
            amount = claim_data.get(amount_field, '')
            if str(code).strip() == 'A0':
                has_a0 = True
                amount = Reveleer837IMapper._format_postal_code(str(amount).replace('.0', ''))
            value_codes.append({'code': code, 'amount': amount})

        if not has_a0:
            Reveleer837IMapper._maybe_add_a0_from_revenue(claim_data, value_codes)

        return value_codes

    @staticmethod
    def _maybe_add_a0_from_revenue(claim_data: Dict[str, Any], value_codes: list) -> None:
        """Append A0 value code if any revenue line has a 054x code and ZIP is available."""
        revenue_lines = claim_data.get('revenue_lines_json', []) or claim_data.get('revenue_lines', [])
        has_054x = any(
            str(line.get('revenue_code', '')).replace('.0', '').zfill(4).startswith('054')
            for line in (revenue_lines or [])
        )
        if not has_054x:
            return
        cleaned_zip = Reveleer837IMapper._format_postal_code(claim_data.get('service_facility_zip_code', ''))
        if cleaned_zip:
            value_codes.append({'code': 'A0', 'amount': cleaned_zip})

    @staticmethod
    def _map_occurrence_and_value_codes(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map occurrence codes and value codes"""
        occurrence_codes = Reveleer837IMapper._build_occurrence_codes(claim_data)
        value_codes = Reveleer837IMapper._build_value_codes(claim_data)

        return {
            'occurrence_codes': {
                'usage': 'W' if occurrence_codes else 'N/U',
                'codes': occurrence_codes
            },
            'value_codes': {
                'usage': 'W' if value_codes else 'N/U',
                'codes': value_codes
            }
        }

    @staticmethod
    def _map_condition_and_treatment_codes(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map condition codes and treatment codes"""
        # Build condition codes
        condition_codes = []
        for i in range(1, 13):
            code_field = f'condition_code{i}'
            if claim_data.get(code_field):
                condition_codes.append({'code': claim_data.get(code_field, '')})

        # Build treatment codes
        treatment_codes = []
        for i in range(1, 13):
            code_field = f'treatment_code{i}'
            if claim_data.get(code_field):
                treatment_codes.append({'code': claim_data.get(code_field, '')})

        return {
            'condition_codes': {
                'usage': 'W' if condition_codes else 'N/U',
                'codes': condition_codes
            },
            'treatment_codes': {
                'usage': 'W' if treatment_codes else 'N/U',
                'codes': treatment_codes
            }
        }

    @staticmethod
    def _map_clinical_and_legacy_data(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map clinical information and legacy fields"""
        return {
            'clinical_info': {
                'related_to_employment': claim_data.get('related_to_employment', ''),
                'related_to_auto': claim_data.get('related_to_auto', ''),
                'related_to_accident': claim_data.get('related_to_accident', ''),
                'related_to_another_party': claim_data.get('related_to_another_party', ''),
                'accident_date': claim_data.get('accident_date', ''),
                'current_illness_date': claim_data.get('current_illness_date', ''),
                'initial_treatment_date': claim_data.get('initial_treatment_date', ''),
                'last_seen_date': claim_data.get('last_seen_date', ''),
                'onset_similar_illness_date': claim_data.get('onset_similar_illness_date', '')
            },
            'revenue_lines': claim_data.get('revenue_lines_json', []),
            'revenue_line_count': claim_data.get('revenue_line_count', 0),
            'total_billed_amount': claim_data.get('total_billed_amount', 0),
            'legacy_fields': {
                'claim_id': claim_data.get('claim_id', ''),
                'claim_type': claim_data.get('claim_type', ''),
                'claim_status': claim_data.get('claim_status', ''),
                'batch_number': claim_data.get('batch_number', ''),
                'batch_seq': claim_data.get('batch_seq', ''),
                'admission_date': claim_data.get('admission_date', ''),
                'admission_hour': claim_data.get('admission_hour', ''),
                'type_of_admission': claim_data.get('type_of_admission', ''),
                'admission_source': claim_data.get('admission_source', ''),
                'discharge_date': claim_data.get('discharge_date', ''),
                'discharge_hour': claim_data.get('discharge_hour', ''),
                'drg_code': claim_data.get('drg_code', ''),
                'drg_quantity': claim_data.get('drg_quantity', ''),
                'type_of_bill': claim_data.get('type_of_bill', ''),  # Raw field name from query
                'statement_from_date': claim_data.get('statement_from_date', ''),
                'statement_thru_date': claim_data.get('statement_thru_date', ''),
                'service_date': claim_data.get('service_date', ''),
                'service_thru': claim_data.get('service_thru', ''),
                'received_date': claim_data.get('received_date', ''),
                'processed_date': claim_data.get('processed_date', ''),
                'provider_id': claim_data.get('provider_id', ''),
                'payee_id': claim_data.get('payee_id', ''),
                'subscriber_id': claim_data.get('subscriber_id', ''),
                'member_seq': claim_data.get('member_seq', ''),
                'beneficiary_id': claim_data.get('beneficiary_id', ''),
                'patient_account': claim_data.get('patient_account', ''),
                'payor_id': claim_data.get('payor_id', '')
            }
        }

    @staticmethod
    def _map_provider_segments(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map provider information segments"""
        return {
            'referring_provider': Reveleer837IMapper._map_referring_provider(claim_data),
            'rendering_provider': Reveleer837IMapper._map_rendering_provider(claim_data),
            'service_facility': Reveleer837IMapper._map_service_facility_provider(claim_data),
            'supervising_provider': Reveleer837IMapper._map_supervising_provider(claim_data),
            'ambulance_pickup': Reveleer837IMapper._map_ambulance_pickup(claim_data),
            'ambulance_dropoff': Reveleer837IMapper._map_ambulance_dropoff(claim_data),
            'secondary_insurance': Reveleer837IMapper._map_secondary_insurance(claim_data)
        }

    @staticmethod
    def _correct_procedure_code(revenue_code: str, procedure_code: str, claim_number: str) -> str:
        """Correct faulty procedure codes where revenue_code == procedure_code using CSV lookup."""
        if not (revenue_code and procedure_code):
            return procedure_code
        if revenue_code != str(procedure_code).replace('.0', '').zfill(4):
            return procedure_code
        lookup = Reveleer837IMapper._load_procedure_code_lookup()
        faulty_stripped = str(procedure_code).replace('.0', '').lstrip('0') or '0'
        corrected = lookup.get((str(claim_number).strip(), faulty_stripped))
        if corrected:
            logger.info('Corrected procedure_code for claim %s: %s -> %s', claim_number, procedure_code, corrected)
            return corrected
        return procedure_code

    @staticmethod
    def _get_modifiers(line: Dict[str, Any]) -> tuple:
        """Extract modifier values from a service line."""
        mods = line.get('modifiers') or [None, None, None, None]
        return tuple(mods[i] if i < len(mods) else '' for i in range(4))

    @staticmethod
    def _build_service_line_basic_segments(line: Dict[str, Any], idx: int, has_essential_data: bool, claim_number: str = '') -> Dict[str, Any]:
        """Build basic service line segments (LX, SV2)"""
        revenue_code = str(line.get('revenue_code', '')).replace('.0', '') if line.get('revenue_code') else ''
        # Pad revenue code with leading zeros to make it 4 characters
        if revenue_code and len(revenue_code) < 4:
            revenue_code = revenue_code.zfill(4)
        
        charge_amount = line.get('charge_amount', 0)
        procedure_code = Reveleer837IMapper._correct_procedure_code(revenue_code, line.get('procedure_code', ''), claim_number)
        
        # Determine procedure code qualifier based on procedure code
        # Use HP for procedure codes 0022 and 0023, otherwise use HC
        procedure_qualifier = 'HP' if procedure_code in ['0022', '0023'] else 'HC'
        mod1, mod2, mod3, mod4 = Reveleer837IMapper._get_modifiers(line)
        
        return {
            'lx': {
                'usage': 'R' if has_essential_data else 'N/U',
                'assigned_number': idx + 1
            },
            'sv2': {
                'usage': 'R' if has_essential_data else 'N/U',
                'revenue_code': revenue_code,
                'procedure_code': procedure_code,
                'procedure_qualifier': procedure_qualifier,
                'modifier_1': mod1 or '',
                'modifier_2': mod2 or '',
                'modifier_3': mod3 or '',
                'modifier_4': mod4 or '',
                'description': line.get('procedure_description', ''),
                'charge_amount': charge_amount,
                'unit_basis_code': line.get('unit_basis_code', 'UN'),
                'unit_count': Reveleer837IMapper._safe_abs_units(line.get('units', 1)),
                'monetary_amount': line.get('monetary_amount', ''),
                'rate': line.get('room_rate', ''),
                'facility_code': line.get('place_of_service', ''),
                'hcpcs_modifier1': mod1 or '',
                'hcpcs_modifier2': mod2 or '',
                'hcpcs_modifier3': mod3 or '',
                'hcpcs_modifier4': mod4 or '',
                'national_drug_code': line.get('national_drug_code', ''),
                'national_drug_quantity': line.get('national_drug_quantity', ''),
                'national_drug_unit_of_measure': line.get('national_drug_unit_of_measure', ''),
                'diagnosis_code_pointer': line.get('diagnosis_pointer', ''),
                'line_note_text': line.get('line_note_text', '')
            }
        }

    @staticmethod
    def _build_service_line_reference_segments(line: Dict[str, Any]) -> Dict[str, Any]:
        """Build service line reference segments (PWK, DTP, REF)"""
        return {
            'pwk': {
                'usage': 'W' if line.get('report_type_code') or line.get('identification_code') else 'N/U',
                'report_type_code': line.get('report_type_code', 'IR'),
                'transmission_code': line.get('transmission_code', 'EM'),
                'identification_code_qualifier': line.get('identification_code_qualifier', ''),
                'identification_code': line.get('identification_code', '')
            },
            'dtp': {
                'usage': 'W' if line.get('service_date') else 'N/U',
                'qualifier': '472',
                'format_qualifier': 'D8',
                'date': str(line.get('service_date', '')).replace('-', '') if line.get('service_date') else ''
            },
            'ref': {
                'usage': 'W' if line.get('line_item_control_number') else 'N/U',
                'qualifier': '6R',
                'id': line.get('line_item_control_number', '')
            },
            'ref_repriced': {
                'usage': 'W' if line.get('repriced_reference_number') else 'N/U',
                'qualifier': '9B',
                'id': line.get('repriced_reference_number', '')
            },
            'ref_adjusted': {
                'usage': 'W' if line.get('adjusted_repriced_reference_number') else 'N/U',
                'qualifier': '9D',
                'id': line.get('adjusted_repriced_reference_number', '')
            }
        }

    @staticmethod
    def _build_service_line_amount_segments(line: Dict[str, Any]) -> Dict[str, Any]:
        """Build service line amount segments (AMT, NTE, HCP)"""
        return {
            'amt_service_tax': {
                'usage': 'W' if line.get('amt_gt_service_tax_amount') and float(line.get('amt_gt_service_tax_amount', 0)) > 0 else 'N/U',
                'qualifier': 'GT',
                'amount': line.get('amt_gt_service_tax_amount', '')
            },
            'amt_facility_tax': {
                'usage': 'W' if line.get('facility_tax_amount') else 'N/U',
                'qualifier': 'N8',
                'amount': line.get('facility_tax_amount', '')
            },
            'nte': {
                'usage': 'W' if line.get('third_party_notes') else 'N/U',
                'code': 'TPO',
                'text': line.get('third_party_notes', '')
            },
            'hcp': {
                'usage': 'W' if (line.get('pricing_methodology') or line.get('repriced_allowed_amount')) else 'N/U',
                'pricing_methodology': line.get('pricing_methodology', ''),
                'repriced_allowed_amount': line.get('repriced_allowed_amount', ''),
                'repriced_saving_amount': line.get('repriced_saving_amount', ''),
                'repricing_org_id': line.get('repricing_org_id', ''),
                'per_diem_amount': line.get('per_diem_amount', ''),
                'apg_code': line.get('apg_code', ''),
                'apg_amount': line.get('apg_amount', ''),
                'product_service_id': line.get('product_service_id', ''),
                'id_qualifier': line.get('id_qualifier', ''),
                'procedure_code': line.get('procedure_code', ''),
                'unit_basis_code': line.get('unit_basis_code', ''),
                'unit_count': line.get('unit_count', ''),
                'reject_reason': line.get('reject_reason', ''),
                'policy_compliance': line.get('policy_compliance', ''),
                'exception_code': line.get('exception_code', '')
            }
        }

    @staticmethod
    def _build_cas_segments(line: Dict[str, Any]) -> list:
        """Build CAS adjustment segments from service line data."""
        cas_config = [
            ('cas_co_contractual_adjustment', 'CO', '45'),
            ('cas_pr_patient_responsibility', 'PR', '1'),
            ('cas_oa_other_adjustments', 'OA', '23'),
        ]
        segments = []
        for field, group_code, reason_code in cas_config:
            amount = line.get(field, 0)
            if amount and float(amount) > 0:
                segments.append({
                    'group_code': group_code,
                    'reason_code': reason_code,
                    'amount': amount,
                    'quantity': None
                })
        return segments

    @staticmethod
    def _build_service_line_payment_segments(line: Dict[str, Any], claim_number: str = '') -> Dict[str, Any]:
        """Build service line payment segments (SVD, DTP_LINE, CAS, AMT, CRC)"""
        paid_amount = line.get('paid_amount')
        has_paid_amount = paid_amount is not None
        revenue_code = str(line.get('revenue_code', '')).replace('.0', '') if line.get('revenue_code') else ''
        if revenue_code and len(revenue_code) < 4:
            revenue_code = revenue_code.zfill(4)
        
        procedure_code = Reveleer837IMapper._correct_procedure_code(revenue_code, line.get('procedure_code', ''), claim_number)
        procedure_qualifier = 'HP' if procedure_code in ['0022', '0023'] else 'HC'
        
        cas_segments = Reveleer837IMapper._build_cas_segments(line)
        has_cas_data = bool(cas_segments)
        
        amt_eaf_amount = line.get('amt_eaf_remaining_patient_liability', 0)
        has_amt_data = bool(amt_eaf_amount and float(amt_eaf_amount) > 0)
        mod1, mod2, mod3, mod4 = Reveleer837IMapper._get_modifiers(line)
        
        return {
            'svd': {
                'usage': 'W' if has_paid_amount else 'N/U',
                'paid_amount': paid_amount,
                'procedure_code': procedure_code,
                'procedure_qualifier': procedure_qualifier,
                'submitted_charge': line.get('charge_amount', ''),
                'line_number': line.get('line_number', ''),
                'unit_count': Reveleer837IMapper._safe_abs_units(line.get('units', 1)),
                'modifier_1': mod1 or '',
                'modifier_2': mod2 or '',
                'modifier_3': mod3 or '',
                'modifier_4': mod4 or '',
                'revenue_code': revenue_code
            },
            'dtp_line': {
                'usage': 'W' if line.get('service_thru') else 'N/U',
                'date': str(line.get('service_thru', '')).replace('-', '') if line.get('service_thru') else ''
            },
            'cas_segments': cas_segments,
            'cas': {
                'usage': 'W' if has_cas_data else 'N/U',
                'segments': cas_segments,
                'total_segments': len(cas_segments)
            },
            'amt': {
                'usage': 'W' if has_amt_data else 'N/U',
                'qualifier': 'EAF',
                'amount': amt_eaf_amount
            },
            'crc': {
                'usage': 'W' if line.get('condition_code') else 'N/U',
                'category': line.get('condition_category', ''),
                'code': line.get('condition_code', '')
            }
        }

    @staticmethod
    def _build_service_line_raw_data(line: Dict[str, Any]) -> Dict[str, Any]:
        """Build service line raw data section"""
        return {
            'raw_data': {
                'line_id': line.get('line_id', ''),
                'description': line.get('description', ''),
                'allowed_amount': line.get('allowed_amount', ''),
                'patient_responsibility': line.get('patient_responsibility', ''),
                'deductible': line.get('deductible', ''),
                'copayment': line.get('copayment', ''),
                'coinsurance': line.get('coinsurance', ''),
                'status_code': line.get('status_code', ''),
                'authorization_number': line.get('authorization_number', ''),
                'referral_number': line.get('referral_number', ''),
                'days': line.get('days', ''),
                'non_covered_charges': line.get('non_covered_charges', ''),
                'rendering_provider_id': line.get('rendering_provider_id', ''),
                'service_facility_id': line.get('service_facility_id', ''),
                'ordering_provider_id': line.get('ordering_provider_id', '')
            }
        }

    @staticmethod
    def _build_single_service_line(line: Dict[str, Any], idx: int, claim_number: str = '') -> Dict[str, Any]:
        """Build a complete service line from revenue line data"""
        # Validate essential service line data
        line_number = line.get('line_number')
        has_essential_data = bool(line_number)
        
        # Build service line by combining all segments
        service = {}
        service.update(Reveleer837IMapper._build_service_line_basic_segments(line, idx, has_essential_data, claim_number))
        service.update(Reveleer837IMapper._build_service_line_reference_segments(line))
        service.update(Reveleer837IMapper._build_service_line_amount_segments(line))
        service.update(Reveleer837IMapper._build_service_line_payment_segments(line, claim_number))
        service.update(Reveleer837IMapper._build_service_line_raw_data(line))
        
        return service

    @staticmethod
    def _build_default_service_line(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Build a default service line when no revenue lines exist"""
        default_revenue_code = claim_data.get('default_revenue_code', '0001')
        # Pad revenue code with leading zeros to make it 4 characters
        if default_revenue_code and len(default_revenue_code) < 4:
            default_revenue_code = default_revenue_code.zfill(4)
        
        default_charge_amount = claim_data.get('claim_total_charge_amount', 0)
        has_default_data = bool(default_revenue_code and default_charge_amount)
        
        return {
            'lx': {
                'usage': 'R' if has_default_data else 'N/U',
                'assigned_number': 1
            },
            'sv2': {
                'usage': 'R' if has_default_data else 'N/U',
                'revenue_code': default_revenue_code,
                'procedure_code': '',
                'charge_amount': default_charge_amount,
                'unit_count': 1,
                'rate': None,
                'facility_code': None
            },
            'ref': {'usage': 'N/U', 'id': ''},
            'dtp': {
                'usage': 'R',
                'date': str(claim_data.get('dtp_from_date', '')).replace('-', '') if claim_data.get('dtp_from_date') else ''
            },
            'svd': {'usage': 'N/U', 'payer_id': '', 'paid_amount': '', 'procedure_code': '', 'submitted_charge': '', 'line_number': ''},
            'dtp_line': {'usage': 'N/U', 'date': ''},
            'cas': {'usage': 'N/U', 'group_code': '', 'reason_code': '', 'amount': ''},
            'amt': {'usage': 'N/U', 'qualifier': '', 'amount': ''},
            'crc': {'usage': 'N/U', 'category': '', 'code': ''}
        }

    @staticmethod
    def _map_services(claim_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Map service line information (2400 segment group)"""
        # Get revenue lines from API response
        revenue_lines = claim_data.get('revenue_lines_json', []) or claim_data.get('revenue_lines', [])
        
        claim_number = str(claim_data.get('claim_number', '')).strip()
        services = []
        for idx, line in enumerate(revenue_lines):
            service = Reveleer837IMapper._build_single_service_line(line, idx, claim_number)
            services.append(service)
        
        # If no revenue lines, create a default service line
        if not services:
            default_service = Reveleer837IMapper._build_default_service_line(claim_data)
            services.append(default_service)
        
        return services
    
    @staticmethod
    def _map_sup_nm1(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map supervising provider name information"""
        last_name = claim_data.get('supervising_provider_last_name', '')
        first_name = claim_data.get('supervising_provider_first_name', '')
        npi = claim_data.get('supervising_provider_npi', '')
        has_data = bool(last_name or first_name or npi)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'last': Reveleer837IMapper._clean_name_field(last_name),
            'first': Reveleer837IMapper._clean_name_field(first_name),
            'middle': Reveleer837IMapper._clean_name_field(claim_data.get('supervising_provider_middle_name', '')),
            'prefix': Reveleer837IMapper._clean_name_field(claim_data.get('supervising_provider_prefix', '')),
            'suffix': Reveleer837IMapper._clean_name_field(claim_data.get('supervising_provider_suffix', '')),
            'npi': npi
        }
    
    @staticmethod
    def _map_sup_prv(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map supervising provider information"""
        specialty = claim_data.get('supervising_provider_specialty', '')
        has_data = bool(specialty)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'specialty': specialty
        }
    
    @staticmethod
    def _map_sup_ref(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map supervising provider reference"""
        ref_id = claim_data.get('supervising_provider_ref_id', '')
        has_data = bool(ref_id)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'id': ref_id
        }
    
    @staticmethod
    def _map_sup_per(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map supervising provider contact person"""
        contact_name = claim_data.get('supervising_provider_contact_name', '')
        contact_phone = claim_data.get('supervising_provider_contact_phone', '')
        has_data = bool(contact_name or contact_phone)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'name': Reveleer837IMapper._clean_name_field(contact_name),
            'phone': contact_phone
        }
    
    @staticmethod
    def _map_amb_pickup_nm1(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map ambulance pickup name information"""
        pickup_name = claim_data.get('ambulance_pickup_name', '')
        pickup_npi = claim_data.get('ambulance_pickup_npi', '')
        has_data = bool(pickup_name or pickup_npi)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'name': Reveleer837IMapper._clean_name_field(pickup_name),
            'npi': pickup_npi
        }
    
    @staticmethod
    def _map_amb_pickup_n3(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map ambulance pickup address"""
        address_line1 = claim_data.get('ambulance_pickup_address_line1', '')
        address_line2 = claim_data.get('ambulance_pickup_address_line2', '')
        has_data = bool(address_line1 or address_line2)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'address_line1': Reveleer837IMapper._clean_address_field(address_line1),
            'address_line2': Reveleer837IMapper._clean_address_field(address_line2)
        }
    
    @staticmethod
    def _map_amb_pickup_n4(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map ambulance pickup location"""
        city = claim_data.get('ambulance_pickup_city', '')
        state = claim_data.get('ambulance_pickup_state', '')
        postal_code = Reveleer837IMapper._format_postal_code(claim_data.get('ambulance_pickup_postal_code', ''))
        has_data = bool(city or state or postal_code)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'city': Reveleer837IMapper._clean_address_field(city),
            'state': Reveleer837IMapper._clean_address_field(state),
            'postal_code': postal_code
        }
    
    @staticmethod
    def _map_amb_dropoff_nm1(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map ambulance dropoff name information"""
        dropoff_name = claim_data.get('ambulance_dropoff_name', '')
        dropoff_npi = claim_data.get('ambulance_dropoff_npi', '')
        has_data = bool(dropoff_name or dropoff_npi)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'name': Reveleer837IMapper._clean_name_field(dropoff_name),
            'npi': dropoff_npi
        }
    
    @staticmethod
    def _map_amb_dropoff_n3(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map ambulance dropoff address"""
        address_line1 = claim_data.get('ambulance_dropoff_address_line1', '')
        address_line2 = claim_data.get('ambulance_dropoff_address_line2', '')
        has_data = bool(address_line1 or address_line2)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'address_line1': Reveleer837IMapper._clean_address_field(address_line1),
            'address_line2': Reveleer837IMapper._clean_address_field(address_line2)
        }
    
    @staticmethod
    def _map_amb_dropoff_n4(claim_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map ambulance dropoff location"""
        city = claim_data.get('ambulance_dropoff_city', '')
        state = claim_data.get('ambulance_dropoff_state', '')
        postal_code = Reveleer837IMapper._format_postal_code(claim_data.get('ambulance_dropoff_postal_code', ''))
        has_data = bool(city or state or postal_code)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'city': Reveleer837IMapper._clean_address_field(city),
            'state': Reveleer837IMapper._clean_address_field(state),
            'postal_code': postal_code
        }
    
    @staticmethod
    def _map_other_procedures(claim_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Map other procedures by combining procedure codes and dates into objects.
        
        Uses individual procedure code fields from enhanced query.
        """
        mapped_procedures = []
        
        # Check each individual procedure code field from enhanced query
        procedure_fields = [
            ('other_procedure_code1', 'other_procedure_date1'),
            ('other_procedure_code2', 'other_procedure_date2'),
            ('other_procedure_code3', 'other_procedure_date3'),
            ('other_procedure_code4', 'other_procedure_date4'),
            ('other_procedure_code5', 'other_procedure_date5')
        ]
        
        for code_field, date_field in procedure_fields:
            proc_code = claim_info.get(code_field)
            proc_date = claim_info.get(date_field)
            
            if proc_code:
                mapped_procedures.append({
                    'code': proc_code,
                    'date': proc_date
                })
        
        return mapped_procedures
    
    @staticmethod
    def _map_occurrence_codes(claim_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Map occurrence codes by combining codes and dates into objects.
        
        Uses individual occurrence code fields from enhanced query.
        """
        mapped_occurrences = []
        
        # Check each individual occurrence code field from enhanced query
        occurrence_fields = [

            ('occurrence_code1', 'occurrence_date1'),
            ('occurrence_code2', 'occurrence_date2'),
            ('occurrence_code3', 'occurrence_date3'),
            ('occurrence_code4', 'occurrence_date4')
        ]
        
        for code_field, date_field in occurrence_fields:
            occ_code = claim_info.get(code_field)
            occ_date = claim_info.get(date_field)
            
            if occ_code:
                mapped_occurrences.append({
                    'code': occ_code,
                    'date': occ_date
                })
        
        # Handle occurrence span code separately
        span_code = claim_info.get('occurrence_span_code')
        span_from = claim_info.get('occurrence_span_from')
        span_thru = claim_info.get('occurrence_span_thru')
        
        if span_code:
            mapped_occurrences.append({
                'code': span_code,
                'from_date': span_from,
                'thru_date': span_thru,
                'type': 'span'
            })
        
        return mapped_occurrences
    
    @staticmethod
    def _map_value_codes(claim_info: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Map value codes by combining codes and amounts into objects.
        
        Uses individual value code fields from enhanced query.
        """
        mapped_values = []
        
        # Check each individual value code field from enhanced query
        value_fields = [
            ('value_code1', 'value_amount1'),
            ('value_code2', 'value_amount2'),
            ('value_code3', 'value_amount3'),
            ('value_code4', 'value_amount4')
        ]
        
        for code_field, amount_field in value_fields:
            val_code = claim_info.get(code_field)
            val_amount = claim_info.get(amount_field)
            
            if val_code:
                mapped_values.append({
                    'code': val_code,
                    'amount': val_amount
                })
        
        return mapped_values
    
    @staticmethod
    def _map_referring_provider(claim_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map referring provider information.
        
        Returns provider structure with W usage if data is available, N/U otherwise.
        """
        last_name = claim_info.get('referring_provider_last_name', '')
        first_name = claim_info.get('referring_provider_first_name', '')
        npi = claim_info.get('referring_provider_npi', '')
        has_data = bool(last_name or first_name or npi)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'first_name': Reveleer837IMapper._clean_name_field(first_name),
            'last_name': Reveleer837IMapper._clean_name_field(last_name),
            'middle_name': Reveleer837IMapper._clean_name_field(claim_info.get('referring_provider_middle_name', '')),
            'npi': npi,
            'taxonomy_code': claim_info.get('referring_provider_taxonomy_code', ''),
            'license_number': claim_info.get('referring_provider_license_number', ''),
            'organization_name': Reveleer837IMapper._clean_name_field(claim_info.get('referring_provider_organization_name', ''))
        }
    
    @staticmethod
    def _map_rendering_provider(claim_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map rendering provider information.
        
        Returns provider structure with W usage if data is available, N/U otherwise.
        """
        last_name = claim_info.get('rendering_provider_last_name', '')
        first_name = claim_info.get('rendering_provider_first_name', '')
        npi = claim_info.get('rendering_provider_npi', '')
        has_data = bool(last_name or first_name or npi)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'first_name': Reveleer837IMapper._clean_name_field(first_name),
            'last_name': Reveleer837IMapper._clean_name_field(last_name),
            'middle_name': Reveleer837IMapper._clean_name_field(claim_info.get('rendering_provider_middle_name', '')),
            'npi': npi,
            'taxonomy_code': claim_info.get('rendering_provider_taxonomy_code', ''),
            'license_number': claim_info.get('rendering_provider_license_number', ''),
            'organization_name': Reveleer837IMapper._clean_name_field(claim_info.get('rendering_provider_organization_name', ''))
        }
    
    @staticmethod
    def _map_service_facility_provider(claim_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map service facility provider information.
        
        Uses available fields from enhanced query: service_facility_name and service_facility_npi.
        Sets usage based on whether any data is available and different from billing provider.
        """
        facility_name = claim_info.get('service_facility_name', '')
        facility_npi = str(claim_info.get('service_facility_npi', '')).replace('.0', '') if claim_info.get('service_facility_npi') else ''
        
        # Get billing provider data for comparison
        billing_provider_data = Reveleer837IMapper._extract_billing_provider_data(claim_info)
        
        # Check if facility data is different from billing provider
        has_data = bool(facility_name or facility_npi)
        is_different_from_billing = not Reveleer837IMapper._are_provider_data_identical(billing_provider_data, claim_info)
        
        # Only use service facility if it has data AND is different from billing provider
        usage = 'W' if (has_data and is_different_from_billing) else 'N/U'
        
        return {
            'usage': usage,
            'organization_name': Reveleer837IMapper._clean_name_field(facility_name),
            'npi': facility_npi,
            'address_line1': claim_info.get('service_facility_address_line1', ''),
            'address_line2': claim_info.get('service_facility_address_line2', ''),
            'city': Reveleer837IMapper._clean_address_field(claim_info.get('service_facility_city', '')),
            'state': Reveleer837IMapper._clean_address_field(claim_info.get('service_facility_state', '')),
            'zip_code': Reveleer837IMapper._format_postal_code(claim_info.get('service_facility_zip_code', '')),
            'country_code': 'US',
            'license_number': claim_info.get('service_facility_license_number', ''),
            'taxonomy_code': claim_info.get('service_facility_taxonomy_code', '')
        }
    
    @staticmethod
    def _map_supervising_provider(claim_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map supervising provider information.
        
        Returns provider structure with W usage if data is available, N/U otherwise.
        """
        last_name = claim_info.get('supervising_provider_last_name', '')
        first_name = claim_info.get('supervising_provider_first_name', '')
        npi = claim_info.get('supervising_provider_npi', '')
        has_data = bool(last_name or first_name or npi)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'first_name': Reveleer837IMapper._clean_name_field(first_name),
            'last_name': Reveleer837IMapper._clean_name_field(last_name),
            'middle_name': Reveleer837IMapper._clean_name_field(claim_info.get('supervising_provider_middle_name', '')),
            'npi': npi,
            'taxonomy_code': claim_info.get('supervising_provider_taxonomy_code', ''),
            'license_number': claim_info.get('supervising_provider_license_number', ''),
            'organization_name': Reveleer837IMapper._clean_name_field(claim_info.get('supervising_provider_organization_name', ''))
        }
    
    @staticmethod
    def _map_ambulance_pickup(claim_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map ambulance pickup location information.
        
        Returns structure with W usage if data is available, N/U otherwise.
        """
        organization_name = claim_info.get('ambulance_pickup_organization_name', '')
        npi = claim_info.get('ambulance_pickup_npi', '')
        address_line1 = claim_info.get('ambulance_pickup_address_line1', '')
        has_data = bool(organization_name or npi or address_line1)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'organization_name': Reveleer837IMapper._clean_name_field(organization_name),
            'npi': npi,
            'address_line1': address_line1,
            'address_line2': claim_info.get('ambulance_pickup_address_line2', ''),
            'city': Reveleer837IMapper._clean_address_field(claim_info.get('ambulance_pickup_city', '')),
            'state': Reveleer837IMapper._clean_address_field(claim_info.get('ambulance_pickup_state', '')),
            'zip_code': Reveleer837IMapper._format_postal_code(claim_info.get('ambulance_pickup_zip_code', '')),
            'country_code': 'US',
            'license_number': claim_info.get('ambulance_pickup_license_number', '')
        }
    
    @staticmethod
    def _map_ambulance_dropoff(claim_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map ambulance dropoff location information.
        
        Returns structure with W usage if data is available, N/U otherwise.
        """
        organization_name = claim_info.get('ambulance_dropoff_organization_name', '')
        npi = claim_info.get('ambulance_dropoff_npi', '')
        address_line1 = claim_info.get('ambulance_dropoff_address_line1', '')
        has_data = bool(organization_name or npi or address_line1)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'organization_name': Reveleer837IMapper._clean_name_field(organization_name),
            'npi': npi,
            'address_line1': address_line1,
            'address_line2': claim_info.get('ambulance_dropoff_address_line2', ''),
            'city': Reveleer837IMapper._clean_address_field(claim_info.get('ambulance_dropoff_city', '')),
            'state': Reveleer837IMapper._clean_address_field(claim_info.get('ambulance_dropoff_state', '')),
            'zip_code': Reveleer837IMapper._format_postal_code(claim_info.get('ambulance_dropoff_zip_code', '')),
            'country_code': 'US',
            'license_number': claim_info.get('ambulance_dropoff_license_number', '')
        }
    
    @staticmethod
    def _map_secondary_insurance(claim_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map secondary insurance information.
        
        Returns structure with W usage if data is available, N/U otherwise.
        """
        group_number = claim_info.get('secondary_group_number', '')
        payer_name = claim_info.get('secondary_payer_name', '')
        subscriber_id = claim_info.get('secondary_subscriber_id')
        has_data = bool(subscriber_id)
        
        return {
            'usage': 'W' if has_data else 'N/U',
            'group_number': group_number,
            'group_name': claim_info.get('secondary_group_name', ''),
            'insurance_type_code': '12',
            'coordination_benefits': claim_info.get('secondary_coordination_benefits', ''),
            'assignment_indicator': 'Y',
            'release_indicator': 'Y',
            'total_claim_charge': claim_info.get('paid_amount', '0.00'),
            'payer_id': claim_info.get('secondary_payer_id', ''),
            'payer_name': payer_name,
            'subscriber_id': subscriber_id,
            'policy_number': claim_info.get('secondary_policy_number', ''),
            'last_name': Reveleer837IMapper._clean_name_field(claim_info.get('subscriber_last_name', '') or ''),
            'first_name': Reveleer837IMapper._clean_name_field(claim_info.get('subscriber_first_name', '') or ''),
            'middle_name': Reveleer837IMapper._clean_name_field(claim_info.get('subscriber_middle_name', '') or '')
        }
    
    @staticmethod
    def _are_provider_data_identical(billing_data: Dict[str, str], facility_data: Dict[str, Any]) -> bool:
        """
        Compare billing provider and service facility data to determine if they are identical.
        
        Args:
            billing_data: Billing provider data dictionary
            facility_data: Service facility data from claim_data
            
        Returns:
            True if the data is identical, False otherwise
        """
        facility_name = Reveleer837IMapper._clean_name_field(facility_data.get('service_facility_name', ''))
        facility_npi = str(facility_data.get('service_facility_npi', '')).replace('.0', '') if facility_data.get('service_facility_npi') else ''
        facility_address_line1 = Reveleer837IMapper._clean_address_field(facility_data.get('service_facility_address_line1', ''))
        facility_city = Reveleer837IMapper._clean_address_field(facility_data.get('service_facility_city', ''))
        facility_state = Reveleer837IMapper._clean_address_field(facility_data.get('service_facility_state', ''))
        facility_postal_code = Reveleer837IMapper._format_postal_code(facility_data.get('service_facility_zip_code', ''))
        
        # Compare key fields
        return (
            billing_data['name'] == facility_name and
            billing_data['npi'] == facility_npi and
            billing_data['address_line1'] == facility_address_line1 and
            billing_data['city'] == facility_city and
            billing_data['state'] == facility_state and
            billing_data['postal_code'] == facility_postal_code
        )
