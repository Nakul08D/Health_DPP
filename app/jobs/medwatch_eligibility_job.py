"""
MedWatch Eligibility Job

This job generates and delivers eligibility files for MedWatch.
It can be run manually or scheduled via the job scheduler.

Usage:
    # Run with system date (default)
    python -m app.jobs.medwatch_eligibility_job

    # Run with specific date range
    python -m app.jobs.medwatch_eligibility_job --date_from 2024-01-01 --date_to 2024-12-31

    # Run with specific group_id
    python -m app.jobs.medwatch_eligibility_job --group_id BVHC
"""

import argparse
import logging
import sys
import os
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.medwatch_eligibility_service import MedWatchEligibilityService
from app.constants import API_ENV, ENV_S3_BUCKET, MEDWATCH_GROUP_ID

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

def main(group_id: str = None, date_from: str = None, date_to: str = None):
    """
    Main function to execute MedWatch eligibility file generation.

    Behavior by environment:
    - Local: File saved locally only (app/output/medwatch_eligibility/)
    - Development/Production: File uploaded to both S3 and SFTP, then local file cleaned up

    The job will automatically fetch ALL member records across all pages from the API.

    Args:
        group_id: Group ID to filter members. Defaults to MEDWATCH_GROUP_ID constant.
        date_from: Start date filter (YYYY-MM-DD). Defaults to system date if not provided.
        date_to: End date filter (YYYY-MM-DD). Defaults to system date if not provided.

    Required environment variables:
    - API_ENV: Environment (local, development, production, staging)
    - S3_BUCKET: S3 bucket name for file storage (non-local environments)
    - AWS credentials for S3 access (non-local environments)
    - COREAPI_BASE_URL: Base URL for member data API

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    try:
        logger.info("Starting MedWatch eligibility file generation job")

        # Log environment information
        api_env = os.getenv(API_ENV, 'production')
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        logger.info(f"Running in environment: {api_env}")

        if api_env not in ['local', 'development', 'qa']:
            if s3_bucket:
                logger.info(f"S3 bucket configured: {s3_bucket}")
            else:
                logger.warning("S3_BUCKET not configured - S3 upload will be skipped")

        # Initialize service
        service = MedWatchEligibilityService()

        # Configure job parameters using constants or provided values
        if group_id is None:
            group_id = MEDWATCH_GROUP_ID  # Use constant for MedWatch group ID

        logger.info(f"Group ID: {group_id}")
        if date_from:
            logger.info(f"Date from: {date_from}")
        else:
            logger.info("Date from: system date (default)")

        if date_to:
            logger.info(f"Date to: {date_to}")
        else:
            logger.info("Date to: system date (default)")

        # Use different output directory for local vs remote environments
        if api_env.lower() in ['local']:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/medwatch_eligibility")
        else:
            output_dir = "temp/medwatch_eligibility"

        # Execute the job - this will now fetch ALL records across all pages
        logger.info(f"Processing eligibility file for group {group_id} (will fetch all pages)")
        success = service.process_eligibility_file(
            group_id=group_id,
            date_from=date_from,
            date_to=date_to,
            api_params=None,  # Let the service handle pagination automatically
            output_dir=output_dir
        )

        if success:
            logger.info("MedWatch eligibility file generation completed successfully")
            return 0
        else:
            logger.error("MedWatch eligibility file generation failed")
            return 1

    except Exception as e:
        logger.error(f"Unexpected error in MedWatch eligibility job: {e}", exc_info=True)
        return 1

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='MedWatch Eligibility File Generation Job')
    parser.add_argument('--group_id', type=str, help='Group ID to filter members')
    parser.add_argument('--date_from', type=str, help='Start date filter (YYYY-MM-DD format)')
    parser.add_argument('--date_to', type=str, help='End date filter (YYYY-MM-DD format)')

    args = parser.parse_args()

    exit_code = main(
        group_id=args.group_id,
        date_from=args.date_from,
        date_to=args.date_to
    )
    sys.exit(exit_code)

