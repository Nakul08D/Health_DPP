"""
SQS Listener Service - Listens for SQS messages and triggers corresponding jobs.
"""

import json
import os
import re
import threading
import time
import logging
from typing import Dict, Any, Optional
from urllib.parse import unquote_plus
from concurrent.futures import ThreadPoolExecutor
import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.services.sqs_job_dispatcher import SQSJobDispatcher
from app.services.b2bi_validation_handler import B2BI_OUTPUT_PATTERN
from app.constants import API_ENV
from app.utils.logging_utils import get_logger
from app.jobs.provider_export import run_provider_export

logger = get_logger(__name__)


class SQSListener:
    """SQS message listener and job dispatcher."""

    def __init__(
        self,
        queue_url: Optional[str] = None,
        region_name: Optional[str] = None,
        max_messages: int = 10,
        wait_time_seconds: int = 20,
        visibility_timeout: int = 300,
        max_workers: int = 5,
    ):
        """
        Initialize SQS listener.

        Args:
            queue_url: SQS queue URL (defaults to env var SQS_QUEUE_URL)
            region_name: AWS region (defaults to env var AWS_DEFAULT_REGION)
            max_messages: Maximum messages to receive per poll (1-10)
            wait_time_seconds: Long polling wait time (0-20 seconds)
            visibility_timeout: Message visibility timeout (seconds)
            max_workers: Maximum concurrent job workers
        """
        self.queue_url = queue_url or os.getenv("SQS_QUEUE_URL")
        self.region_name = region_name or os.getenv("AWS_REGION", "us-east-2")
        self.max_messages = min(max(1, max_messages), 10)  # AWS limit: 1-10
        self.wait_time_seconds = min(max(0, wait_time_seconds), 20)  # AWS limit: 0-20
        self.visibility_timeout = visibility_timeout
        self.max_workers = max_workers

        # Validate required configuration
        if not self.queue_url:
            raise ValueError("SQS_QUEUE_URL environment variable is required")

        # Initialize SQS client
        try:
            aws_access_key_id = os.getenv("AWS_ACCESS_KEY_ID")
            aws_secret_access_key = os.getenv("AWS_SECRET_ACCESS_KEY")
            if aws_access_key_id and aws_secret_access_key:
                self.sqs_client = boto3.client(
                    "sqs",
                    region_name=self.region_name,
                    aws_access_key_id=aws_access_key_id,
                    aws_secret_access_key=aws_secret_access_key,
                )
            else:
                self.sqs_client = boto3.client("sqs", region_name=self.region_name)
            logger.info(f"SQS client initialized for region: {self.region_name}")
        except Exception as e:
            logger.error(f"Failed to initialize SQS client: {e}")
            raise

        # Initialize job dispatcher
        self.job_dispatcher = SQSJobDispatcher()

        # Control flags
        self.is_running = False
        self.should_stop = False
        self._stop_event = threading.Event()

        logger.info(f"SQS Listener initialized:")
        logger.info(f"  Queue URL: {self.queue_url}")
        logger.info(f"  Region: {self.region_name}")
        logger.info(f"  Max Messages: {self.max_messages}")
        logger.info(f"  Wait Time: {self.wait_time_seconds}s")
        logger.info(f"  Visibility Timeout: {self.visibility_timeout}s")
        logger.info(f"  Max Workers: {self.max_workers}")

    def start(self, max_supervisor_cycles: Optional[int] = None) -> None:
        """Start the SQS listener."""
        if self.is_running:
            logger.warning("SQS Listener is already running")
            return

        logger.info("Starting SQS Listener...")
        self.is_running = True
        self.should_stop = False
        self._stop_event.clear()

        try:
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                self._run_supervisor_loop(executor, max_supervisor_cycles)
        finally:
            self.is_running = False
            logger.info("SQS Listener stopped")

    def _run_supervisor_loop(
        self,
        executor: ThreadPoolExecutor,
        max_supervisor_cycles: Optional[int] = None,
    ) -> None:
        restart_delay_seconds = 5
        supervisor_cycles = 0

        while True:
            if (
                max_supervisor_cycles is not None
                and supervisor_cycles >= max_supervisor_cycles
            ):
                logger.debug(
                    "Reached max supervisor cycles (%s); exiting start loop",
                    max_supervisor_cycles,
                )
                break

            supervisor_cycles += 1
            try:
                self._listen_loop(executor)
                logger.warning(
                    "SQS listener loop exited unexpectedly; restarting "
                    f"in {restart_delay_seconds}s"
                )
                time.sleep(restart_delay_seconds)
            except KeyboardInterrupt:
                logger.warning(
                    "KeyboardInterrupt received but listener is configured "
                    "to stay always-on; continuing"
                )
                time.sleep(restart_delay_seconds)
            except Exception as e:
                logger.error(
                    "SQS Listener loop crashed; restarting in "
                    f"{restart_delay_seconds}s: {e}",
                    exc_info=True,
                )
                time.sleep(restart_delay_seconds)

    def stop(self) -> None:
        """Stop the SQS listener."""
        logger.warning(
            "Stop requested, but listener is configured as always-on and will continue running"
        )
        self.should_stop = True
        self._stop_event.set()

    def _listen_loop(
        self,
        executor: ThreadPoolExecutor,
        max_iterations: Optional[int] = None,
    ) -> None:
        """Main listening loop."""
        consecutive_errors = 0
        max_consecutive_errors = 5
        iterations = 0

        while True:
            if max_iterations is not None and iterations >= max_iterations:
                logger.debug(
                    "Reached max listen loop iterations (%s); exiting loop",
                    max_iterations,
                )
                return

            iterations += 1
            consecutive_errors = self._poll_once(
                executor, consecutive_errors, max_consecutive_errors
            )

    def _poll_once(
        self,
        executor: ThreadPoolExecutor,
        consecutive_errors: int,
        max_consecutive_errors: int,
    ) -> int:
        try:
            messages = self._receive_messages()
            if messages:
                logger.info(f"Received {len(messages)} SQS messages")
                futures = []
                for message in messages:
                    futures.append(
                        (executor.submit(self._process_message, message), message)
                    )
                self._process_futures(futures)
            return 0
        except (BotoCoreError, ClientError) as e:
            consecutive_errors += 1
            logger.error(
                f"AWS SQS error ({consecutive_errors}/{max_consecutive_errors}): {e}"
            )
            consecutive_errors, _ = self._handle_error_backoff(
                consecutive_errors, max_consecutive_errors, is_aws_error=True
            )
            return consecutive_errors
        except Exception as e:
            consecutive_errors += 1
            logger.error(
                f"Unexpected error in SQS listener ({consecutive_errors}/{max_consecutive_errors}): {e}"
            )
            consecutive_errors, _ = self._handle_error_backoff(
                consecutive_errors, max_consecutive_errors, is_aws_error=False
            )
            return consecutive_errors

    def _handle_error_backoff(
        self, consecutive_errors: int, max_consecutive_errors: int, is_aws_error: bool
    ) -> tuple:
        if consecutive_errors >= max_consecutive_errors:
            logger.warning(
                "Too many consecutive %s — backing off 60s before retrying "
                "(errors reset, loop continues)",
                "SQS errors" if is_aws_error else "errors",
            )
            if is_aws_error:
                self._stop_event.wait(timeout=60)
            else:
                time.sleep(60)
            return 0, True
        if is_aws_error:
            time.sleep(min(2**consecutive_errors, 60))
        else:
            time.sleep(5)
        return consecutive_errors, False

    def _process_futures(self, futures: list) -> None:
        for future, message in futures:
            try:
                result = future.result(
                    timeout=self.visibility_timeout - 30
                )  # Leave buffer
                if result and result.get("success"):
                    self._delete_message(message)
                else:
                    logger.error(
                        f"Job failed, message will remain in queue: {message['MessageId']}"
                    )
            except SystemExit as e:  # NOSONAR - intentionally converting SystemExit to RuntimeError
                raise RuntimeError(f"Worker thread called sys.exit(): {e}") from e
            except Exception as e:
                logger.error(f"Error processing message {message['MessageId']}: {e}")

    def _receive_messages(self) -> list:
        """
        Receive messages from SQS queue.

        Returns:
            List of SQS messages
        """
        try:
            response = self.sqs_client.receive_message(
                QueueUrl=self.queue_url,
                AttributeNames=["All"],
                MessageAttributeNames=["All"],
                MaxNumberOfMessages=self.max_messages,
                WaitTimeSeconds=self.wait_time_seconds,
                VisibilityTimeout=self.visibility_timeout,
            )

            messages = response.get("Messages", [])
            logger.debug(f"Polled SQS queue, received {len(messages)} messages")
            return messages

        except (BotoCoreError, ClientError) as e:
            logger.error(f"Error receiving SQS messages: {e}")
            raise

    def _process_message(self, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Process a single SQS message.

        Args:
            message: SQS message dictionary

        Returns:
            Job execution result or None if processing failed
        """
        message_id = message.get("MessageId", "Unknown")

        try:
            # Parse message body
            message_body = json.loads(message["Body"])
            logger.info(f"Processing SQS message {message_id}: {message_body}")

            # S3 event conversion (Reveleer B2BI output detection)
            message_body = self._maybe_convert_s3_event(message_body, message_id)
            if message_body is None:
                return {"success": True}  # Non-B2BI S3 event — delete silently

            logger.info(
                f"Processing SQS message {message_id}: {message_body.get('job_type', 'Unknown')}"
            )

            # Validate message format (skip for S3 event-converted messages — already validated)
            if not message_body.get("_s3_event_converted"):
                self._validate_message_body(message_body)

            # Add message metadata
            message_body["sqs_message_id"] = message_id
            message_body["sqs_receipt_handle"] = message.get("ReceiptHandle")

            return self._dispatch_by_job_type(message_body, message_id)

        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in SQS message {message_id}: {e}")
            return None
        except Exception as e:
            logger.error(
                f"Error processing SQS message {message_id}: {e}", exc_info=True
            )
            return None

    def _maybe_convert_s3_event(
        self, message_body: Dict[str, Any], message_id: str
    ) -> Optional[Dict[str, Any]]:
        """Convert S3 event to job format if applicable. Returns None to skip."""
        if not self._is_s3_event(message_body):
            return message_body
        converted = self._convert_s3_event_to_job(message_body, message_id)
        if converted is None:
            logger.debug(f"Ignoring non-B2BI S3 event in message {message_id}")
            return None
        return converted

    _DIRECT_HANDLERS = {
        "mea_export": "_handle_mea_export",
        "provider_export": "_handle_provider_export",
        "sunfire_export": "_handle_sunfire_export",
    }

    def _dispatch_by_job_type(
        self, message_body: Dict[str, Any], message_id: str
    ) -> Dict[str, Any]:
        """Route a validated message to the appropriate handler."""
        job_type = message_body.get("job_type")
        handler_name = (
            self._DIRECT_HANDLERS.get(job_type) if isinstance(job_type, str) else None
        )

        if handler_name:
            handler_fn = getattr(self, handler_name)
            result = handler_fn(message_body.get("job_params", {}))
            return {"success": result} if isinstance(result, bool) else result

        # Fall back to the generic job dispatcher
        result = self.job_dispatcher.dispatch_job(message_body)
        if result.get("success"):
            logger.info(f"Successfully processed SQS message {message_id}")
        else:
            logger.error(
                f"Failed to process SQS message {message_id}: {result.get('errors', [])}"
            )
        return result

    # ---- S3 Event Detection Helpers ----
    # Reuse the shared B2BI output pattern from b2bi_validation_handler to avoid vendor list drift.
    _B2BI_OUTPUT_RE = B2BI_OUTPUT_PATTERN

    def _is_s3_event(self, message_body: Dict[str, Any]) -> bool:
        """Return True if the message body is an S3 event notification."""
        records = message_body.get("Records")
        if not isinstance(records, list) or len(records) == 0:
            return False
        return records[0].get("eventSource") == "aws:s3"

    def _convert_s3_event_to_job(
        self, message_body: Dict[str, Any], message_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Convert an S3 event notification into our standard job message format.

        B2BI-enabled vendor output JSON files are converted (Reveleer 837P/837I,
        Cigna 834, Scripius 834, Avesis 834).  All other S3 events return None (caller should skip / delete
        the message).

        Returns:
            A dict with job_type='b2bi_validation_result' ready for the dispatcher,
            or None if the S3 key does not match B2BI output paths.
        """
        for record in message_body.get("Records", []):
            if record.get("eventSource") != "aws:s3":
                continue

            s3_info = record.get("s3", {})
            bucket_name = s3_info.get("bucket", {}).get("name", "")
            # S3 event keys are URL-encoded (e.g. %3A, %2F, + for space) — fully decode
            object_key = unquote_plus(s3_info.get("object", {}).get("key", ""))

            if not self._B2BI_OUTPUT_RE.match(object_key):
                continue

            # Skip ACK, VALIDATION_REPORT, and parsed/ subfolder files early
            # — only the root-level JSONATA validation JSONs need processing
            if (
                "/ACK/" in object_key
                or "/VALIDATION_REPORT/" in object_key
                or "/parsed/" in object_key
            ):
                logger.debug(f"Skipping B2BI ancillary file: {object_key}")
                continue

            logger.info(
                f"Detected B2BI output S3 event: "
                f"s3://{bucket_name}/{object_key} (message {message_id})"
            )

            return {
                "job_type": "b2bi_validation_result",
                "s3_bucket": bucket_name,
                "s3_key": object_key,
                "s3_event_name": record.get("eventName", ""),
                "sqs_message_id": message_id,
                "_s3_event_converted": True,
            }

        # No matching record found
        return None

    def _validate_message_body(self, message_body: Dict[str, Any]) -> None:
        """
        Validate SQS message body format.

        Args:
            message_body: Parsed message body

        Raises:
            ValueError: If message format is invalid
        """
        if not isinstance(message_body, dict):
            raise ValueError("Message body must be a JSON object")

        if "job_type" not in message_body:
            raise ValueError("Message must contain 'job_type' field")

        job_type = message_body["job_type"]
        available_jobs = self.job_dispatcher.get_available_job_types()

        if job_type not in available_jobs:
            raise ValueError(
                f"Unknown job_type '{job_type}'. Available: {available_jobs}"
            )

    def _delete_message(self, message: Dict[str, Any]) -> None:
        """
        Delete message from SQS queue after successful processing.

        Args:
            message: SQS message dictionary
        """
        try:
            receipt_handle = message.get("ReceiptHandle")
            if not receipt_handle:
                logger.error(f"No ReceiptHandle for message {message.get('MessageId')}")
                return

            self.sqs_client.delete_message(
                QueueUrl=self.queue_url, ReceiptHandle=receipt_handle
            )

            logger.debug(f"Deleted SQS message {message.get('MessageId')}")

        except (BotoCoreError, ClientError) as e:
            logger.error(f"Error deleting SQS message: {e}")

    def health_check(self) -> Dict[str, Any]:
        """
        Perform health check for SQS listener.

        Returns:
            Health check result
        """
        result = {
            "healthy": False,
            "queue_url": self.queue_url,
            "region": self.region_name,
            "is_running": self.is_running,
            "errors": [],
        }

        try:
            # Test SQS connection
            response = self.sqs_client.get_queue_attributes(
                QueueUrl=self.queue_url, AttributeNames=["ApproximateNumberOfMessages"]
            )

            message_count = int(response["Attributes"]["ApproximateNumberOfMessages"])
            result["message_count"] = message_count
            result["healthy"] = True

            logger.info(
                f"SQS health check passed - Queue has ~{message_count} messages"
            )

        except Exception as e:
            error_msg = f"SQS health check failed: {e}"
            result["errors"].append(error_msg)
            logger.error(error_msg)

        return result

    def _handle_mea_export(self, job_params: dict) -> bool:
        """Handle MEA export job."""
        try:
            # Import here to avoid circular imports
            from app.jobs.mea_reveleer_export import run_mea_reveleer_export

            logger.info("Executing MEA export job")
            result = run_mea_reveleer_export()

            if result.get("success"):
                logger.info("MEA export completed successfully")
                return True
            else:
                logger.error(f"MEA export failed: {result.get('errors', [])}")
                return False

        except Exception as e:
            logger.error(f"MEA export job failed: {e}", exc_info=True)
            return False

    def _handle_provider_export(self, job_params: dict) -> bool:
        """Handle provider export job."""
        try:
            contract_id = job_params.get("contract_id", "H8879")
            vendor_name = job_params.get("vendor_name", "reveleer")
            is_test = job_params.get("is_test", True)

            logger.info(
                f"Executing provider export: contract={contract_id}, vendor={vendor_name}"
            )

            result = run_provider_export(
                contract_id=contract_id, vendor_name=vendor_name, is_test=is_test
            )

            if result.get("success"):
                logger.info("Provider export completed successfully")
                return True
            else:
                logger.error(f"Provider export failed: {result.get('errors', [])}")
                return False

        except Exception as e:
            logger.error(f"Provider export job failed: {e}", exc_info=True)
            return False

    def _handle_sunfire_export(self, job_params: dict) -> bool:
        """Handle Sunfire export job."""
        try:
            # Import here to avoid circular imports
            from app.jobs.sunfire_export import run_sunfire_export

            contract_id = job_params.get("contract_id", "H8879")
            date_from = job_params.get("date_from")
            date_to = job_params.get("date_to")

            logger.info(f"Executing Sunfire export: contract={contract_id}")
            if date_from or date_to:
                logger.info(f"Date filtering: from={date_from}, to={date_to}")

            result = run_sunfire_export(
                contract_id=contract_id, date_from=date_from, date_to=date_to
            )

            if result.get("success"):
                logger.info("Sunfire export completed successfully")
                return True
            else:
                logger.error(f"Sunfire export failed: {result.get('errors', [])}")
                return False

        except Exception as e:
            logger.error(f"Sunfire export job failed: {e}", exc_info=True)
            return False


def run_sqs_listener():
    """Main function to run SQS listener."""
    try:
        listener = SQSListener()
        listener.start()
    except Exception as e:
        logger.error(f"Failed to start SQS listener: {e}")
        raise


if __name__ == "__main__":
    run_sqs_listener()