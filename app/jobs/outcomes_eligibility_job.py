"""
Outcomes Eligibility Job

Generates a pipe-delimited eligibility file for the Outcomes vendor by calling
the coreapi /eligibility/outcomes endpoint and uploading the result to:
  - S3:            outcomes/eligibility/<filename>
  - Outcomes SFTP: /to_outcomes/<filename>

Run with:
    python -m app.jobs.outcomes_eligibility_job

Schedule: Weekly (Mondays)
"""

import os
import sys

from app.constants import API_ENV, ENV_S3_BUCKET
from app.services.outcomes_eligibility_service import OutcomesEligibilityService
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def main() -> int:
    try:
        logger.info("=" * 80)
        logger.info("OUTCOMES ELIGIBILITY FILE GENERATION JOB STARTED")
        logger.info("=" * 80)

        api_env = os.getenv(API_ENV, "production").lower()
        s3_bucket = os.getenv(ENV_S3_BUCKET)

        logger.info(f"Environment: {api_env}")
        if s3_bucket:
            logger.info(f"S3 bucket: {s3_bucket}")
        else:
            logger.warning("S3_BUCKET not configured — S3 upload will be skipped")

        service = OutcomesEligibilityService()

        output_dir = (
            os.getenv("LOCAL_OUTPUT_DIR", "app/output/outcomes_eligibility")
            if api_env == "local"
            else "temp/outcomes_eligibility"
        )

        success = service.process_eligibility_file(api_params=None, output_dir=output_dir)

        if success:
            logger.info("=" * 80)
            logger.info("OUTCOMES ELIGIBILITY JOB COMPLETED SUCCESSFULLY")
            logger.info("=" * 80)
            return 0

        logger.error("=" * 80)
        logger.error("OUTCOMES ELIGIBILITY JOB FAILED")
        logger.error("=" * 80)
        return 1

    except Exception as e:
        logger.error(f"Unexpected error in Outcomes eligibility job: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
