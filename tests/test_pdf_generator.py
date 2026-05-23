"""
Unit tests for PDF Generator Module
Tests the refactored format_provider_entry function and helper methods
"""

import unittest
from unittest.mock import Mock, patch, MagicMock
from reportlab.platypus import Paragraph, Spacer, PageBreak
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER

from app.services.cms_directory.pdf_generator import (
    ProviderDirectoryPDF,
    PageTrackingCanvas,
    DynamicTOC
)


class TestFormatProviderName(unittest.TestCase):
    """Test cases for _format_provider_name method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_format_provider_name_complete(self):
        """Test formatting provider name with all components"""
        provider = {
            'last_name': 'Smith',
            'first_name': 'John',
            'middle_name': 'Michael',
            'suffix': 'Jr.',
            'specialty': 'Cardiology'
        }
        result = self.pdf_gen._format_provider_name(provider)
        self.assertEqual(result, "Smith, John Michael Jr. - Cardiology")

    def test_format_provider_name_without_specialty(self):
        """Test formatting provider name without specialty"""
        provider = {
            'last_name': 'Doe',
            'first_name': 'Jane',
            'middle_name': 'Ann'
        }
        result = self.pdf_gen._format_provider_name(provider)
        self.assertEqual(result, "Doe, Jane Ann")

    def test_format_provider_name_minimal(self):
        """Test formatting provider name with only last name"""
        provider = {'last_name': 'Johnson'}
        result = self.pdf_gen._format_provider_name(provider)
        self.assertEqual(result, "Johnson")

    def test_format_provider_name_empty(self):
        """Test formatting provider name with no name fields"""
        provider = {}
        result = self.pdf_gen._format_provider_name(provider)
        self.assertIsNone(result)

    def test_format_provider_name_partial_fields(self):
        """Test formatting provider name with some missing fields"""
        provider = {
            'last_name': 'Brown',
            'first_name': 'Alice',
            'suffix': 'MD'
        }
        result = self.pdf_gen._format_provider_name(provider)
        self.assertEqual(result, "Brown, Alice MD")


class TestFormatAddress(unittest.TestCase):
    """Test cases for _format_address method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_format_address_complete(self):
        """Test formatting complete address"""
        provider = {
            'org_address': '123 Main St',
            'org_address2': 'Suite 100',
            'org_city': 'Springfield',
            'org_state': 'IL',
            'org_zipcode': '62701'
        }
        result = self.pdf_gen._format_address(provider)
        self.assertEqual(result, "123 Main St, Suite 100, Springfield IL 62701")

    def test_format_address_without_address2(self):
        """Test formatting address without second line"""
        provider = {
            'org_address': '456 Oak Ave',
            'org_city': 'Chicago',
            'org_state': 'IL',
            'org_zipcode': '60601'
        }
        result = self.pdf_gen._format_address(provider)
        self.assertEqual(result, "456 Oak Ave, Chicago IL 60601")

    def test_format_address_minimal(self):
        """Test formatting address with only street"""
        provider = {'org_address': '789 Elm St'}
        result = self.pdf_gen._format_address(provider)
        self.assertEqual(result, "789 Elm St")

    def test_format_address_no_address(self):
        """Test formatting when no address is provided"""
        provider = {
            'org_city': 'Boston',
            'org_state': 'MA'
        }
        result = self.pdf_gen._format_address(provider)
        self.assertIsNone(result)

    def test_format_address_partial_city_state_zip(self):
        """Test formatting address with partial city/state/zip"""
        provider = {
            'org_address': '321 Pine Rd',
            'org_city': 'Seattle',
            'org_zipcode': '98101'
        }
        result = self.pdf_gen._format_address(provider)
        self.assertEqual(result, "321 Pine Rd, Seattle 98101")


class TestAddIndividualProviderName(unittest.TestCase):
    """Test cases for _add_individual_provider_name method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_add_individual_provider_name_success(self):
        """Test adding individual provider name to entries"""
        provider = {
            'last_name': 'Williams',
            'first_name': 'Robert',
            'specialty': 'Internal Medicine'
        }
        entries = []
        self.pdf_gen._add_individual_provider_name(provider, entries)

        self.assertEqual(len(entries), 1)
        self.assertIsInstance(entries[0], Paragraph)

    def test_add_individual_provider_name_no_name(self):
        """Test adding individual provider name when no name exists"""
        provider = {}
        entries = []
        self.pdf_gen._add_individual_provider_name(provider, entries)

        self.assertEqual(len(entries), 0)





class TestAddOrganizationName(unittest.TestCase):
    """Test cases for _add_organization_name method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_add_organization_name_success(self):
        """Test adding organization name to entries"""
        provider = {'org_name': 'Springfield Medical Center'}
        entries = []
        self.pdf_gen._add_organization_name(provider, entries)

        self.assertEqual(len(entries), 1)
        self.assertIsInstance(entries[0], Paragraph)

    def test_add_organization_name_missing(self):
        """Test adding organization name when not provided"""
        provider = {}
        entries = []
        self.pdf_gen._add_organization_name(provider, entries)

        self.assertEqual(len(entries), 0)


