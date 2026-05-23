"""
MedWatch SFTP-S3 Job

Job wrapper for the MedWatch SFTP-S3 service that downloads files from MedWatch's
OUT folder and uploads them to S3. This job is designed to be scheduled and run
periodically to sync MedWatch files.
"""

import logging
from app.services.medwatch_sftp_s3_service import run_medwatch_sftp_s3_job

logger = logging.getLogger(__name__)


def main():
    """
    Main function to run the MedWatch SFTP-S3 job.
    
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        logger.info("Starting MedWatch SFTP-S3 job")
        
        result = run_medwatch_sftp_s3_job()
        
        success = result.get('success', False)
        status_code = result.get('statusCode', 500)
        
        if success and status_code == 200:
            files_transferred = result.get('files_transferred', 0)
            elapsed = result.get('elapsed_time', 0)
            logger.info(f"MedWatch SFTP-S3 job completed successfully: {files_transferred} files transferred in {elapsed:.2f}s")
            return True
        elif status_code == 206:  # Partial success
            files_transferred = result.get('files_transferred', 0)
            files_failed = result.get('files_failed', 0)
            elapsed = result.get('elapsed_time', 0)
            logger.warning(f"MedWatch SFTP-S3 job completed with partial success: {files_transferred} transferred, {files_failed} failed in {elapsed:.2f}s")
            return True  # Consider partial success as successful
        else:
            error_msg = result.get('message', 'Unknown error')
            logger.error(f"MedWatch SFTP-S3 job failed: {error_msg}")
            return False
            
    except Exception as e:
        logger.error(f"MedWatch SFTP-S3 job failed with unexpected error: {e}", exc_info=True)
        return False


# Function alias for compatibility with scheduler
run_medwatch_sftp_s3_job_main = main


if __name__ == "__main__":
    import sys
    
    success = main()
    sys.exit(0 if success else 1)
