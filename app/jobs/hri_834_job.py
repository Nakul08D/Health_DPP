"""
HRI Dental EDI 834 export job.
"""
import os
import logging

from app.services.edi_processor import EDIProcessor
from app.constants import ENV_S3_BUCKET, MAX_THREAD_WORKERS

logger = logging.getLogger(__name__)


def run_hri_834_export():
    """
    Run HRI Dental 834 EDI export job.
    """
    try:
        logger.info("Starting HRI Dental 834 EDI export job")

        s3_bucket = os.getenv(ENV_S3_BUCKET, "")
        processor = EDIProcessor(
            s3_bucket=s3_bucket,
            max_workers=MAX_THREAD_WORKERS,
            batch_size=3000,
            single_transaction_set=True,
        )

        generated_files = processor.generate_and_upload("hri", "834")

        logger.info(
            f"HRI Dental 834 EDI export completed successfully. Generated {len(generated_files)} files."
        )
        return True

    except Exception as e:
        logger.error(f"HRI Dental 834 EDI export failed: {e}")
        return False


if __name__ == "__main__":
    result = run_hri_834_export()