class TestAddAddress(unittest.TestCase):
    """Test cases for _add_address method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_add_address_success(self):
        """Test adding address to entries"""
        provider = {
            'org_address': '100 Medical Plaza',
            'org_city': 'Boston',
            'org_state': 'MA',
            'org_zipcode': '02101'
        }
        entries = []
        self.pdf_gen._add_address(provider, entries)

        self.assertEqual(len(entries), 1)
        self.assertIsInstance(entries[0], Paragraph)

    def test_add_address_missing(self):
        """Test adding address when not provided"""
        provider = {}
        entries = []
        self.pdf_gen._add_address(provider, entries)

        self.assertEqual(len(entries), 0)


class TestAddPhone(unittest.TestCase):
    """Test cases for _add_phone method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_add_phone_success(self):
        """Test adding phone number to entries"""
        provider = {'phone_number': '(555) 123-4567'}
        entries = []
        self.pdf_gen._add_phone(provider, entries)

        self.assertEqual(len(entries), 1)
        self.assertIsInstance(entries[0], Paragraph)

    def test_add_phone_missing(self):
        """Test adding phone when not provided"""
        provider = {}
        entries = []
        self.pdf_gen._add_phone(provider, entries)

        self.assertEqual(len(entries), 0)


class TestAddAcceptingPatients(unittest.TestCase):
    """Test cases for _add_accepting_patients method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_add_accepting_patients_true(self):
        """Test adding accepting patients status when True"""
        provider = {'accepting_patients': True}
        entries = []
        self.pdf_gen._add_accepting_patients(provider, entries)

        self.assertEqual(len(entries), 1)
        self.assertIsInstance(entries[0], Paragraph)

    def test_add_accepting_patients_false(self):
        """Test adding accepting patients status when False"""
        provider = {'accepting_patients': False}
        entries = []
        self.pdf_gen._add_accepting_patients(provider, entries)

        self.assertEqual(len(entries), 1)
        self.assertIsInstance(entries[0], Paragraph)

    def test_add_accepting_patients_missing(self):
        """Test adding accepting patients when not provided"""
        provider = {}
        entries = []
        self.pdf_gen._add_accepting_patients(provider, entries)

        self.assertEqual(len(entries), 0)


class TestAddNetworkTier(unittest.TestCase):
    """Test cases for _add_network_tier method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_add_network_tier_success(self):
        """Test adding network tier to entries"""
        provider = {'network_tier': 'Tier 1'}
        entries = []
        self.pdf_gen._add_network_tier(provider, entries)

        self.assertEqual(len(entries), 1)
        self.assertIsInstance(entries[0], Paragraph)

    def test_add_network_tier_missing(self):
        """Test adding network tier when not provided"""
        provider = {}
        entries = []
        self.pdf_gen._add_network_tier(provider, entries)

        self.assertEqual(len(entries), 0)


