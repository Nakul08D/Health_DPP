"""
Cervey RX Claim Job.

Generates outbound TPA RX claim files in tab-delimited TXT format (daily at 7:00 AM).
Fetches previous day's RX paid claims data from the local DB via COREAPI and delivers
the file to S3 and Cervey SFTP.

Schedule: Daily at 7:00 AM — pulls the prior day's claims (including weekends)
"""

import sys
import os
import argparse
from datetime import datetime, timedelta
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from app.services.cervey_rx_claim_service import CerveyRxClaimService
from app.constants import API_ENV, ENV_S3_BUCKET
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def main(service_date: str = None):
    """
    Main function to execute Cervey RX claim file generation.

    Behavior by environment:
    - Local: File saved locally only (app/output/cervey_rx_claim/)
    - Development/Production: File uploaded to S3 and SFTP, then local file cleaned up

    Schedule:
    - Daily at 7:00 AM — always pulls the previous day's claims (including weekends)

    Args:
        service_date: Optional date string (YYYY-MM-DD) to override. Defaults to yesterday.

    Returns:
        int: Exit code (0 for success, 1 for failure)
    """
    try:
        logger.info("Starting Cervey RX claim file generation job")

        api_env = os.getenv(API_ENV, "production").lower()
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        logger.info(f"Running in environment: {api_env}")

        if api_env not in ["local", "development"]:
            if s3_bucket:
                logger.info(f"S3 bucket configured: {s3_bucket}")
            else:
                logger.warning("S3_BUCKET not configured - S3 upload will be skipped")

        service = CerveyRxClaimService()

        if api_env.lower() == "local":
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/cervey_rx_claim")
        else:
            output_dir = "temp/cervey_rx_claim"

        # Default to yesterday — job runs at 7:00 AM to capture the full prior day
        if not service_date:
            service_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

        api_params = {"service_date": service_date}
        logger.info(f"Filtering claims for service_date: {service_date}")

        logger.info("Processing Cervey RX claim file")
        success = service.process_accumulator_file(
            api_params=api_params,
            output_dir=output_dir,
        )

        if success:
            logger.info("Cervey RX claim file generation completed successfully")
            return 0

        logger.error("Cervey RX claim file generation failed")
        return 1

    except Exception as e:
        logger.error(f"Unexpected error in Cervey RX claim job: {e}")
        return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cervey RX Claim File Generation Job")
    parser.add_argument("--date", help="Service date to filter claims (YYYY-MM-DD). Defaults to yesterday.")
    args = parser.parse_args()

    exit_code = main(service_date=args.date)
    sys.exit(exit_code)
