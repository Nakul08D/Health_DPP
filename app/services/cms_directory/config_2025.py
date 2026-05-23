"""
Configuration Module for CMS Provider Directory Generation - 2025
Contains all plan-specific metadata and constants for 2025 HMO plan
"""

import os
from datetime import datetime

# ================================================
# PLAN INFORMATION
# ================================================
PLAN_INFO = {
    "name": "Healthy Mississippi (HMO)",
    "legal_name": "Healthy Mississippi, Inc.",
    "type": "HMO Plan",
    "contract_number": "H8879_001",
    "year": "2025",
    "identifiers": ["SCMS", "MPCN"],  # Both map to this plan
}

# ================================================
# CONTACT INFORMATION
# ================================================
CONTACT_INFO = {
    "member_service_phone": "833-201-6413",
    "tty_tdd": "711",
    "website": "www.healthy-ms.com",
    "email": "healthymsplan@healthy-ms.com",
    "hours": {
        "october_march": "8:00 am – 8:00 pm CST, 7 days a week",
        "april_september": "8:00 am – 8:00 pm CST, Monday through Friday",
        "full_text": "8:00 am – 8:00 pm CST 7 days a week from October 1 to March 31, and Monday through Friday from April 1 to September 30"
    }
}

# ================================================
# SERVICE AREA
# ================================================
SERVICE_AREA = {
    "state": "Mississippi",
    "county_count": 71,
    "counties": [
        "Alcorn", "Amite", "Attala", "Benton", "Calhoun", "Chickasaw", "Choctaw",
        "Claiborne", "Clarke", "Clay", "Copiah", "Covington", "DeSoto", "Forrest",
        "Franklin", "George", "Greene", "Grenada", "Hancock", "Harrison", "Hinds",
        "Holmes", "Issaquena", "Itawamba", "Jasper", "Jefferson", "Jefferson Davis",
        "Jones", "Kemper", "Lafayette", "Lamar", "Lauderdale", "Lawrence", "Leake",
        "Leflore", "Lincoln", "Lowndes", "Madison", "Marion", "Marshall", "Monroe",
        "Neshoba", "Newton", "Noxubee", "Oktibbeha", "Panola", "Pearl River", "Perry",
        "Pike", "Pontotoc", "Prentiss", "Quitman", "Rankin", "Scott", "Sharkey",
        "Simpson", "Smith", "Stone", "Tallahatchie", "Tate", "Tippah", "Tishomingo",
        "Tunica", "Union", "Walthall", "Warren", "Wayne", "Webster", "Winston",
        "Yalobusha", "Yazoo"
    ],
}

# Build service area description
SERVICE_AREA["description"] = f"our {SERVICE_AREA['county_count']} county service area: " + ", ".join(SERVICE_AREA['counties']) + " county."

# ================================================
# APPOINTMENT WAIT TIME STANDARDS
# ================================================
WAIT_TIME_STANDARDS = {
    "title": "Appointment Wait Time Standards",
    "intro": "Medicare Advantage plans are required to maintain written standards for the amount of time members should have to wait to have an appointment scheduled for primary care and behavioral health services. Healthy Mississippi, Inc. meets CMS' minimum standards as follows:",
    "standards": [
        "Urgently needed services or emergency—immediately;",
        "Services that are not emergency or urgently needed, but the enrollee requires medical attention—within 7 business days; and",
        "Routine and preventive care—within 30 business days."
    ]
}

# ================================================
# PROVIDER CATEGORY MAPPINGS (API-based)
# ================================================
PROVIDER_CATEGORIES = {
    "primary_care": {
        "title": "Primary Care Providers (PCPs)",
        "type": "individual",
        "api_endpoint": "/cms-directory-pdf/primary-care"
    },
    "specialists": {
        "title": "Specialists",
        "type": "individual",
        "api_endpoint": "/cms-directory-pdf/specialists"
    },
    "hospitals": {
        "title": "Hospitals",
        "type": "facility",
        "api_endpoint": "/cms-directory-pdf/hospitals"
    },
    "skilled_nursing_facilities": {
        "title": "Skilled Nursing Facilities",
        "type": "facility",
        "api_endpoint": "/cms-directory-pdf/skilled-nursing-facilities"
    },
    "mental_health": {
        "title": "Outpatient Mental Health Providers",
        "type": "individual",
        "api_endpoint": "/cms-directory-pdf/mental-health"
    }
}

# ================================================
# STANDARD DISCLAIMERS
# ================================================
DISCLAIMERS = {
    "language_services": "Please contact the provider's office for information about language services and cultural capabilities.",
    "accessibility": "You can get this information for free in other formats, such as large print, braille, or audio. Call our toll-free number at 833-201-6413.",
    "standing_request": "Your request for the provider directory in an accessible format or language will be applied on a standing basis unless you request otherwise.",
    "hard_copy": f"To request a hard copy of {PLAN_INFO['name']}'s provider directory, please call our Member Service Department at {CONTACT_INFO['member_service_phone']}, {CONTACT_INFO['hours']['full_text']}. {PLAN_INFO['name']} will mail a hard copy of the provider directory to you within three (3) business days of your request. {PLAN_INFO['name']} may ask whether your request for a hard copy is a one-time request or if you are requesting to receive the provider directory in hard copy permanently.",
    "hard_copy_permanent": f"If you request it, your request for hard copies of the provider directory remains until you leave {PLAN_INFO['name']} or request that hard copies be discontinued.",
    "network_tiers": "Network Tier 1 providers may have lower cost sharing than Tier 2 providers. Please refer to your Evidence of Coverage (EOC) for specific cost sharing information.",
}

