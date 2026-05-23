"""
Provider Demographic Job.

Executes zelis/Connecture provider demographic file generation.
"""

import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from app.constants import API_ENV, ENV_S3_BUCKET, ZELIS_CONNECTURE_PROVIDER_GROUP_ID
from app.services.provider_demographic_service import ProviderDemographicService
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def main() -> int:
    """
    Run the provider demographic export job.

    Behavior by environment:
    - Local: File saved locally only (app/output/zelis_connecture_provider/)
    - Development/Production: File uploaded to both S3 and SFTP, then local file cleaned up
    """
    try:
        logger.info("Starting zelis/Connecture provider demographic job")

        api_env = os.getenv(API_ENV, "production")
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        logger.info(f"Running in environment: {api_env}")

        if api_env not in ["local", "development"]:
            if s3_bucket:
                logger.info(f"S3 bucket configured: {s3_bucket}")
            else:
                logger.warning("S3_BUCKET not configured - S3 upload will be skipped")

        service = ProviderDemographicService()

        if api_env.lower() in ["local"]:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/zelis_connecture_provider")
        else:
            output_dir = "temp/zelis_connecture_provider"

        success = service.process_provider_demographic_file(
            group_id=ZELIS_CONNECTURE_PROVIDER_GROUP_ID,
            api_params={},
            output_dir=output_dir,
        )

        if success:
            logger.info("Provider demographic job completed successfully")
            return 0

        logger.error("Provider demographic job failed")
        return 1

    except Exception as e:
        logger.error(f"Unexpected error in provider demographic job: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