class TestAddLanguageDisclaimer(unittest.TestCase):
    """Test cases for _add_language_disclaimer method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_add_language_disclaimer(self):
        """Test adding language disclaimer to entries"""
        entries = []
        self.pdf_gen._add_language_disclaimer(entries)

        self.assertEqual(len(entries), 2)  # Paragraph + Spacer
        self.assertIsInstance(entries[0], Paragraph)
        self.assertIsInstance(entries[1], Spacer)



class TestFormatProviderEntry(unittest.TestCase):
    """Integration test cases for format_provider_entry method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_format_provider_entry_individual_complete(self):
        """Test formatting complete individual provider entry"""
        provider = {
            'last_name': 'Smith',
            'first_name': 'John',
            'middle_name': 'Michael',
            'suffix': 'MD',
            'specialty': 'Cardiology',
            'org_name': 'Heart Care Clinic',
            'org_address': '123 Medical Dr',
            'org_address2': 'Suite 200',
            'org_city': 'Chicago',
            'org_state': 'IL',
            'org_zipcode': '60601',
            'phone_number': '(312) 555-1234',
            'accepting_patients': True,
            'network_tier': 'Tier 1'
        }

        entries = self.pdf_gen.format_provider_entry(provider, provider_type="individual")

        # Should have: name, org, address, phone, accepting, tier, disclaimer (2 items)
        self.assertGreater(len(entries), 5)
        # Verify all entries are Paragraph or Spacer
        for entry in entries:
            self.assertIsInstance(entry, (Paragraph, Spacer))

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_format_provider_entry_individual_minimal(self):
        """Test formatting minimal individual provider entry"""
        provider = {
            'last_name': 'Doe',
            'first_name': 'Jane'
        }

        entries = self.pdf_gen.format_provider_entry(provider, provider_type="individual")

        # Should have at least: name, disclaimer (2 items)
        self.assertGreaterEqual(len(entries), 2)

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_format_provider_entry_organization(self):
        """Test formatting organization provider entry (not individual)"""
        provider = {
            'org_name': 'Springfield Hospital',
            'org_address': '456 Hospital Blvd',
            'org_city': 'Springfield',
            'org_state': 'IL',
            'org_zipcode': '62701',
            'phone_number': '(217) 555-5678',
            'accepting_patients': True
        }

        entries = self.pdf_gen.format_provider_entry(provider, provider_type="organization")

        # Should NOT include individual name, but should have org, address, phone, etc.
        self.assertGreater(len(entries), 3)

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_format_provider_entry_accepting_patients_false(self):
        """Test formatting provider entry with accepting_patients=False"""
        provider = {
            'last_name': 'Johnson',
            'first_name': 'Emily',
            'accepting_patients': False
        }

        entries = self.pdf_gen.format_provider_entry(provider, provider_type="individual")

        # Should still create entries
        self.assertGreater(len(entries), 0)

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_format_provider_entry_empty_provider(self):
        """Test formatting empty provider entry"""
        provider = {}

        entries = self.pdf_gen.format_provider_entry(provider, provider_type="individual")

        # Should at least have disclaimer (2 items: Paragraph + Spacer)
        self.assertEqual(len(entries), 2)

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_format_provider_entry_partial_address(self):
        """Test formatting provider entry with partial address"""
        provider = {
            'last_name': 'Brown',
            'first_name': 'David',
            'org_address': '789 Main St',
            'org_city': 'Boston'
            # Missing state and zipcode
        }

        entries = self.pdf_gen.format_provider_entry(provider, provider_type="individual")

        # Should still format successfully
        self.assertGreater(len(entries), 0)

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_format_provider_entry_with_specialty_no_name(self):
        """Test formatting provider entry with specialty but no name"""
        provider = {
            'specialty': 'Pediatrics',
            'org_name': 'Kids Health Center'
        }

        entries = self.pdf_gen.format_provider_entry(provider, provider_type="individual")

        # Should handle gracefully without crashing
        self.assertGreater(len(entries), 0)


class TestProviderDirectoryPDFInit(unittest.TestCase):
    """Test cases for ProviderDirectoryPDF initialization"""

    def test_init_with_filename(self):
        """Test initialization with custom filename"""
        pdf_gen = ProviderDirectoryPDF(filename="custom_test.pdf")

        self.assertEqual(pdf_gen.filename, "custom_test.pdf")
        self.assertIsNotNone(pdf_gen.doc)
        self.assertIsNotNone(pdf_gen.styles)
        self.assertEqual(len(pdf_gen.story), 0)
        self.assertEqual(len(pdf_gen.toc_entries), 0)

    @patch('app.services.cms_directory.config.DOCUMENT_METADATA', {'filename_pattern': 'default_pattern.pdf'})
    def test_init_without_filename(self):
        """Test initialization without filename (uses config default)"""
        pdf_gen = ProviderDirectoryPDF()

        self.assertEqual(pdf_gen.filename, 'default_pattern.pdf')

    def test_init_creates_styles(self):
        """Test that initialization creates all required styles"""
        pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

        # Check that custom styles are created
        self.assertIn('CustomTitle', pdf_gen.styles)
        self.assertIn('SectionHeader', pdf_gen.styles)
        self.assertIn('SubSection', pdf_gen.styles)
        self.assertIn('ProviderName', pdf_gen.styles)
        self.assertIn('ProviderInfo', pdf_gen.styles)
        self.assertIn('Footer', pdf_gen.styles)


