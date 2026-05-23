"""
Job Executor Service - Executes jobs with status tracking.
"""

import uuid
import threading
import logging
from datetime import datetime
from enum import Enum
from typing import Dict, Any, Optional
from app.services.sqs_job_dispatcher import SQSJobDispatcher
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class JobStatus(Enum):
    """Job execution status enumeration."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class JobExecutor:
    """Executor for handling job execution with status tracking."""

    def __init__(self):
        """Initialize job executor."""
        self.dispatcher = SQSJobDispatcher()
        self.job_store: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        logger.info("Job Executor initialized")

    def execute_job(
        self, job_type: str, parameters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Execute a job with status tracking.

        Args:
            job_type: Type of job to execute
            parameters: Optional parameters for job execution

        Returns:
            Job execution result with status tracking
        """
        # Generate unique job ID
        job_id = str(uuid.uuid4())

        # Validate job type
        available_jobs = self.dispatcher.get_available_job_types()
        if job_type not in available_jobs:
            error_msg = f"Unknown job type: {job_type}. Available types: {', '.join(available_jobs)}"
            logger.error(error_msg)
            self._update_job_status(job_id, JobStatus.FAILED, job_type=job_type, error=error_msg)
            return {
                "job_id": job_id,
                "job_type": job_type,
                "status": JobStatus.FAILED.value,
                "success": False,
                "errors": [error_msg],
                "start_time": self.job_store.get(job_id, {}).get(
                    "start_time", datetime.now().isoformat()
                ),
                "end_time": self.job_store.get(job_id, {}).get(
                    "end_time", datetime.now().isoformat()
                ),
            }

        # Initialize job tracking
        self._update_job_status(job_id, JobStatus.PENDING, job_type=job_type)
        logger.info(f"Executing job: {job_type} (ID: {job_id})")

        # Update to running status
        self._update_job_status(job_id, JobStatus.RUNNING, job_type=job_type)

        # Build message body for dispatcher
        message_body = {
            "job_type": job_type,
            "job_id": job_id,
            "parameters": parameters or {},
        }

        try:
            # Execute job via dispatcher
            result = self.dispatcher.dispatch_job(message_body)

            # Determine final status based on success
            final_status = (
                JobStatus.COMPLETED
                if result.get("success", False)
                else JobStatus.FAILED
            )

            # Update job status
            self._update_job_status(
                job_id,
                final_status,
                job_type=job_type,
                result=result,
                error=result.get("errors", [None])[0] if result.get("errors") else None,
            )

            # Add status and ensure the result uses the tracked job_id
            result["status"] = final_status.value
            result["job_id"] = job_id

            if final_status == JobStatus.COMPLETED:
                logger.info(f"Job completed successfully: {job_type} (ID: {job_id})")
            else:
                logger.error(f"Job failed: {job_type} (ID: {job_id})")

            return result

        except Exception as e:
            error_msg = f"Job execution failed: {e}"
            logger.error(error_msg, exc_info=True)

            # Update job status to failed
            self._update_job_status(job_id, JobStatus.FAILED, job_type=job_type, error=error_msg)

            return {
                "job_id": job_id,
                "job_type": job_type,
                "status": JobStatus.FAILED.value,
                "success": False,
                "errors": [error_msg],
                "start_time": self.job_store.get(job_id, {}).get(
                    "start_time", datetime.now().isoformat()
                ),
                "end_time": self.job_store.get(job_id, {}).get(
                    "end_time", datetime.now().isoformat()
                ),
            }

    def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """
        Get job status by ID.

        Args:
            job_id: Job identifier

        Returns:
            Job status information or None if not found
        """
        with self._lock:
            return self.job_store.get(job_id)

    def get_all_jobs(self) -> Dict[str, Dict[str, Any]]:
        """
        Get all tracked jobs.

        Returns:
            Dictionary of all jobs with their status
        """
        with self._lock:
            return self.job_store.copy()

    def _update_job_status(
        self,
        job_id: str,
        status: JobStatus,
        job_type: Optional[str] = None,
        result: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
    ) -> None:
        """
        Update job status in tracking store.

        Args:
            job_id: Job identifier
            status: New job status
            job_type: Optional job type to store alongside the tracking record
            result: Optional job result data
            error: Optional error message
        """
        current_time = datetime.now().isoformat()

        with self._lock:
            if job_id not in self.job_store:
                self.job_store[job_id] = {
                    "job_id": job_id,
                    "job_type": job_type,
                    "status": status.value,
                    "start_time": current_time,
                    "end_time": current_time
                    if status in [JobStatus.COMPLETED, JobStatus.FAILED]
                    else None,
                    "result": result,
                    "error": error,
                }
            else:
                self.job_store[job_id]["status"] = status.value

                if status in [JobStatus.COMPLETED, JobStatus.FAILED]:
                    self.job_store[job_id]["end_time"] = current_time

                if result:
                    self.job_store[job_id]["result"] = result

                if error:
                    self.job_store[job_id]["error"] = error


def execute_job(
    job_type: str, parameters: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Convenience function to execute a job.

    Args:
        job_type: Type of job to execute
        parameters: Optional parameters for job execution

    Returns:
        Job execution result
    """
    executor = JobExecutor()
    return executor.execute_job(job_type, parameters)
