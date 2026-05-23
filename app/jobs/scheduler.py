# app/jobs/scheduler.py
"""
Job helper functions for direct execution.

NOTE: APScheduler has been removed. Job scheduling is now handled by
AWS EventBridge Scheduler, which dispatches work to the job queue
(for example, via SQS as described in the project README).

This module retains helper functions that are imported by other modules
(e.g., sqs_job_dispatcher.py, tests) and used for direct job execution.
"""

import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

from app.services.edi_processor import EDIProcessor
from app.services.cms_directory_service import CMSDirectoryService
from app.constants import (
    ENV_S3_BUCKET,
    MAX_THREAD_WORKERS,
)


def run_scripius_edi_export():
    """
    Run Scripius 834 EDI export job.
    """
    try:
        logger.info("Starting Scripius 834 EDI export job")

        # Initialize EDI processor
        s3_bucket = os.getenv(ENV_S3_BUCKET, "")
        processor = EDIProcessor(
            s3_bucket=s3_bucket,
            max_workers=MAX_THREAD_WORKERS,
            batch_size=3000,
            single_transaction_set=True,  # Scripius requires single transaction set
        )

        # Generate and upload EDI files
        generated_files = processor.generate_and_upload("Scripius", "834")

        logger.info(
            f"Scripius 834 EDI export completed successfully. Generated {len(generated_files)} files."
        )
        return True

    except Exception as e:
        logger.error(f"Scripius 834 EDI export failed: {e}")
        return False


def run_cigna_edi_834_export():
    """
    Run Cigna 834 EDI export job.
    """
    try:
        logger.info("Starting Cigna 834 EDI export job")

        # Initialize EDI processor
        s3_bucket = os.getenv(ENV_S3_BUCKET, "")
        processor = EDIProcessor(
            s3_bucket=s3_bucket,
            max_workers=MAX_THREAD_WORKERS,
            batch_size=3000,
            single_transaction_set=True,  # Cigna requires single transaction set
        )

        # Generate and upload EDI files
        generated_files = processor.generate_and_upload("Cigna", "834")

        logger.info(
            f"Cigna 834 EDI export completed successfully. Generated {len(generated_files)} files."
        )
        return True

    except Exception as e:
        logger.error(f"Cigna 834 EDI export failed: {e}")
        return False


def run_cms_directory_pdf_generation_with_auto_year():
    """
    Wrapper function for CMS Provider Directory PDF generation that automatically
    determines the year from the current date.

    Logic:
    - Uses current year for plan year selection
    - Supports both 2025 (HMO) and 2026+ (HMO-POS) configurations

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        # Get current year
        current_year = datetime.now().year
        year_str = str(current_year)

        logger.info(
            f"Starting CMS Provider Directory PDF Generation with auto-detected year: {year_str}"
        )

        # Validate year support
        if current_year < 2025:
            logger.warning(
                f"Year {current_year} is not supported. Using 2025 as fallback."
            )
            year_str = "2025"
        elif current_year > 2026:
            logger.info(
                f"Year {current_year} detected. Using 2026 configuration (HMO-POS)."
            )
            year_str = "2026"

        # Initialize service with auto-detected year
        api_env = os.getenv("API_ENV", "production")
        s3_bucket = os.getenv("S3_BUCKET")

        logger.info(f"Initializing CMS Directory Service for {year_str}...")
        service = CMSDirectoryService(year=year_str)

        # Determine if we should upload to S3
        upload_to_s3 = (
            api_env not in ["local"]
            and s3_bucket is not None
            and s3_bucket.strip() != ""
        )

        logger.info(f"Environment: {api_env}")
        logger.info(f"Upload to S3: {upload_to_s3}")

        # Execute the complete workflow
        result = service.generate_and_upload(upload_to_s3=upload_to_s3)

        logger.info(
            f"✅ CMS Provider Directory PDF Generation Completed Successfully! (Year: {year_str})"
        )
        logger.info(f"Local PDF Path: {result['local_path']}")

        if upload_to_s3 and result.get("s3_key"):
            logger.info(f"S3 Upload: {result['s3_key']}")

        return True

    except Exception as e:
        logger.error(f"CMS Provider Directory PDF generation failed: {e}")
        return False


def run_baldwin_county_eligibility_ingestion():
    """
    Run Baldwin County eligibility file ingestion job.

    Scheduled to run weekly on Mondays at 1:00 PM CST via AWS EventBridge.

    Returns:
        dict: Response with statusCode and body containing results or error message.
    """
    from app.jobs.baldwin_county_eligibility_job import run_baldwin_county_eligibility_ingestion as run_job

    try:
        logger.info("[SCHEDULER] Starting Baldwin County eligibility ingestion job")
        result = run_job()

        if result.get("statusCode") == 200:
            logger.info("[SCHEDULER] Baldwin County eligibility ingestion completed successfully")
        else:
            logger.error(f"[SCHEDULER] Baldwin County eligibility ingestion failed: {result.get('body')}")

        return result

    except Exception as e:
        logger.error(f"[SCHEDULER] Baldwin County eligibility ingestion failed: {e}")
        return {
            "statusCode": 500,
            "body": {
                "success": False,
                "error": str(e),
                "message": "Scheduler invocation failed"
            }
        }