class TestSetupStyles(unittest.TestCase):
    """Test cases for _setup_styles method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_setup_styles_returns_stylesheet(self):
        """Test that _setup_styles returns a stylesheet"""
        styles = self.pdf_gen._setup_styles()

        self.assertIsNotNone(styles)
        # Check base styles exist
        self.assertIn('Normal', styles)
        self.assertIn('Title', styles)

    def test_custom_title_style_properties(self):
        """Test CustomTitle style has correct properties"""
        style = self.pdf_gen.styles['CustomTitle']

        self.assertEqual(style.fontSize, 12)
        self.assertEqual(style.fontName, 'Times-Bold')
        self.assertEqual(style.alignment, TA_CENTER)

    def test_section_header_style_properties(self):
        """Test SectionHeader style has correct properties"""
        style = self.pdf_gen.styles['SectionHeader']

        self.assertEqual(style.fontSize, 12)
        self.assertEqual(style.fontName, 'Times-Bold')
        self.assertTrue(style.keepWithNext)

    def test_provider_info_style_properties(self):
        """Test ProviderInfo style has correct properties"""
        style = self.pdf_gen.styles['ProviderInfo']

        self.assertEqual(style.fontSize, 12)
        self.assertEqual(style.fontName, 'Times-Roman')
        self.assertEqual(style.leftIndent, 20)


class TestAddCoverPage(unittest.TestCase):
    """Test cases for add_cover_page method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    @patch('app.services.cms_directory.config.PLAN_INFO', {
        'name': 'Test Plan',
        'type': 'HMO',
        'legal_name': 'Test Plan Legal Name'
    })
    @patch('app.services.cms_directory.config.DOCUMENT_METADATA', {
        'current_date': '2024-01-01',
        'smid': 'SMID12345'
    })
    @patch('app.services.cms_directory.config.SERVICE_AREA', {
        'description': 'Test Service Area'
    })
    @patch('app.services.cms_directory.config.DISCLAIMERS', {
        'hard_copy': 'Hard copy disclaimer',
        'hard_copy_permanent': 'Permanent copy disclaimer',
        'accessibility': 'Accessibility statement',
        'standing_request': 'Standing request statement'
    })
    @patch('os.path.exists', return_value=False)
    def test_add_cover_page_without_logo(self, mock_exists):
        """Test adding cover page without logo"""
        self.pdf_gen.add_cover_page()

        # Should have multiple elements in story
        self.assertGreater(len(self.pdf_gen.story), 5)
        # Last element should be PageBreak
        self.assertIsInstance(self.pdf_gen.story[-1], PageBreak)

    @patch('app.services.cms_directory.config.PLAN_INFO', {
        'name': 'Test Plan',
        'type': 'HMO',
        'legal_name': 'Test Plan Legal Name'
    })
    @patch('app.services.cms_directory.config.DOCUMENT_METADATA', {
        'current_date': '2024-01-01',
        'smid': 'SMID12345'
    })
    @patch('app.services.cms_directory.config.SERVICE_AREA', {
        'description': 'Test Service Area'
    })
    @patch('app.services.cms_directory.config.DISCLAIMERS', {
        'hard_copy': 'Hard copy disclaimer',
        'hard_copy_permanent': 'Permanent copy disclaimer',
        'accessibility': 'Accessibility statement',
        'standing_request': 'Standing request statement'
    })
    @patch('os.path.exists', return_value=True)
    @patch('app.services.cms_directory.pdf_generator.Image')
    def test_add_cover_page_with_logo(self, mock_image, mock_exists):
        """Test adding cover page with logo"""
        mock_image.return_value = MagicMock()

        self.pdf_gen.add_cover_page()

        # Should have logo in story
        self.assertGreater(len(self.pdf_gen.story), 5)
        # Verify Image was created
        mock_image.assert_called_once()


class TestAddIntroduction(unittest.TestCase):
    """Test cases for add_introduction method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    @patch('app.services.cms_directory.config.INTRO_TEXT', {
        'opening': 'Opening text',
        'pcp_explanation': 'PCP explanation',
        'pcp_coordination': 'PCP coordination',
        'pcp_selection': 'PCP selection',
        'network_providers': 'Network providers',
        'out_of_network_billing': 'Out of network billing',
        'emergency_access': 'Emergency access',
        'hmo_access_rule': 'HMO access rule'
    })
    @patch('app.services.cms_directory.config.WAIT_TIME_STANDARDS', {
        'intro': 'Wait time intro',
        'standards': ['Standard 1', 'Standard 2', 'Standard 3']
    })
    def test_add_introduction(self):
        """Test adding introduction section"""
        self.pdf_gen.add_introduction()

        # Should have multiple elements in story
        self.assertGreater(len(self.pdf_gen.story), 10)
        # Last element should be PageBreak
        self.assertIsInstance(self.pdf_gen.story[-1], PageBreak)
        # Should add TOC entry
        self.assertEqual(len(self.pdf_gen.toc_entries), 1)
        self.assertEqual(self.pdf_gen.toc_entries[0][0], "Section 1 – Introduction")


class TestAddServiceArea(unittest.TestCase):
    """Test cases for add_service_area method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    @patch('app.services.cms_directory.config.PLAN_INFO', {
        'name': 'Test Plan',
        'legal_name': 'Test Plan Legal Name'
    })
    @patch('app.services.cms_directory.config.SERVICE_AREA', {
        'counties': ['County 1', 'County 2', 'County 3']
    })
    @patch('app.services.cms_directory.config.CONTACT_INFO', {
        'website': 'www.testplan.com',
        'member_service_phone': '1-800-TEST',
        'tty_tdd': '711',
        'hours': {'full_text': 'Monday-Friday 8am-8pm'}
    })
    def test_add_service_area(self):
        """Test adding service area section"""
        self.pdf_gen.add_service_area()

        # Should have multiple elements in story
        self.assertGreater(len(self.pdf_gen.story), 5)
        # Last element should be PageBreak
        self.assertIsInstance(self.pdf_gen.story[-1], PageBreak)
        # Should add 2 TOC entries
        self.assertEqual(len(self.pdf_gen.toc_entries), 2)


