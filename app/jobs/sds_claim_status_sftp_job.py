"""
SDS Claim Status SFTP Delivery Job.

Picks up CoreAPI-generated SDS claim status .csv files from S3 and delivers
them to the SDS SFTP server. See
`app.services.sds_claim_status_sftp_service` for the orchestration details.

Usage:
    python -m app.jobs.sds_claim_status_sftp_job
"""

import sys
from datetime import datetime
from typing import Any, Dict

from app.services.sds_claim_status_sftp_service import (
    run_sds_claim_status_sftp_delivery,
)
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def run_sds_claim_status_sftp_job() -> Dict[str, Any]:
    """Run the SDS claim status SFTP delivery job.

    Returns:
        Job result dictionary compatible with the SQS job dispatcher.
    """
    logger.info("=" * 80)
    logger.info("SDS CLAIM STATUS SFTP DELIVERY JOB STARTED")
    logger.info(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 80)

    try:
        summary = run_sds_claim_status_sftp_delivery()
    except Exception as e:
        logger.error(
            "SDS CLAIM STATUS SFTP DELIVERY JOB FAILED WITH EXCEPTION",
            exc_info=True,
        )
        return {
            "success": False,
            "job_type": "sds_claim_status_sftp_delivery",
            "message": f"Job failed with error: {e}",
            "error": str(e),
        }

    result = {
        "success": bool(summary.get("success", False)),
        "job_type": "sds_claim_status_sftp_delivery",
        "files_total": summary.get("files_total", 0),
        "files_uploaded": summary.get("files_uploaded", 0),
        "files_skipped": summary.get("files_skipped", 0),
        "files_failed": summary.get("files_failed", 0),
        "results": summary.get("results", []),
    }

    if "error" in summary:
        result["error"] = summary["error"]

    status = "SUCCESS" if result["success"] else "FAILED"
    logger.info("=" * 80)
    logger.info(f"SDS CLAIM STATUS SFTP DELIVERY JOB {status}")
    logger.info("=" * 80)
    return result


def main() -> int:
    result = run_sds_claim_status_sftp_job()
    return 0 if result.get("success") else 1


if __name__ == "__main__":
    sys.exit(main())
