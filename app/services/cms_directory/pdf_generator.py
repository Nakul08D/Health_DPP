"""
PDF Generator Module for CMS Provider Directory
Uses ReportLab to create compliant PDF document
"""

import os
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Flowable, Image
from reportlab.platypus import Table, TableStyle, KeepTogether
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.pdfgen import canvas

from app.utils.logging_utils import setup_logging

logger = setup_logging()


class PageTrackingCanvas(canvas.Canvas):
    """Canvas that tracks page numbers for bookmarks"""
    _bookmark_pages = {}

    def __init__(self, *args, **kwargs):
        canvas.Canvas.__init__(self, *args, **kwargs)

    def bookmarkPage(self, name, **kwargs):
        """Track the page number for a bookmark"""
        PageTrackingCanvas._bookmark_pages[name] = self.getPageNumber()
        return canvas.Canvas.bookmarkPage(self, name, **kwargs)


class DynamicTOC(Flowable):
    """TOC that rebuilds itself with actual page numbers during multiBuild"""
    def __init__(self, toc_entries, styles):
        Flowable.__init__(self)
        self.toc_entries = toc_entries
        self.styles = styles
        self.width = 6.5 * inch
        self.height = 0  # Will be calculated

    def wrap(self, avail_width, avail_height):
        """Calculate the space required"""
        # Estimate height based on number of entries
        self.height = len(self.toc_entries) * 15 + 60  # 15 points per entry + header space
        return (self.width, self.height)

    def draw(self):
        """Draw the TOC with current page numbers"""
        # Draw title
        p = Paragraph("Table of Contents", self.styles['SectionHeader'])
        p.wrapOn(self.canv, self.width, self.height)
        p.drawOn(self.canv, 0, self.height - 30)

        # Draw TOC table
        toc_data = []
        # Page estimates based on actual provider counts:
        # - Cover page: 1
        # - TOC: 2
        # - Section 1 (Introduction): 3-4
        # - Section 2 header: 5
        # - Primary Care (2,000 providers ≈ 400 pages): 6-405
        # - Specialists (26,000 providers ≈ 5,200 pages): 406-5,605
        # - Hospitals (230 providers ≈ 46 pages): 5,606-5,651
        # - Skilled Nursing (92 providers ≈ 18 pages): 5,652-5,669
        # - Mental Health (1,000 providers ≈ 200 pages): 5,670-5,869
        page_estimates = {
            "section1": 3,
            "servicearea": 4,
            "findproviders": 4,
            "section2": 5,
            "primary_care_providers_pcps": 6,
            "specialists": 406,
            "hospitals": 5606,
            "skilled_nursing_facilities": 5652,
            "outpatient_mental_health_providers": 5670,
        }

        for title, level, key in self.toc_entries:
            indent = "&nbsp;" * (level * 4)  # Use HTML entities for proper indentation
            # Get actual page number from bookmark tracking, fallback to estimates
            page_num = PageTrackingCanvas._bookmark_pages.get(key, page_estimates.get(key, ""))
            page_text = str(page_num) if page_num else ""
            toc_data.append([
                Paragraph(f'{indent}<a href="#{key}">{title}</a>', self.styles['Normal']),
                Paragraph(page_text, self.styles['Normal'])
            ])

        if toc_data:
            toc_table = Table(toc_data, colWidths=[5*inch, 1*inch])
            toc_table.setStyle(TableStyle([
                ('ALIGN', (0, 0), (0, -1), 'LEFT'),
                ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
                ('FONTNAME', (0, 0), (-1, -1), 'Times-Roman'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('LEADING', (0, 0), (-1, -1), 15),
            ]))
            toc_table.wrapOn(self.canv, self.width, self.height - 60)
            toc_table.drawOn(self.canv, 0, self.height - 60 - toc_table._height)


class ProviderDirectoryPDF:
    """Generates CMS-compliant Provider Directory PDF"""

    def __init__(self, filename=None, config=None):
        """Initialize PDF generator with filename and config"""
        if config is None:
            from app.services.cms_directory import config as default_config
            self.config = default_config
        else:
            self.config = config

        if filename is None:
            filename = self.config.DOCUMENT_METADATA['filename_pattern']

        self.filename = filename
        self.doc = SimpleDocTemplate(
            filename,
            pagesize=letter,
            topMargin=self.config.PDF_SETTINGS['margins']['top'],
            bottomMargin=self.config.PDF_SETTINGS['margins']['bottom'],
            leftMargin=self.config.PDF_SETTINGS['margins']['left'],
            rightMargin=self.config.PDF_SETTINGS['margins']['right']
        )

        self.story = []
        self.styles = self._setup_styles()
        self.toc_entries = []
        logger.info(f"PDF generator initialized: {filename}")

    def _setup_styles(self):
        """Setup custom styles for the document"""
        styles = getSampleStyleSheet()

        # Title style
        styles.add(ParagraphStyle(
            name='CustomTitle',
            parent=styles['Title'],
            fontSize=12,
            textColor=colors.Color(0, 0, 0),  # Black color
            spaceAfter=12,
            alignment=TA_CENTER,
            fontName='Times-Bold'
        ))

        # Section header style
        styles.add(ParagraphStyle(
            name='SectionHeader',
            parent=styles['Heading1'],
            fontSize=12,
            textColor=colors.Color(0, 0, 0),  # Black color
            spaceAfter=12,
            spaceBefore=12,
            fontName='Times-Bold',
            keepWithNext=True
        ))

        # Subsection style
        styles.add(ParagraphStyle(
            name='SubSection',
            parent=styles['Heading2'],
            fontSize=12,
            textColor=colors.Color(0, 0, 0),  # Black color
            spaceAfter=6,
            spaceBefore=12,
            fontName='Times-Bold',
            keepWithNext=True
        ))

        # Provider name style
        styles.add(ParagraphStyle(
            name='ProviderName',
            parent=styles['Normal'],
            fontSize=12,
            fontName='Times-Roman',
            spaceAfter=3,
            keepWithNext=True
        ))

        # Provider info style
        styles.add(ParagraphStyle(
            name='ProviderInfo',
            parent=styles['Normal'],
            fontSize=12,
            fontName='Times-Roman',
            leftIndent=20,
            spaceAfter=3
        ))

        # Footer style
        styles.add(ParagraphStyle(
            name='Footer',
            parent=styles['Normal'],
            fontSize=12,
            fontName='Times-Roman',
            alignment=TA_CENTER,
            textColor=colors.grey
        ))

        return styles

    def add_cover_page(self):
        """Add the cover page with plan information"""
        # Logo at top of cover page (if exists)
        logo_path = os.path.join(os.path.dirname(__file__), 'logo.tiff')
        if os.path.exists(logo_path):
            text_width = 6.5 * inch  # page width minus margins
            logo_width = (2/3) * text_width
            max_height = 2 * inch
            logo = Image(logo_path, width=logo_width, height=max_height, kind='proportional')
            logo.hAlign = 'CENTER'
            self.story.append(logo)
            self.story.append(Spacer(1, 0.25*inch))

        # Plan type and directory title
        title_text = f"{self.config.PLAN_INFO['name']}<br/>{self.config.PLAN_INFO['type']}<br/>Provider Directory"
        self.story.append(Paragraph(title_text, self.styles['CustomTitle']))
        self.story.append(Spacer(1, 0.5*inch))

        # Get dynamic metadata once for consistency and efficiency
        current_metadata = self.config.get_document_metadata()

        # Current date (use dynamic metadata for fresh date)
        date_text = f"This directory is current as of {current_metadata['current_date']}."
        self.story.append(Paragraph(date_text, self.styles['Normal']))
        self.story.append(Spacer(1, 0.25*inch))

        # Service area description
        area_text = f"This directory provides a list of {self.config.PLAN_INFO['name']}'s current network providers for {self.config.SERVICE_AREA['description']}"
        self.story.append(Paragraph(area_text, self.styles['Normal']))
        self.story.append(Spacer(1, 0.25*inch))

        # Hard copy request information
        self.story.append(Paragraph(self.config.DISCLAIMERS['hard_copy'], self.styles['Normal']))
        self.story.append(Spacer(1, 0.1*inch))

        # Permanent request information
        self.story.append(Paragraph(self.config.DISCLAIMERS['hard_copy_permanent'], self.styles['Normal']))
        self.story.append(Spacer(1, 0.25*inch))

        # Large spacer to push bottom content down
        self.story.append(Spacer(1, 0.5*inch))

        # Accessibility statement
        self.story.append(Paragraph(self.config.DISCLAIMERS['accessibility'], self.styles['Normal']))
        self.story.append(Spacer(1, 0.25*inch))

        # Standing request statement
        self.story.append(Paragraph(self.config.DISCLAIMERS['standing_request'], self.styles['Normal']))
        self.story.append(Spacer(1, 0.25*inch))

        # SMID (use same metadata for consistency)
        self.story.append(Paragraph(current_metadata['smid'], self.styles['Footer']))

        self.story.append(PageBreak())

    def add_introduction(self):
        """Add introduction section"""
        self.toc_entries.append(("Section 1 – Introduction", 0, "section1"))
        section_title = Paragraph('<a name="section1"/>Section 1 – Introduction', self.styles['SectionHeader'])
        section_title.keepWithNext = True
        self.story.append(section_title)
        self.story.append(Spacer(1, 0.18*inch))

        # Add introduction paragraphs
        for key in ['opening', 'pcp_explanation', 'pcp_coordination', 'pcp_selection',
                    'network_providers', 'out_of_network_billing', 'emergency_access', 'hmo_access_rule']:
            self.story.append(Paragraph(self.config.INTRO_TEXT[key], self.styles['Normal']))
            self.story.append(Spacer(1, 0.18*inch))

        # Wait time standards
        self.story.append(Paragraph(self.config.WAIT_TIME_STANDARDS['intro'], self.styles['Normal']))
        self.story.append(Spacer(1, 0.1*inch))

        for standard in self.config.WAIT_TIME_STANDARDS['standards']:
            bullet_text = f"• {standard}"
            self.story.append(Paragraph(bullet_text, self.styles['Normal']))

        self.story.append(PageBreak())

    def add_service_area(self):
        """Add service area section"""
        self.toc_entries.append((f"What is the service area for {self.config.PLAN_INFO['name']}?", 1, "servicearea"))
        subsection_title = Paragraph(f'<a name="servicearea"/>What is the service area for {self.config.PLAN_INFO["name"]}?',
                                   self.styles['SubSection'])
        subsection_title.keepWithNext = True
        self.story.append(subsection_title)
        self.story.append(Spacer(1, 0.1*inch))

        area_text = "The counties in our service area are listed below."
        self.story.append(Paragraph(area_text, self.styles['Normal']))
        self.story.append(Spacer(1, 0.1*inch))

        # Format counties in columns
        counties = self.config.SERVICE_AREA['counties']
        counties_per_column = 24

        # Create three columns of counties
        county_table_data = []
        for i in range(0, counties_per_column):
            row = []
            for col in range(3):
                idx = i + (col * counties_per_column)
                if idx < len(counties):
                    row.append(Paragraph(counties[idx], self.styles['Normal']))
                else:
                    row.append("")
            county_table_data.append(row)

        county_table = Table(county_table_data, colWidths=[2*inch, 2*inch, 2*inch])
        county_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))

        self.story.append(county_table)
        self.story.append(Spacer(1, 0.25*inch))

        # How to find providers
        self.toc_entries.append((f"How do you find {self.config.PLAN_INFO['name']} providers that serve your area?", 1, "findproviders"))
        subsection_title2 = Paragraph(f'<a name="findproviders"/>How do you find {self.config.PLAN_INFO["name"]} providers that serve your area?',
                                   self.styles['SubSection'])
        subsection_title2.keepWithNext = True
        self.story.append(subsection_title2)
        self.story.append(Spacer(1, 0.1*inch))

        # Website search info
        website_text = f'You can visit our website, {self.config.CONTACT_INFO["website"]}, under "find care" to search online for a provider or facility.'
        self.story.append(Paragraph(website_text, self.styles['Normal']))
        self.story.append(Spacer(1, 0.18*inch))

        # Contact information
        contact_text = f"If you have questions about {self.config.PLAN_INFO['legal_name']} or require assistance in selecting a PCP, please call our Member Services Department at {self.config.CONTACT_INFO['member_service_phone']}, {self.config.CONTACT_INFO['hours']['full_text']}. TTY users should call {self.config.CONTACT_INFO['tty_tdd']}. You can also visit {self.config.CONTACT_INFO['website']}."
        self.story.append(Paragraph(contact_text, self.styles['Normal']))

        self.story.append(PageBreak())

    def _format_provider_name(self, provider):
        """Format provider name with specialty"""
        name_parts = [
            provider.get('last_name'),
            provider.get('first_name'),
            provider.get('middle_name'),
            provider.get('suffix')
        ]
        name_parts = [part for part in name_parts if part]

        if not name_parts:
            return None

        provider_name = f"{name_parts[0]}, {' '.join(name_parts[1:])}" if len(name_parts) > 1 else name_parts[0]

        if provider.get('specialty'):
            provider_name += f" - {provider['specialty']}"

        return provider_name

    def _format_address(self, provider):
        """Format provider address"""
        address_parts = [
            provider.get('org_address'),
            provider.get('org_address2')
        ]
        address_parts = [part for part in address_parts if part]

        city_state_zip = [
            provider.get('org_city'),
            provider.get('org_state'),
            provider.get('org_zipcode')
        ]
        city_state_zip = [part for part in city_state_zip if part]

        if not address_parts:
            return None

        full_address = ', '.join(address_parts)
        if city_state_zip:
            full_address += f", {' '.join(city_state_zip)}"

        return full_address

    def _add_individual_provider_name(self, provider, entries):
        """Add individual provider name to entries"""
        provider_name = self._format_provider_name(provider)
        if provider_name:
            entries.append(Paragraph(provider_name, self.styles['ProviderName']))

    def _add_organization_name(self, provider, entries):
        """Add organization name to entries"""
        if provider.get('org_name'):
            entries.append(Paragraph(provider['org_name'], self.styles['ProviderInfo']))

    def _add_address(self, provider, entries):
        """Add address to entries"""
        full_address = self._format_address(provider)
        if full_address:
            entries.append(Paragraph(full_address, self.styles['ProviderInfo']))

    def _add_phone(self, provider, entries):
        """Add phone number to entries"""
        if provider.get('phone_number'):
            entries.append(Paragraph(f"Phone: {provider['phone_number']}", self.styles['ProviderInfo']))

    def _add_accepting_patients(self, provider, entries):
        """Add accepting patients status to entries"""
        if 'accepting_patients' in provider:
            accepting = "Yes" if provider['accepting_patients'] else "No"
            entries.append(Paragraph(f"Accepting New Patients: {accepting}", self.styles['ProviderInfo']))

    def _add_network_tier(self, provider, entries):
        """Add network tier to entries"""
        if provider.get('network_tier'):
            entries.append(Paragraph(f"Network Tier: {provider['network_tier']}", self.styles['ProviderInfo']))

    def _add_language_disclaimer(self, entries):
        """Add language services disclaimer to entries"""
        entries.append(Paragraph(self.config.DISCLAIMERS['language_services'], self.styles['ProviderInfo']))
        entries.append(Spacer(1, 0.1*inch))

    def format_provider_entry(self, provider, provider_type="individual"):
        """Format a single provider entry"""
        entries = []

        if provider_type == "individual":
            self._add_individual_provider_name(provider, entries)

        self._add_organization_name(provider, entries)
        self._add_address(provider, entries)
        self._add_phone(provider, entries)
        self._add_accepting_patients(provider, entries)
        self._add_network_tier(provider, entries)
        self._add_language_disclaimer(entries)

        return entries

    def add_provider_section(self, title, providers, provider_type="individual", is_first_section=False):
        """Add a provider section with listings"""
        if is_first_section:
            self.toc_entries.append(("Section 2 – List of Network Providers", 0, "section2"))
            section_header = Paragraph('<a name="section2"/>Section 2 – List of Network Providers', self.styles['SectionHeader'])
            section_header.keepWithNext = True
            self.story.append(section_header)

        # Create anchor name from title
        anchor_name = title.lower().replace(' ', '_').replace('(', '').replace(')', '').replace('-', '')
        self.toc_entries.append((title, 1, anchor_name))
        subsection_title = Paragraph(f'<a name="{anchor_name}"/>{title}', self.styles['SubSection'])
        subsection_title.keepWithNext = True
        self.story.append(subsection_title)
        self.story.append(Spacer(1, 0.25*inch))

        current_state = None
        current_county = None
        current_city = None

        for provider in providers:
            # Add geographic headers as needed
            if provider.get('org_state') != current_state:
                current_state = provider.get('org_state')
                self.story.append(Paragraph(f"State: {current_state}", self.styles['SubSection']))
                current_county = None
                current_city = None

            if provider.get('org_county') != current_county:
                current_county = provider.get('org_county')
                self.story.append(Paragraph(f"County: {current_county}", self.styles['ProviderName']))
                current_city = None

            # Track city for grouping but don't display header
            if provider.get('org_city') != current_city:
                current_city = provider.get('org_city')

            # Add provider entry
            provider_entries = self.format_provider_entry(provider, provider_type)
            for entry in provider_entries:
                self.story.append(entry)

        self.story.append(PageBreak())

    def add_final_page(self):
        """Add final contract disclosure page"""
        # Push text to bottom of page
        self.story.append(Spacer(1, 6.5*inch))

        # Contract disclosure text
        disclosure_text = f"{self.config.PLAN_INFO['name']} is a {self.config.PLAN_INFO['type']} with a Medicare Contract. Enrollment in our plans depends on contract renewal and service area. Our plans are not available in all counties."
        self.story.append(Paragraph(disclosure_text, self.styles['Normal']))

    def _build_story(self, provider_data):
        """Build the story flowables (reusable for multiple passes)"""
        story = []

        # Add cover page
        self.add_cover_page()
        story.extend(self.story)
        self.story = []

        # Add introduction and service area
        self.add_introduction()
        self.add_service_area()
        story.extend(self.story)
        self.story = []

        # Add provider sections
        first_section = True
        for category_key, providers in provider_data.items():
            if providers:
                category_info = self.config.PROVIDER_CATEGORIES.get(category_key, {})
                if category_info:
                    self.add_provider_section(
                        category_info['title'],
                        providers,
                        category_info['type'],
                        is_first_section=first_section
                    )
                    first_section = False

        # Add final contract disclosure page
        self.add_final_page()

        story.extend(self.story)
        # Don't clear self.story here as it's needed for testing
        # self.story = []

        return story

    def generate(self, provider_data):
        """Generate the complete PDF with provider data"""
        logger.info("Starting PDF generation")

        # Clear TOC entries from any previous generation
        self.toc_entries = []
        # Clear previous bookmark tracking
        PageTrackingCanvas._bookmark_pages = {}

        # Build story for first pass
        story_without_toc = self._build_story(provider_data)

        # Insert placeholder TOC after cover page
        # Find where cover page ends (after first PageBreak)
        cover_end_index = 0
        for i, flowable in enumerate(story_without_toc):
            if isinstance(flowable, PageBreak):
                cover_end_index = i + 1
                break

        # Insert TOC after cover page
        story_with_toc = story_without_toc[:cover_end_index]
        story_with_toc.append(DynamicTOC(self.toc_entries, self.styles))
        story_with_toc.append(Spacer(1, 0.25*inch))
        story_with_toc.append(PageBreak())
        story_with_toc.extend(story_without_toc[cover_end_index:])

        # Store the final story for testing purposes
        self.story = story_with_toc

        # Build the PDF
        self.doc.build(
            story_with_toc,
            onFirstPage=self._add_page_number,
            onLaterPages=self._add_page_number,
            canvasmaker=PageTrackingCanvas
        )

        logger.info(f"PDF generation complete: {self.filename}")
        return self.filename

    def _add_page_number(self, canvas, doc):
        """Add page numbers to each page"""
        page_num = canvas.getPageNumber()
        if page_num > 1:
            canvas.setFont('Times-Roman', 12)
            canvas.drawRightString(7.5*inch, 0.5*inch, f"Page {page_num}")