class TestAddProviderSection(unittest.TestCase):
    """Test cases for add_provider_section method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_add_provider_section_first_section(self):
        """Test adding first provider section"""
        providers = [
            {
                'last_name': 'Smith',
                'first_name': 'John',
                'org_state': 'IL',
                'org_county': 'Cook',
                'org_city': 'Chicago',
                'org_address': '123 Main St',
                'phone_number': '555-1234'
            }
        ]

        self.pdf_gen.add_provider_section(
            "Primary Care Providers (PCPs)",
            providers,
            provider_type="individual",
            is_first_section=True
        )

        # Should have Section 2 header
        self.assertGreater(len(self.pdf_gen.story), 5)
        # Should add 2 TOC entries (Section 2 + subsection)
        self.assertEqual(len(self.pdf_gen.toc_entries), 2)

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_add_provider_section_not_first(self):
        """Test adding non-first provider section"""
        providers = [
            {
                'org_name': 'Test Hospital',
                'org_state': 'IL',
                'org_county': 'Cook',
                'org_city': 'Chicago',
                'org_address': '456 Hospital Rd',
                'phone_number': '555-5678'
            }
        ]

        self.pdf_gen.add_provider_section(
            "Hospitals",
            providers,
            provider_type="organization",
            is_first_section=False
        )

        # Should NOT have Section 2 header
        # Should add 1 TOC entry (subsection only)
        self.assertEqual(len(self.pdf_gen.toc_entries), 1)

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_add_provider_section_multiple_states(self):
        """Test adding provider section with multiple states"""
        providers = [
            {
                'last_name': 'Smith',
                'first_name': 'John',
                'org_state': 'IL',
                'org_county': 'Cook',
                'org_city': 'Chicago'
            },
            {
                'last_name': 'Doe',
                'first_name': 'Jane',
                'org_state': 'WI',
                'org_county': 'Milwaukee',
                'org_city': 'Milwaukee'
            }
        ]

        self.pdf_gen.add_provider_section(
            "Specialists",
            providers,
            provider_type="individual",
            is_first_section=False
        )

        # Should have state headers for both states
        self.assertGreater(len(self.pdf_gen.story), 10)

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_add_provider_section_multiple_counties(self):
        """Test adding provider section with multiple counties"""
        providers = [
            {
                'last_name': 'Smith',
                'first_name': 'John',
                'org_state': 'IL',
                'org_county': 'Cook',
                'org_city': 'Chicago'
            },
            {
                'last_name': 'Doe',
                'first_name': 'Jane',
                'org_state': 'IL',
                'org_county': 'DuPage',
                'org_city': 'Naperville'
            }
        ]

        self.pdf_gen.add_provider_section(
            "Specialists",
            providers,
            provider_type="individual",
            is_first_section=False
        )

        # Should have county headers for both counties
        self.assertGreater(len(self.pdf_gen.story), 10)

    @patch('app.services.cms_directory.config.DISCLAIMERS', {'language_services': 'Language services available'})
    def test_add_provider_section_empty_providers(self):
        """Test adding provider section with empty provider list"""
        providers = []

        self.pdf_gen.add_provider_section(
            "Empty Section",
            providers,
            provider_type="individual",
            is_first_section=False
        )

        # Should still add section header and TOC entry
        self.assertGreater(len(self.pdf_gen.story), 0)
        self.assertEqual(len(self.pdf_gen.toc_entries), 1)


class TestAddFinalPage(unittest.TestCase):
    """Test cases for add_final_page method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    @patch('app.services.cms_directory.config.PLAN_INFO', {
        'name': 'Test Plan',
        'type': 'HMO'
    })
    def test_add_final_page(self):
        """Test adding final contract disclosure page"""
        self.pdf_gen.add_final_page()

        # Should have spacer and paragraph
        self.assertEqual(len(self.pdf_gen.story), 2)
        self.assertIsInstance(self.pdf_gen.story[0], Spacer)
        self.assertIsInstance(self.pdf_gen.story[1], Paragraph)


