"""
Comprehensive test suite for CMS Directory Configuration modules.
Tests configuration loading, validation, and year-specific settings.
"""

import pytest
from unittest.mock import patch
from datetime import datetime

from app.services.cms_directory import config as default_config
from app.services.cms_directory import config_2025
from app.services.cms_directory import config_2026


class TestCMSDirectoryConfig:
    """Test suite for CMS Directory Configuration modules."""

    def test_default_config_imports_2025(self):
        """Test that default config imports from 2025."""
        # Default config should have 2025 plan info
        assert hasattr(default_config, 'PLAN_INFO')
        assert default_config.PLAN_INFO['year'] == '2025'
        assert default_config.PLAN_INFO['name'] == 'Healthy Mississippi (HMO)'

    def test_config_2025_plan_info(self):
        """Test 2025 configuration plan information."""
        assert config_2025.PLAN_INFO['name'] == 'Healthy Mississippi (HMO)'
        assert config_2025.PLAN_INFO['legal_name'] == 'Healthy Mississippi, Inc.'
        assert config_2025.PLAN_INFO['type'] == 'HMO Plan'
        assert config_2025.PLAN_INFO['contract_number'] == 'H8879_001'
        assert config_2025.PLAN_INFO['year'] == '2025'
        assert config_2025.PLAN_INFO['identifiers'] == ['SCMS', 'MPCN']

    def test_config_2026_plan_info(self):
        """Test 2026 configuration plan information."""
        assert config_2026.PLAN_INFO['name'] == 'Healthy Mississippi Premier Advantage (HMO-POS)'
        assert config_2026.PLAN_INFO['legal_name'] == 'Healthy Mississippi, Inc.'
        assert config_2026.PLAN_INFO['type'] == 'HMO-POS plan'
        assert config_2026.PLAN_INFO['contract_number'] == 'H8879_001'
        assert config_2026.PLAN_INFO['year'] == '2026'
        assert config_2026.PLAN_INFO['identifiers'] == ['SCMS', 'MPCN']

    def test_config_2025_contact_info(self):
        """Test 2025 configuration contact information."""
        contact = config_2025.CONTACT_INFO
        assert contact['member_service_phone'] == '833-201-6413'
        assert contact['tty_tdd'] == '711'
        assert contact['website'] == 'www.healthy-ms.com'
        assert contact['email'] == 'healthymsplan@healthy-ms.com'
        assert 'hours' in contact
        assert 'full_text' in contact['hours']

    def test_config_2026_contact_info(self):
        """Test 2026 configuration contact information."""
        contact = config_2026.CONTACT_INFO
        assert contact['member_service_phone'] == '833-201-6413'
        assert contact['tty_tdd'] == '711'
        assert contact['website'] == 'www.healthy-ms.com'
        assert contact['email'] == 'healthymsplan@healthy-ms.com'
        assert 'hours' in contact
        assert 'full_text' in contact['hours']

    def test_config_2025_service_area(self):
        """Test 2025 configuration service area."""
        service_area = config_2025.SERVICE_AREA
        assert service_area['state'] == 'Mississippi'
        assert service_area['county_count'] == 71
        assert isinstance(service_area['counties'], list)
        assert len(service_area['counties']) == 71
        assert 'Hinds' in service_area['counties']
        assert 'Harrison' in service_area['counties']

    def test_config_2026_service_area(self):
        """Test 2026 configuration service area."""
        service_area = config_2026.SERVICE_AREA
        assert service_area['state'] == 'Mississippi'
        assert service_area['county_count'] == 71
        assert isinstance(service_area['counties'], list)
        assert len(service_area['counties']) == 71
        assert 'Hinds' in service_area['counties']
        assert 'Harrison' in service_area['counties']

    def test_config_2025_provider_categories(self):
        """Test 2025 configuration provider categories."""
        categories = config_2025.PROVIDER_CATEGORIES
        
        assert 'primary_care' in categories
        assert categories['primary_care']['title'] == 'Primary Care Providers (PCPs)'
        assert categories['primary_care']['type'] == 'individual'
        
        assert 'specialists' in categories
        assert categories['specialists']['title'] == 'Specialists'
        assert categories['specialists']['type'] == 'individual'
        
        assert 'hospitals' in categories
        assert categories['hospitals']['title'] == 'Hospitals'
        assert categories['hospitals']['type'] == 'facility'
        
        assert 'skilled_nursing_facilities' in categories
        assert 'mental_health' in categories

    def test_config_2026_provider_categories(self):
        """Test 2026 configuration provider categories."""
        categories = config_2026.PROVIDER_CATEGORIES
        
        assert 'primary_care' in categories
        assert categories['primary_care']['title'] == 'Primary Care Providers (PCPs)'
        assert categories['primary_care']['type'] == 'individual'
        
        assert 'specialists' in categories
        assert categories['specialists']['title'] == 'Specialists'
        assert categories['specialists']['type'] == 'individual'
        
        assert 'hospitals' in categories
        assert categories['hospitals']['title'] == 'Hospitals'
        assert categories['hospitals']['type'] == 'facility'

    def test_config_2025_document_metadata(self):
        """Test 2025 configuration document metadata."""
        # Test static metadata
        metadata = config_2025.DOCUMENT_METADATA
        assert metadata['smid'] == 'H8879_A6F1L3_C'
        assert metadata['filename_pattern'] == 'CMS_Provider_Directory.pdf'

        # Test dynamic metadata function
        dynamic_metadata = config_2025.get_document_metadata()
        assert 'current_date' in dynamic_metadata
        assert dynamic_metadata['smid'] == 'H8879_A6F1L3_C'
        assert dynamic_metadata['filename_pattern'] == 'CMS_Provider_Directory.pdf'
        assert 'copy_filename_pattern' in dynamic_metadata
        assert dynamic_metadata['copy_filename_pattern'].startswith('CMS_Provider_Directory_')
        assert dynamic_metadata['copy_filename_pattern'].endswith('.pdf')

    def test_config_2026_document_metadata(self):
        """Test 2026 configuration document metadata."""
        # Test static metadata
        metadata = config_2026.DOCUMENT_METADATA
        assert metadata['smid'] == 'H8879_A6F1L4_C'  # Different SMID for 2026
        assert metadata['filename_pattern'] == 'CMS_Provider_Directory.pdf'

        # Test dynamic metadata function
        dynamic_metadata = config_2026.get_document_metadata()
        assert 'current_date' in dynamic_metadata
        assert dynamic_metadata['smid'] == 'H8879_A6F1L4_C'  # Different SMID for 2026
        assert dynamic_metadata['filename_pattern'] == 'CMS_Provider_Directory.pdf'
        assert 'copy_filename_pattern' in dynamic_metadata
        assert dynamic_metadata['copy_filename_pattern'].startswith('CMS_Provider_Directory_')
        assert dynamic_metadata['copy_filename_pattern'].endswith('.pdf')

    def test_config_2025_pdf_settings(self):
        """Test 2025 configuration PDF settings."""
        pdf_settings = config_2025.PDF_SETTINGS
        assert pdf_settings['page_size'] == 'LETTER'
        assert 'margins' in pdf_settings
        assert pdf_settings['margins']['top'] == 72
        assert pdf_settings['margins']['bottom'] == 72
        assert pdf_settings['margins']['left'] == 72
        assert pdf_settings['margins']['right'] == 72
        assert 'fonts' in pdf_settings

    def test_config_2026_pdf_settings(self):
        """Test 2026 configuration PDF settings."""
        pdf_settings = config_2026.PDF_SETTINGS
        assert pdf_settings['page_size'] == 'LETTER'
        assert 'margins' in pdf_settings
        assert pdf_settings['margins']['top'] == 72
        assert 'fonts' in pdf_settings

    def test_config_2025_disclaimers(self):
        """Test 2025 configuration disclaimers."""
        disclaimers = config_2025.DISCLAIMERS
        required_disclaimers = [
            'hard_copy', 'hard_copy_permanent', 'accessibility',
            'standing_request', 'language_services'
        ]
        
        for disclaimer in required_disclaimers:
            assert disclaimer in disclaimers
            assert isinstance(disclaimers[disclaimer], str)
            assert len(disclaimers[disclaimer]) > 0

    def test_config_2026_disclaimers(self):
        """Test 2026 configuration disclaimers."""
        disclaimers = config_2026.DISCLAIMERS
        required_disclaimers = [
            'hard_copy', 'hard_copy_permanent', 'accessibility',
            'standing_request', 'language_services'
        ]
        
        for disclaimer in required_disclaimers:
            assert disclaimer in disclaimers
            assert isinstance(disclaimers[disclaimer], str)
            assert len(disclaimers[disclaimer]) > 0

    def test_config_2025_intro_text(self):
        """Test 2025 configuration introduction text."""
        intro = config_2025.INTRO_TEXT
        required_sections = [
            'opening', 'pcp_explanation', 'pcp_coordination', 'pcp_selection',
            'network_providers', 'out_of_network_billing', 'emergency_access', 'hmo_access_rule'
        ]
        
        for section in required_sections:
            assert section in intro
            assert isinstance(intro[section], str)
            assert len(intro[section]) > 0

    def test_config_2026_intro_text(self):
        """Test 2026 configuration introduction text."""
        intro = config_2026.INTRO_TEXT
        required_sections = [
            'opening', 'pcp_explanation', 'pcp_coordination', 'pcp_selection',
            'network_providers', 'out_of_network_billing', 'emergency_access', 'hmo_access_rule'
        ]
        
        for section in required_sections:
            assert section in intro
            assert isinstance(intro[section], str)
            assert len(intro[section]) > 0

    def test_config_2025_vs_2026_differences(self):
        """Test key differences between 2025 and 2026 configurations."""
        # Plan names should be different
        assert config_2025.PLAN_INFO['name'] != config_2026.PLAN_INFO['name']
        assert config_2025.PLAN_INFO['type'] != config_2026.PLAN_INFO['type']
        
        # SMIDs should be different
        assert config_2025.DOCUMENT_METADATA['smid'] != config_2026.DOCUMENT_METADATA['smid']
        
        # HMO access rules should be different (HMO vs HMO-POS)
        assert config_2025.INTRO_TEXT['hmo_access_rule'] != config_2026.INTRO_TEXT['hmo_access_rule']
