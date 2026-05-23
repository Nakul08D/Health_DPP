"""
Comprehensive test suite for CMS Directory PDF Generator.
Tests PDF generation functionality, formatting, and content validation.
"""

import pytest
import os
import tempfile
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path
from reportlab.platypus import Paragraph, Spacer, PageBreak

from app.services.cms_directory.pdf_generator import ProviderDirectoryPDF, PageTrackingCanvas, DynamicTOC
from app.utils.logging_utils import setup_logging

logger = setup_logging()


class TestProviderDirectoryPDF:
    """Test suite for ProviderDirectoryPDF class."""

    @pytest.fixture
    def temp_output_dir(self):
        """Create temporary output directory for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def mock_config(self):
        """Mock configuration for testing."""
        return Mock(
            PLAN_INFO={
                'name': 'Test Health Plan',
                'type': 'HMO Plan',
                'legal_name': 'Test Health Plan, Inc.'
            },
            DOCUMENT_METADATA={
                'current_date': 'January 1, 2025',
                'smid': 'TEST_SMID_123',
                'filename_pattern': 'Test_Provider_Directory.pdf'
            },
            SERVICE_AREA={
                'description': 'Test Service Area',
                'counties': ['County1', 'County2', 'County3']
            },
            CONTACT_INFO={
                'website': 'www.test-health.com',
                'member_service_phone': '1-800-TEST-123',
                'hours': {'full_text': '24/7 test hours'},
                'tty_tdd': '711'
            },
            DISCLAIMERS={
                'hard_copy': 'Test hard copy disclaimer',
                'hard_copy_permanent': 'Test permanent copy disclaimer',
                'accessibility': 'Test accessibility statement',
                'standing_request': 'Test standing request statement',
                'language_services': 'Test language services disclaimer'
            },
            INTRO_TEXT={
                'opening': 'Test opening text',
                'pcp_explanation': 'Test PCP explanation',
                'pcp_coordination': 'Test PCP coordination',
                'pcp_selection': 'Test PCP selection',
                'network_providers': 'Test network providers',
                'out_of_network_billing': 'Test out of network billing',
                'emergency_access': 'Test emergency access',
                'hmo_access_rule': 'Test HMO access rule'
            },
            WAIT_TIME_STANDARDS={
                'intro': 'Test wait time intro',
                'standards': ['Standard 1', 'Standard 2', 'Standard 3']
            },
            PROVIDER_CATEGORIES={
                'primary_care': {'title': 'Primary Care Providers', 'type': 'individual'},
                'specialists': {'title': 'Specialists', 'type': 'individual'},
                'hospitals': {'title': 'Hospitals', 'type': 'facility'}
            },
            PDF_SETTINGS={
                'margins': {'top': 72, 'bottom': 72, 'left': 72, 'right': 72}
            }
        )

    @pytest.fixture
    def sample_provider_data(self):
        """Sample provider data for testing."""
        return {
            'primary_care': [
                {
                    'first_name': 'John',
                    'last_name': 'Doe',
                    'middle_name': 'M',
                    'suffix': 'MD',
                    'specialty': 'Family Medicine',
                    'org_name': 'Test Medical Center',
                    'org_address': '123 Main St',
                    'org_city': 'Jackson',
                    'org_state': 'MS',
                    'org_county': 'Hinds',
                    'org_zipcode': '39201',
                    'phone_number': '601-555-0123',
                    'accepting_patients': True,
                    'network_tier': 'Tier 1'
                }
            ],
            'specialists': [
                {
                    'first_name': 'Jane',
                    'last_name': 'Smith',
                    'specialty': 'Cardiology',
                    'org_name': 'Heart Specialists',
                    'org_address': '456 Oak Ave',
                    'org_city': 'Biloxi',
                    'org_state': 'MS',
                    'org_county': 'Harrison',
                    'org_zipcode': '39530',
                    'phone_number': '228-555-0456',
                    'accepting_patients': False,
                    'network_tier': 'Tier 2'
                }
            ]
        }

    @pytest.fixture
    def pdf_generator(self, temp_output_dir, mock_config):
        """Create PDF generator instance for testing."""
        filename = os.path.join(temp_output_dir, 'test_directory.pdf')
        return ProviderDirectoryPDF(filename=filename, config=mock_config)

    def test_pdf_generator_initialization(self, pdf_generator, mock_config):
        """Test PDF generator initialization."""
        assert pdf_generator.config == mock_config
        assert pdf_generator.filename.endswith('test_directory.pdf')
        assert pdf_generator.story == []
        assert pdf_generator.toc_entries == []
        assert pdf_generator.styles is not None

    def test_setup_styles(self, pdf_generator):
        """Test PDF styles setup."""
        styles = pdf_generator.styles
        
        # Check that custom styles are created
        assert 'CustomTitle' in styles
        assert 'SectionHeader' in styles
        assert 'SubSection' in styles
        assert 'ProviderName' in styles
        assert 'ProviderInfo' in styles
        assert 'Footer' in styles

    def test_format_provider_name(self, pdf_generator):
        """Test provider name formatting."""
        provider = {
            'first_name': 'John',
            'last_name': 'Doe',
            'middle_name': 'M',
            'suffix': 'MD',
            'specialty': 'Family Medicine'
        }
        
        result = pdf_generator._format_provider_name(provider)
        assert result == 'Doe, John M MD - Family Medicine'

    def test_format_provider_name_minimal(self, pdf_generator):
        """Test provider name formatting with minimal data."""
        provider = {'last_name': 'Smith'}
        result = pdf_generator._format_provider_name(provider)
        assert result == 'Smith'

    def test_format_provider_name_empty(self, pdf_generator):
        """Test provider name formatting with empty data."""
        provider = {}
        result = pdf_generator._format_provider_name(provider)
        assert result is None

    def test_format_address(self, pdf_generator):
        """Test address formatting."""
        provider = {
            'org_address': '123 Main St',
            'org_address2': 'Suite 100',
            'org_city': 'Jackson',
            'org_state': 'MS',
            'org_zipcode': '39201'
        }
        
        result = pdf_generator._format_address(provider)
        assert result == '123 Main St, Suite 100, Jackson MS 39201'

    def test_format_address_minimal(self, pdf_generator):
        """Test address formatting with minimal data."""
        provider = {'org_address': '123 Main St'}
        result = pdf_generator._format_address(provider)
        assert result == '123 Main St'

    def test_format_address_empty(self, pdf_generator):
        """Test address formatting with empty data."""
        provider = {}
        result = pdf_generator._format_address(provider)
        assert result is None

    def test_format_provider_entry_individual(self, pdf_generator):
        """Test formatting individual provider entry."""
        provider = {
            'first_name': 'John',
            'last_name': 'Doe',
            'specialty': 'Family Medicine',
            'org_name': 'Test Medical Center',
            'org_address': '123 Main St',
            'org_city': 'Jackson',
            'org_state': 'MS',
            'org_zipcode': '39201',
            'phone_number': '601-555-0123',
            'accepting_patients': True,
            'network_tier': 'Tier 1'
        }

        entries = pdf_generator.format_provider_entry(provider, 'individual')

        # Should have multiple entries (name, org, address, phone, accepting, tier, disclaimer)
        assert len(entries) >= 6
        assert any(isinstance(entry, Paragraph) for entry in entries)
        assert any(isinstance(entry, Spacer) for entry in entries)

    def test_format_provider_entry_facility(self, pdf_generator):
        """Test formatting facility provider entry."""
        provider = {
            'org_name': 'Test Hospital',
            'org_address': '456 Hospital Blvd',
            'org_city': 'Biloxi',
            'org_state': 'MS',
            'org_zipcode': '39530',
            'phone_number': '228-555-0789',
            'accepting_patients': False,
            'network_tier': 'Tier 2'
        }

        entries = pdf_generator.format_provider_entry(provider, 'facility')

        # Should have entries but no individual name
        assert len(entries) >= 5
        assert any(isinstance(entry, Paragraph) for entry in entries)

    @patch('app.services.cms_directory.pdf_generator.os.path.exists')
    def test_add_cover_page(self, mock_exists, pdf_generator):
        """Test cover page generation."""
        mock_exists.return_value = False  # No logo file

        # Mock the dynamic metadata function
        pdf_generator.config.get_document_metadata.return_value = {
            'current_date': 'December 29, 2025',
            'smid': 'H8879_A6F1L3_C'
        }

        pdf_generator.add_cover_page()

        # Should have added content to story
        assert len(pdf_generator.story) > 0
        # Should end with PageBreak
        assert isinstance(pdf_generator.story[-1], PageBreak)

    def test_add_introduction(self, pdf_generator):
        """Test introduction section generation."""
        pdf_generator.add_introduction()

        # Should have added content to story
        assert len(pdf_generator.story) > 0
        # Should have TOC entry
        assert len(pdf_generator.toc_entries) > 0
        assert pdf_generator.toc_entries[0][0] == "Section 1 – Introduction"
        # Should end with PageBreak
        assert isinstance(pdf_generator.story[-1], PageBreak)

    def test_add_service_area(self, pdf_generator):
        """Test service area section generation."""
        pdf_generator.add_service_area()

        # Should have added content to story
        assert len(pdf_generator.story) > 0
        # Should have TOC entries
        assert len(pdf_generator.toc_entries) >= 2
        # Should end with PageBreak
        assert isinstance(pdf_generator.story[-1], PageBreak)

    def test_add_provider_section(self, pdf_generator, sample_provider_data):
        """Test provider section generation."""
        providers = sample_provider_data['primary_care']

        pdf_generator.add_provider_section(
            'Primary Care Providers',
            providers,
            'individual',
            is_first_section=True
        )

        # Should have added content to story
        assert len(pdf_generator.story) > 0
        # Should have TOC entries
        assert len(pdf_generator.toc_entries) >= 2
        # Should end with PageBreak
        assert isinstance(pdf_generator.story[-1], PageBreak)

    def test_add_final_page(self, pdf_generator):
        """Test final page generation."""
        pdf_generator.add_final_page()

        # Should have added content to story
        assert len(pdf_generator.story) > 0
        # Should have spacer and paragraph
        assert any(isinstance(item, Spacer) for item in pdf_generator.story)
        assert any(isinstance(item, Paragraph) for item in pdf_generator.story)

    @patch('app.services.cms_directory.pdf_generator.SimpleDocTemplate.build')
    def test_generate_pdf(self, mock_build, pdf_generator, sample_provider_data):
        """Test complete PDF generation."""
        # Mock the dynamic metadata function
        pdf_generator.config.get_document_metadata.return_value = {
            'current_date': 'December 29, 2025',
            'smid': 'H8879_A6F1L3_C'
        }

        pdf_generator.generate(sample_provider_data)

        # Should have called build method
        mock_build.assert_called_once()

        # Should have story content
        assert len(pdf_generator.story) > 0

        # Should have TOC entries
        assert len(pdf_generator.toc_entries) > 0

        # Should return filename
        result = pdf_generator.generate(sample_provider_data)
        assert result == pdf_generator.filename

    def test_build_story(self, pdf_generator, sample_provider_data):
        """Test story building without PDF generation."""
        # Mock the dynamic metadata function
        pdf_generator.config.get_document_metadata.return_value = {
            'current_date': 'December 29, 2025',
            'smid': 'H8879_A6F1L3_C'
        }

        story = pdf_generator._build_story(sample_provider_data)

        # Should return list of flowables
        assert isinstance(story, list)
        assert len(story) > 0

        # Should contain various flowable types
        flowable_types = [type(item).__name__ for item in story]
        assert 'Paragraph' in flowable_types
        assert 'Spacer' in flowable_types
        assert 'PageBreak' in flowable_types