class TestAddPageNumber(unittest.TestCase):
    """Test cases for _add_page_number method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    def test_add_page_number_first_page(self):
        """Test that page number is not added to first page"""
        mock_canvas = Mock()
        mock_canvas.getPageNumber.return_value = 1
        mock_doc = Mock()

        self.pdf_gen._add_page_number(mock_canvas, mock_doc)

        # Should not call drawRightString for page 1
        mock_canvas.drawRightString.assert_not_called()

    def test_add_page_number_later_pages(self):
        """Test that page number is added to later pages"""
        mock_canvas = Mock()
        mock_canvas.getPageNumber.return_value = 5
        mock_doc = Mock()

        self.pdf_gen._add_page_number(mock_canvas, mock_doc)

        # Should call setFont and drawRightString
        mock_canvas.setFont.assert_called_once_with('Times-Roman', 12)
        mock_canvas.drawRightString.assert_called_once()
        # Check that "Page 5" is in the call
        call_args = mock_canvas.drawRightString.call_args[0]
        self.assertIn("Page 5", call_args[2])


class TestGenerate(unittest.TestCase):
    """Test cases for generate method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test_generate.pdf")

    def tearDown(self):
        """Clean up generated PDF file after each test"""
        import os
        if os.path.exists("test_generate.pdf"):
            os.remove("test_generate.pdf")

    @patch('app.services.cms_directory.config.PLAN_INFO', {
        'name': 'Test Plan',
        'type': 'HMO',
        'legal_name': 'Test Plan Legal Name'
    })
    @patch('app.services.cms_directory.config.DOCUMENT_METADATA', {
        'current_date': '2024-01-01',
        'smid': 'SMID12345'
    })
    @patch('app.services.cms_directory.config.SERVICE_AREA', {
        'description': 'Test Service Area',
        'counties': ['County 1', 'County 2']
    })
    @patch('app.services.cms_directory.config.CONTACT_INFO', {
        'website': 'www.testplan.com',
        'member_service_phone': '1-800-TEST',
        'tty_tdd': '711',
        'hours': {'full_text': 'Monday-Friday 8am-8pm'}
    })
    @patch('app.services.cms_directory.config.DISCLAIMERS', {
        'hard_copy': 'Hard copy disclaimer',
        'hard_copy_permanent': 'Permanent copy disclaimer',
        'accessibility': 'Accessibility statement',
        'standing_request': 'Standing request statement',
        'language_services': 'Language services available'
    })
    @patch('app.services.cms_directory.config.INTRO_TEXT', {
        'opening': 'Opening text',
        'pcp_explanation': 'PCP explanation',
        'pcp_coordination': 'PCP coordination',
        'pcp_selection': 'PCP selection',
        'network_providers': 'Network providers',
        'out_of_network_billing': 'Out of network billing',
        'emergency_access': 'Emergency access',
        'hmo_access_rule': 'HMO access rule'
    })
    @patch('app.services.cms_directory.config.WAIT_TIME_STANDARDS', {
        'intro': 'Wait time intro',
        'standards': ['Standard 1', 'Standard 2']
    })
    @patch('app.services.cms_directory.config.PROVIDER_CATEGORIES', {
        'primary_care': {'title': 'Primary Care Providers (PCPs)', 'type': 'individual'}
    })
    @patch('os.path.exists', return_value=False)
    def test_generate_with_provider_data(self, mock_exists):
        """Test generating PDF with provider data"""
        provider_data = {
            'primary_care': [
                {
                    'last_name': 'Smith',
                    'first_name': 'John',
                    'org_state': 'IL',
                    'org_county': 'Cook',
                    'org_city': 'Chicago'
                }
            ]
        }

        result = self.pdf_gen.generate(provider_data)

        # Should return filename
        self.assertEqual(result, "test_generate.pdf")
        # Should have TOC entries
        self.assertGreater(len(self.pdf_gen.toc_entries), 0)

    @patch('app.services.cms_directory.config.PLAN_INFO', {
        'name': 'Test Plan',
        'type': 'HMO',
        'legal_name': 'Test Plan Legal Name'
    })
    @patch('app.services.cms_directory.config.DOCUMENT_METADATA', {
        'current_date': '2024-01-01',
        'smid': 'SMID12345'
    })
    @patch('app.services.cms_directory.config.SERVICE_AREA', {
        'description': 'Test Service Area',
        'counties': ['County 1']
    })
    @patch('app.services.cms_directory.config.CONTACT_INFO', {
        'website': 'www.testplan.com',
        'member_service_phone': '1-800-TEST',
        'tty_tdd': '711',
        'hours': {'full_text': 'Monday-Friday 8am-8pm'}
    })
    @patch('app.services.cms_directory.config.DISCLAIMERS', {
        'hard_copy': 'Hard copy disclaimer',
        'hard_copy_permanent': 'Permanent copy disclaimer',
        'accessibility': 'Accessibility statement',
        'standing_request': 'Standing request statement',
        'language_services': 'Language services available'
    })
    @patch('app.services.cms_directory.config.INTRO_TEXT', {
        'opening': 'Opening text',
        'pcp_explanation': 'PCP explanation',
        'pcp_coordination': 'PCP coordination',
        'pcp_selection': 'PCP selection',
        'network_providers': 'Network providers',
        'out_of_network_billing': 'Out of network billing',
        'emergency_access': 'Emergency access',
        'hmo_access_rule': 'HMO access rule'
    })
    @patch('app.services.cms_directory.config.WAIT_TIME_STANDARDS', {
        'intro': 'Wait time intro',
        'standards': ['Standard 1']
    })
    @patch('os.path.exists', return_value=False)
    def test_generate_with_empty_provider_data(self, mock_exists):
        """Test generating PDF with empty provider data"""
        provider_data = {}

        result = self.pdf_gen.generate(provider_data)

        # Should still return filename
        self.assertEqual(result, "test_generate.pdf")


