"""
AKOS Eligibility Job

This job generates AKOS eligibility files for VPC and DPC file types sequentially.
It fetches data from the Core API endpoint /eligibility/akos with file_type parameter.

API Endpoints:
- GET /eligibility/akos?file_type=VPC&page=1&limit=1000
- GET /eligibility/akos?file_type=DPC&page=1&limit=1000

Schedule: Weekly on Mondays at 11:00 PM
"""

import sys
import os


from app.services.akos_eligibility_service import AKOSEligibilityService
from app.constants import API_ENV
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def main() -> int:
    """
    Main function to execute AKOS eligibility file generation.

    This job generates eligibility files for both VPC and DPC file types sequentially.

    Behavior by environment:
    - Local: Files saved locally only (app/output/akos_eligibility/)
    - Development/Production: Files uploaded to both S3 and SFTP

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    try:
        logger.info("=" * 80)
        logger.info("AKOS ELIGIBILITY FILE GENERATION JOB STARTED")
        logger.info("=" * 80)

        # Log environment information
        api_env = os.getenv(API_ENV, 'production').lower()
        s3_bucket = os.getenv('S3_BUCKET')
        logger.info(f"Running in environment: {api_env}")

        if api_env not in ['local']:
            if s3_bucket:
                logger.info(f"S3 bucket configured: {s3_bucket}")
            else:
                logger.warning("S3_BUCKET not configured - S3 upload will be skipped")

        # Initialize service
        service = AKOSEligibilityService()

        # Use different output directory for local vs remote environments
        if api_env in ['local']:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/akos_eligibility")
        else:
            output_dir = "temp/akos_eligibility"

        # Execute the job - this will process VPC and DPC files sequentially
        logger.info("Processing AKOS eligibility files for VPC and DPC file types")
        results = service.process_all_file_types(
            api_params=None,
            output_dir=output_dir
        )

        # Check if all file types were processed successfully
        all_success = all(results.values())

        if all_success:
            logger.info("=" * 80)
            logger.info("AKOS eligibility file generation completed successfully for all file types")
            logger.info("=" * 80)
            return 0
        else:
            # Log which file types failed
            failed_types = [file_type for file_type, success in results.items() if not success]
            logger.error("=" * 80)
            logger.error(f"AKOS eligibility file generation failed for: {', '.join(failed_types)}")
            logger.error("=" * 80)
            return 1

    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"Unexpected error in AKOS eligibility job: {e}", exc_info=True)
        logger.error("=" * 80)
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)

