"""
CMS Provider Directory PDF Generation Job

This job generates the CMS Provider Directory PDF daily at 12:15 AM.
It fetches provider data from Core API, generates a CMS-compliant PDF,
and uploads it to S3.

The job can be run manually or scheduled via the job scheduler.
When scheduled, the job automatically detects the current year and uses
the appropriate configuration (2025 for HMO, 2026+ for HMO-POS).

Usage:
    # Run manually with specific year
    python -m app.jobs.cms_directory_job 2025
    python -m app.jobs.cms_directory_job 2026

    # Run manually with default year (2025)
    python -m app.jobs.cms_directory_job

Scheduled Execution:
    - Automatically detects current year from system date
    - Uses 2025 config for years < 2025 (fallback)
    - Uses 2026 config for years > 2026 (future-proof)

Environment Variables:
    - COREAPI_BASE_URL: Base URL for Core API (default: http://localhost:8006)
    - S3_BUCKET: S3 bucket name for PDF uploads
    - API_ENV: Environment (local/development/production)
    - ENABLE_CMS_DIRECTORY_JOB: Set to 'true' to enable scheduled job
"""

import logging
import sys
import os
import argparse
from pathlib import Path
from typing import Optional, List

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.cms_directory_service import CMSDirectoryService
from app.constants import API_ENV, ENV_S3_BUCKET

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def main(cli_args: Optional[List[str]] = None):
    """
    Main function to execute CMS Provider Directory PDF generation.

    Supports year argument (2025 or 2026) to generate different plan types:
    - 2025: Healthy Mississippi (HMO)
    - 2026: Healthy Mississippi Premier Advantage (HMO-POS)

    Behavior by environment:
    - Local: PDF saved locally only (output/cms_directory/)
    - Development/Production: PDF uploaded to S3

    The job will:
    1. Parse command line arguments for year selection
    2. Fetch all provider data from Core API (with pagination)
    3. Sort providers geographically (MS state first, then alphabetically)
    4. Generate CMS-compliant PDF with year-specific configuration
    5. Upload to S3 (if not in local environment)

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    # Parse command line arguments
    # When called in-process (e.g. SQS job dispatcher), pass cli_args=[] to avoid
    # parsing host process arguments (uvicorn/gunicorn/etc.) that can trigger SystemExit.
    parser = argparse.ArgumentParser(description='Generate CMS Provider Directory PDF')
    parser.add_argument('year', nargs='?', default='2025', choices=['2025', '2026'],
                       help='Plan year (2025 for HMO, 2026 for HMO-POS). Default: 2025')
    args = parser.parse_args(cli_args)

    year = args.year
    try:
        logger.info("=" * 80)
        logger.info(f"Starting CMS Provider Directory PDF Generation Job (Year: {year})")
        logger.info("=" * 80)

        # Log environment information
        api_env = os.getenv(API_ENV, 'production')
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        core_api_url = os.getenv('COREAPI_BASE_URL', 'http://localhost:8006')

        logger.info(f"Plan Year: {year}")
        logger.info(f"Environment: {api_env}")
        logger.info(f"Core API URL: {core_api_url}")

        if api_env not in ['local']:
            if s3_bucket:
                logger.info(f"S3 bucket configured: {s3_bucket}")
            else:
                logger.warning("S3_BUCKET not configured - S3 upload will be skipped")

        # Initialize service with year parameter
        logger.info(f"Initializing CMS Directory Service for {year}...")
        service = CMSDirectoryService(year=year)

        # Determine if we should upload to S3
        upload_to_s3 = api_env not in ['local'] and s3_bucket is not None and s3_bucket.strip() != ''

        logger.info(f"Upload to S3: {upload_to_s3}")
        logger.info("-" * 80)

        # Execute the complete workflow
        logger.info("Starting PDF generation workflow...")
        result = service.generate_and_upload(upload_to_s3=upload_to_s3)
        
        # Log results
        logger.info("=" * 80)
        logger.info(f"✅ CMS Provider Directory PDF Generation Completed Successfully! (Year: {year})")
        logger.info("=" * 80)
        logger.info(f"Local PDF Path: {result['local_path']}")

        if result.get('s3_key'):
            logger.info(f"S3 Key: {result['s3_key']}")
            logger.info(f"S3 URL: s3://{s3_bucket}/{result['s3_key']}")

        logger.info("=" * 80)

        return 0

    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"❌ CMS Provider Directory PDF Generation Failed! (Year: {year})")
        logger.error("=" * 80)
        logger.error(f"Error: {e}", exc_info=True)
        logger.error("=" * 80)
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)