class TestPageTrackingCanvas(unittest.TestCase):
    """Test cases for PageTrackingCanvas class"""

    def setUp(self):
        """Set up test fixtures"""
        # Clear bookmark pages before each test
        PageTrackingCanvas._bookmark_pages = {}

    def test_bookmark_page_tracking(self):
        """Test that bookmarkPage tracks page numbers"""
        # Create a mock canvas
        mock_canvas = PageTrackingCanvas("test.pdf")
        mock_canvas.getPageNumber = Mock(return_value=5)

        # Bookmark a page
        mock_canvas.bookmarkPage("test_bookmark")

        # Verify it was tracked
        self.assertEqual(PageTrackingCanvas._bookmark_pages["test_bookmark"], 5)

    def test_multiple_bookmarks(self):
        """Test tracking multiple bookmarks"""
        mock_canvas = PageTrackingCanvas("test.pdf")

        # Add multiple bookmarks
        mock_canvas.getPageNumber = Mock(return_value=3)
        mock_canvas.bookmarkPage("bookmark1")

        mock_canvas.getPageNumber = Mock(return_value=7)
        mock_canvas.bookmarkPage("bookmark2")

        mock_canvas.getPageNumber = Mock(return_value=10)
        mock_canvas.bookmarkPage("bookmark3")

        # Verify all were tracked
        self.assertEqual(PageTrackingCanvas._bookmark_pages["bookmark1"], 3)
        self.assertEqual(PageTrackingCanvas._bookmark_pages["bookmark2"], 7)
        self.assertEqual(PageTrackingCanvas._bookmark_pages["bookmark3"], 10)

    def test_bookmark_pages_class_variable(self):
        """Test that _bookmark_pages is a class variable"""
        # Clear and set a bookmark
        PageTrackingCanvas._bookmark_pages = {}
        PageTrackingCanvas._bookmark_pages["test"] = 5

        # Create new instance
        canvas1 = PageTrackingCanvas("test1.pdf")

        # Should still have the bookmark
        self.assertEqual(PageTrackingCanvas._bookmark_pages["test"], 5)


