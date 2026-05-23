"""
SDS Eligibility Job

This job handles the generation and delivery of eligibility files for SDS.
It fetches member data from the Core API, generates pipe-delimited files,
and uploads them based on the environment.

Schedule: Weekly on Mondays at 7:30 AM (Production) / 8:00 AM (Development)

Behavior by environment:
- Local: File saved locally only (app/output/sds_eligibility/)
- Development: File uploaded to S3 only (SFTP upload skipped), then local file cleaned up
- Production: File uploaded to both S3 and SFTP, then local file cleaned up

The job will automatically fetch ALL member records across all pages from the API.
"""

import os
import sys
from datetime import datetime
from typing import Optional

from app.services.sds_eligibility_service import SDSEligibilityService
from app.constants import API_ENV
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def run_sds_eligibility_job(api_params: Optional[dict] = None) -> dict:
    """
    Run the SDS eligibility file generation job.

    This function is called by the scheduler and SQS job dispatcher.
    Fetches all current member data from the API.

    Args:
        api_params: Optional API parameters for filtering data

    Returns:
        Job result dictionary with success status and details
    """
    try:
        logger.info("=" * 80)
        logger.info("SDS ELIGIBILITY JOB STARTED")
        logger.info(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info("=" * 80)

        # Get environment
        api_env = os.getenv(API_ENV, 'production').lower()
        logger.info(f"Running in environment: {api_env}")

        # Initialize service
        service = SDSEligibilityService()

        # Use different output directory for local vs remote environments
        if api_env in ['local']:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/sds_eligibility")
        else:
            output_dir = "temp/sds_eligibility"

        # Execute the job - this will fetch ALL records across all pages
        logger.info("Processing eligibility file (will fetch all pages)")
        success = service.process_eligibility_file(
            api_params=api_params,
            output_dir=output_dir
        )

        if success:
            logger.info("=" * 80)
            logger.info("SDS ELIGIBILITY JOB COMPLETED SUCCESSFULLY")
            logger.info("=" * 80)
            return {
                'success': True,
                'message': 'SDS eligibility file generated and uploaded successfully',
                'job_type': 'sds_eligibility'
            }
        else:
            logger.error("=" * 80)
            logger.error("SDS ELIGIBILITY JOB FAILED")
            logger.error("=" * 80)
            return {
                'success': False,
                'message': 'SDS eligibility file generation failed',
                'job_type': 'sds_eligibility'
            }

    except Exception as e:
        logger.error("=" * 80)
        logger.error("SDS ELIGIBILITY JOB FAILED WITH EXCEPTION")
        logger.error(f"Error: {e}", exc_info=True)
        logger.error("=" * 80)
        return {
            'success': False,
            'message': f'Job failed with error: {str(e)}',
            'job_type': 'sds_eligibility',
            'error': str(e)
        }


def main():
    """
    Main entry point for command-line execution.

    Behavior by environment:
    - Local: File saved locally only (app/output/sds_eligibility/)
    - Development: File uploaded to S3 only (SFTP upload skipped), then local file cleaned up
    - Production: File uploaded to both S3 and SFTP, then local file cleaned up

    The job will automatically fetch ALL member records across all pages from the API.

    Usage:
        python -m app.jobs.sds_eligibility_job

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    # Run the job
    result = run_sds_eligibility_job(api_params=None)

    # Exit with appropriate code
    sys.exit(0 if result.get('success') else 1)


if __name__ == "__main__":
    main()