# ================================================
# HMO SPECIFIC TEXT (2025)
# ================================================
INTRO_TEXT = {
    "opening": f"This directory provides a list of {PLAN_INFO['name']}'s network providers.",

    "pcp_explanation": "A PCP (Primary Care Physician) is a healthcare provider who helps you manage your health. They're the first person you talk to when you have a health issue or medical problem that's not an emergency. Your PCP may refer you to a specialist for additional care. Our plan does not require referrals from your PCP, so you are not required to see your PCP before seeing a specialist. As an example, a specialist could be a podiatrist, a gynecologist, or a dermatologist.",

    "pcp_coordination": "Your PCP can help coordinate care between you and your specialists. Depending on the type of services, your PCP may be required to get prior authorization.",

    "pcp_selection": "You will have to choose one of our network providers listed in this directory to be your Primary Care Provider (PCP). Generally, you must get your health care services from your PCP. A PCP may be a Family Medicine Provider, Nurse Practitioner, Physician Assistant, Internist, and Internal Medicine.",

    "network_providers": "The network providers listed in this directory have agreed to provide you with your health care services. You may go to any of our network providers listed in this directory; however, some services may require a referral. Your PCP can help you if a service requires a referral. Other providers are available in our network. Our Network is tiered. Tier 1 has the lowest costs, Tier 2 has mid-range costs, and Tier 3 has the highest costs.",

    "out_of_network_billing": f"If you see an out-of-network provider, and get a bill, please contact us to help process it and determine if you have any payment responsibility. You can call us, email us, or you can send the bill with detailed information to us at:<br/>&nbsp;<br/>{PLAN_INFO['legal_name']}<br/>10 Canebrake Boulevard, Suite 110<br/>Flowood, MS 39232<br/>{CONTACT_INFO['email']}",

    "emergency_access": "Our plan allows you to go anywhere in an emergency, or to a qualified urgent care provider outside of our service area. If you are experiencing an emergency, please go to the closest emergency or urgent facility.",

    "hmo_access_rule": f"You must use network providers except in emergency or urgent care situations. If you obtain routine care from out-of-network providers, neither Medicare nor {PLAN_INFO['name']} will be responsible for the costs.",
}

# ================================================
# DOCUMENT METADATA
# ================================================
def get_document_metadata():
    """Generate document metadata with current date/time"""
    now = datetime.now()
    return {
        "current_date": now.strftime("%B %d, %Y"),
        "smid": "H8879_A6F1L3_C",  # This is only for 2025!
        "filename_pattern": "CMS_Provider_Directory.pdf",
        "copy_filename_pattern": f"CMS_Provider_Directory_{now.strftime('%Y%m%d')}.pdf",
    }

# Static metadata (for backward compatibility, but dates will be stale)
DOCUMENT_METADATA = {
    "smid": "H8879_A6F1L3_C",  # This is only for 2025!
    "filename_pattern": "CMS_Provider_Directory.pdf",
    # Note: current_date and copy_filename_pattern should use get_document_metadata()
}

# ================================================
# PDF FORMATTING SETTINGS
# ================================================
PDF_SETTINGS = {
    "page_size": "LETTER",
    "margins": {
        "top": 72,    # 1 inch
        "bottom": 72,
        "left": 72,
        "right": 72
    },
    "fonts": {
        "title": ("Times-Bold", 12),
        "section_header": ("Times-Bold", 12),
        "subsection": ("Times-Bold", 12),
        "body": ("Times-Roman", 12),
        "footer": ("Times-Roman", 12)
    }
}

# ================================================
# TABLE OF CONTENTS SECTIONS
# ================================================
# Note: TOC is now dynamically generated with actual page numbers
# This list is kept for reference but not used directly in PDF generation
TOC_SECTIONS = [
    "Section 1 – Introduction",
    f"What is the service area for {PLAN_INFO['name']}?",
    f"How do you find {PLAN_INFO['name']} providers that serve your area?",
    "Section 2 – List of Network Providers",
    "Primary Care Providers (PCPs)",
    "Specialists",
    "Hospitals",
    "Skilled Nursing Facilities (SNFs)",
    "Outpatient Mental Health Providers",
]

# ================================================
# PROVIDER LISTING FORMAT
# ================================================
PROVIDER_FORMAT = {
    "individual": [
        "name",           # Last, First Middle Suffix
        "specialty",      # If applicable
        "org_name",       # Practice name
        "address",        # Full address
        "phone",          # Phone number
        "accepting",      # Accepting new patients
        "languages"       # Language disclaimer
    ],
    "facility": [
        "org_name",       # Facility name
        "address",        # Full address
        "phone",          # Phone number
        "accepting",      # Accepting new patients
        "languages"       # Language disclaimer
    ]
}