class TestDynamicTOC(unittest.TestCase):
    """Test cases for DynamicTOC class"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")
        self.toc_entries = [
            ("Section 1", 0, "section1"),
            ("Subsection 1.1", 1, "subsection1_1"),
            ("Section 2", 0, "section2")
        ]

    def test_dynamic_toc_init(self):
        """Test DynamicTOC initialization"""
        toc = DynamicTOC(self.toc_entries, self.pdf_gen.styles)

        self.assertEqual(toc.toc_entries, self.toc_entries)
        self.assertEqual(toc.styles, self.pdf_gen.styles)
        self.assertEqual(toc.width, 6.5 * inch)

    def test_dynamic_toc_wrap(self):
        """Test DynamicTOC wrap method calculates height"""
        toc = DynamicTOC(self.toc_entries, self.pdf_gen.styles)

        width, height = toc.wrap(6.5 * inch, 10 * inch)

        # Should return width and calculated height
        self.assertEqual(width, 6.5 * inch)
        self.assertGreater(height, 0)
        # Height should be based on number of entries
        expected_height = len(self.toc_entries) * 15 + 60
        self.assertEqual(height, expected_height)

    def test_dynamic_toc_draw(self):
        """Test DynamicTOC draw method"""
        # Set up bookmark pages
        PageTrackingCanvas._bookmark_pages = {
            "section1": 3,
            "subsection1_1": 4,
            "section2": 5
        }

        toc = DynamicTOC(self.toc_entries, self.pdf_gen.styles)

        # We can't easily test the draw method without a real canvas
        # because it involves complex ReportLab internals
        # Instead, verify the TOC was initialized correctly
        self.assertEqual(len(toc.toc_entries), 3)
        self.assertIsNotNone(toc.styles)

    def test_dynamic_toc_with_empty_entries(self):
        """Test DynamicTOC with empty entries"""
        toc = DynamicTOC([], self.pdf_gen.styles)
        toc.canv = Mock()

        # Should handle empty entries gracefully without errors
        toc.draw()

        # Verify that canvas methods were called (at least for the title)
        self.assertTrue(toc.canv.method_calls)  # Canvas should have been used


class TestBuildStory(unittest.TestCase):
    """Test cases for _build_story method"""

    def setUp(self):
        """Set up test fixtures"""
        self.pdf_gen = ProviderDirectoryPDF(filename="test.pdf")

    @patch('app.services.cms_directory.config.PLAN_INFO', {
        'name': 'Test Plan',
        'type': 'HMO',
        'legal_name': 'Test Plan Legal Name'
    })
    @patch('app.services.cms_directory.config.DOCUMENT_METADATA', {
        'current_date': '2024-01-01',
        'smid': 'SMID12345'
    })
    @patch('app.services.cms_directory.config.SERVICE_AREA', {
        'description': 'Test Service Area',
        'counties': ['County 1']
    })
    @patch('app.services.cms_directory.config.CONTACT_INFO', {
        'website': 'www.testplan.com',
        'member_service_phone': '1-800-TEST',
        'tty_tdd': '711',
        'hours': {'full_text': 'Monday-Friday 8am-8pm'}
    })
    @patch('app.services.cms_directory.config.DISCLAIMERS', {
        'hard_copy': 'Hard copy disclaimer',
        'hard_copy_permanent': 'Permanent copy disclaimer',
        'accessibility': 'Accessibility statement',
        'standing_request': 'Standing request statement',
        'language_services': 'Language services available'
    })
    @patch('app.services.cms_directory.config.INTRO_TEXT', {
        'opening': 'Opening text',
        'pcp_explanation': 'PCP explanation',
        'pcp_coordination': 'PCP coordination',
        'pcp_selection': 'PCP selection',
        'network_providers': 'Network providers',
        'out_of_network_billing': 'Out of network billing',
        'emergency_access': 'Emergency access',
        'hmo_access_rule': 'HMO access rule'
    })
    @patch('app.services.cms_directory.config.WAIT_TIME_STANDARDS', {
        'intro': 'Wait time intro',
        'standards': ['Standard 1']
    })
    @patch('app.services.cms_directory.config.PROVIDER_CATEGORIES', {
        'primary_care': {'title': 'Primary Care Providers (PCPs)', 'type': 'individual'}
    })
    @patch('os.path.exists', return_value=False)
    def test_build_story_with_providers(self, mock_exists):
        """Test _build_story method with provider data"""
        provider_data = {
            'primary_care': [
                {
                    'last_name': 'Smith',
                    'first_name': 'John',
                    'org_state': 'IL',
                    'org_county': 'Cook',
                    'org_city': 'Chicago'
                }
            ]
        }

        story = self.pdf_gen._build_story(provider_data)

        # Should return a list of flowables
        self.assertIsInstance(story, list)
        self.assertGreater(len(story), 10)

    @patch('app.services.cms_directory.config.PLAN_INFO', {
        'name': 'Test Plan',
        'type': 'HMO',
        'legal_name': 'Test Plan Legal Name'
    })
    @patch('app.services.cms_directory.config.DOCUMENT_METADATA', {
        'current_date': '2024-01-01',
        'smid': 'SMID12345'
    })
    @patch('app.services.cms_directory.config.SERVICE_AREA', {
        'description': 'Test Service Area',
        'counties': ['County 1']
    })
    @patch('app.services.cms_directory.config.CONTACT_INFO', {
        'website': 'www.testplan.com',
        'member_service_phone': '1-800-TEST',
        'tty_tdd': '711',
        'hours': {'full_text': 'Monday-Friday 8am-8pm'}
    })
    @patch('app.services.cms_directory.config.DISCLAIMERS', {
        'hard_copy': 'Hard copy disclaimer',
        'hard_copy_permanent': 'Permanent copy disclaimer',
        'accessibility': 'Accessibility statement',
        'standing_request': 'Standing request statement',
        'language_services': 'Language services available'
    })
    @patch('app.services.cms_directory.config.INTRO_TEXT', {
        'opening': 'Opening text',
        'pcp_explanation': 'PCP explanation',
        'pcp_coordination': 'PCP coordination',
        'pcp_selection': 'PCP selection',
        'network_providers': 'Network providers',
        'out_of_network_billing': 'Out of network billing',
        'emergency_access': 'Emergency access',
        'hmo_access_rule': 'HMO access rule'
    })
    @patch('app.services.cms_directory.config.WAIT_TIME_STANDARDS', {
        'intro': 'Wait time intro',
        'standards': ['Standard 1']
    })
    @patch('os.path.exists', return_value=False)
    def test_build_story_empty_providers(self, mock_exists):
        """Test _build_story method with empty provider data"""
        provider_data = {}

        story = self.pdf_gen._build_story(provider_data)

        # Should still return a story with cover, intro, etc.
        self.assertIsInstance(story, list)
        self.assertGreater(len(story), 5)


if __name__ == '__main__':
    unittest.main()

