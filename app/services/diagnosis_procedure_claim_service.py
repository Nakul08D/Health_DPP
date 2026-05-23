"""
Diagnosis Procedure Claim Service

This service handles the generation and delivery of diagnosis procedure claim files.
It fetches paid claims data from the API, generates CSV files, and sends them via email using SMTP.

This is a weekly job that runs every Monday and pulls the prior week's paid-claim data.
"""

import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional

from app.utils.rest_client import RestClient
from app.utils.smtp_util import create_smtp_client, SMTPError
from app.utils.s3util import S3Utils
from app.utils.diagnosis_procedure_claim_generator import DiagnosisProcedureClaimGenerator
from app.constants import API_ENV, ENV_S3_BUCKET
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class DiagnosisProcedureClaimService:
    """Service for processing and delivering diagnosis procedure claim files."""

    def __init__(self, api_env: Optional[str] = None, group_id: str = "HMH8879"):
        """
        Initialize the service.

        Args:
            api_env: API environment (local, development, production)
            group_id: Group ID for filtering claims (default: HMH8879)
        """
        self.api_env = api_env or os.getenv(API_ENV, 'local')
        self.group_id = group_id
        self.core_api_base_url = os.getenv('COREAPI_BASE_URL', 'http://localhost:3000')
        self.rest_client = RestClient(base_url=self.core_api_base_url)
        self.generator = DiagnosisProcedureClaimGenerator()
        self.smtp_client = None
        self.s3_bucket = os.getenv(ENV_S3_BUCKET, 'qhs-xfer')
        self.s3_utils = S3Utils(bucket_name=self.s3_bucket)

        logger.info(f"Initialized DiagnosisProcedureClaimService for environment: {self.api_env}, group_id: {self.group_id}")
    
    def _initialize_smtp_client(self):
        """Initialize SMTP client for email delivery."""
        try:
            if not self.smtp_client:
                self.smtp_client = create_smtp_client(api_env=self.api_env)
                logger.info("SMTP client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize SMTP client: {e}")
            raise

    def _get_prior_week_dates(self) -> tuple:
        """
        Calculate the prior week's date range (Monday to Sunday).

        Returns:
            Tuple of (start_date, end_date) as strings in YYYY-MM-DD format
        """
        today = datetime.now()
        # Get the most recent Monday (today or before)
        days_since_monday = today.weekday()  # Monday is 0, Sunday is 6

        # If today is Monday, get last Monday (7 days ago)
        # Otherwise, get the Monday of current week
        if days_since_monday == 0:
            # Today is Monday, so prior week ended yesterday (Sunday)
            prior_week_end = today - timedelta(days=1)
        else:
            # Get to the most recent Monday, then go back one more week
            prior_week_end = today - timedelta(days=days_since_monday + 1)

        # Prior week start is 6 days before the end (Monday)
        prior_week_start = prior_week_end - timedelta(days=6)

        start_date = prior_week_start.strftime('%Y-%m-%d')
        end_date = prior_week_end.strftime('%Y-%m-%d')

        logger.info(f"Prior week date range: {start_date} to {end_date}")
        return start_date, end_date

    def fetch_claim_data(
        self,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 1000
    ) -> List[Dict]:
        """
        Fetch paid claims data from the API.

        API Endpoint: /diagnosisandprocedure/paid-claims?group_id=HMH8879

        Args:
            date_from: Start date for claims (YYYY-MM-DD format). If None, uses prior week start.
            date_to: End date for claims (YYYY-MM-DD format). If None, uses prior week end.
            limit: Number of records per page (default: 1000)

        Returns:
            List of claim records
        """
        try:
            # Use prior week dates if not provided
            if not date_from or not date_to:
                date_from, date_to = self._get_prior_week_dates()

            logger.info(f"Fetching paid claims for group_id={self.group_id} from {date_from} to {date_to}")

            # API endpoint for diagnosis and procedure paid claims
            endpoint = "diagnosisandprocedure/paid-claims"

            # Fetch data with pagination
            all_claims = []
            offset = 0

            while True:
                params = {
                    'group_id': self.group_id,
                    'from_date': date_from,
                    'to_date': date_to,
                    'offset': offset,
                    'limit': limit
                }

                logger.info(f"Fetching claims with offset={offset}, limit={limit}")
                response = self.rest_client.fetch_data(endpoint, params=params)

                if not response or 'claims' not in response:
                    logger.warning(f"No claims data returned from API at offset {offset}")
                    break

                claims = response['claims']
                if not claims:
                    logger.info(f"No more claims found at offset {offset}")
                    break

                all_claims.extend(claims)
                returned_count = response.get('returned_count', len(claims))
                total_count = response.get('total_count', 0)
                has_more = response.get('has_more', False)

                logger.info(f"Retrieved {returned_count} claims (Total: {total_count}, Has more: {has_more})")

                # Check if there are more pages
                if not has_more:
                    logger.info("No more claims to fetch")
                    break

                # Update offset for next page
                offset += returned_count

            logger.info(f"Total claims retrieved: {len(all_claims)}")
            return all_claims

        except Exception as e:
            logger.error(f"Error fetching claim data: {e}", exc_info=True)
            raise
    
    def _upload_to_s3(self, file_path: str, s3_key: str) -> bool:
        """
        Upload file to S3.
        
        Args:
            file_path: Local file path
            s3_key: S3 object key
            
        Returns:
            True if upload successful, False otherwise
        """
        try:
            logger.info(f"Uploading file to S3: s3://{self.s3_bucket}/{s3_key}")
            self.s3_utils.upload_file(file_path, self.s3_bucket, s3_key)
            logger.info("File uploaded to S3 successfully")
            return True
        except Exception as e:
            logger.error(f"Error uploading to S3: {e}", exc_info=True)
            return False
    
    def send_via_email(
        self,
        file_path: str,
        record_count: int = 0,
        date_str: Optional[str] = None
    ) -> bool:
        """
        Send the generated file via email using SMTP.
        
        Args:
            file_path: Path to the file to send
            record_count: Number of records in the file
            date_str: Date string for email subject/body
            
        Returns:
            True if email sent successfully, False otherwise
        """
        try:
            # Skip email in local mode
            if self.api_env == 'local':
                logger.info("Local mode: Skipping email delivery")
                return True
            
            # Initialize SMTP client if not already done
            if not self.smtp_client:
                self._initialize_smtp_client()
            
            # Use current date if not provided
            if not date_str:
                date_str = datetime.now().strftime("%Y-%m-%d")
            
            logger.info(f"Sending file via email: {file_path}")
            
            # Send email with attachment
            success = self.smtp_client.send_file_via_email(
                file_path=file_path,
                record_count=record_count,
                date_str=date_str
            )
            
            if success:
                logger.info("File sent via email successfully")
            else:
                logger.error("Failed to send file via email")
            
            return success
            
        except SMTPError as e:
            logger.error(f"SMTP error while sending email: {e}")
            return False
        except Exception as e:
            logger.error(f"Error sending file via email: {e}", exc_info=True)
            return False
    
    def _prepare_output_directory(self, output_dir: Optional[str]) -> str:
        """
        Prepare and return the output directory path.

        Args:
            output_dir: Optional output directory path

        Returns:
            Output directory path
        """
        if not output_dir:
            output_dir = "app/output/diagnosis_procedure_claim" if self.api_env == 'local' else "temp/diagnosis_procedure_claim"

        Path(output_dir).mkdir(parents=True, exist_ok=True)
        logger.info(f"Output directory: {output_dir}")
        return output_dir

    def _handle_no_data_response(self, date_from: str, date_to: str) -> Dict[str, Any]:
        """
        Create response for no data scenario.

        Args:
            date_from: Start date
            date_to: End date

        Returns:
            Response dictionary
        """
        logger.info("No claim data found for the specified date range")
        return {
            'success': True,
            'no_data': True,
            'message': 'No claim data found for the specified date range',
            'records_processed': 0,
            'date_range': f"{date_from} to {date_to}",
            'group_id': self.group_id,
            's3_uploaded': False,
            'email_sent': False
        }

    def _process_file_generation(self, claim_data: List[Dict], output_dir: str) -> Optional[Dict[str, Any]]:
        """
        Generate file from claim data.

        Args:
            claim_data: List of claim records
            output_dir: Output directory path

        Returns:
            Generation result or None if failed
        """
        logger.info("Step 2: Generating CSV file...")
        result = self.generator.generate_file(claim_data, output_dir)

        if not result.get('success'):
            logger.error(f"File generation failed: {result.get('error')}")
            return None

        logger.info(f"File generated successfully: {result.get('file_path')}")
        logger.info(f"Records processed: {result.get('records_processed', 0)} out of {len(claim_data)}")
        return result

    def _upload_and_send(self, file_path: str, filename: str, records_processed: int, date_to: str) -> tuple:
        """
        Upload file to S3 and send via email.

        Args:
            file_path: Path to generated file
            filename: Name of generated file
            records_processed: Number of records processed
            date_to: End date for date range

        Returns:
            Tuple of (s3_uploaded, s3_key, email_sent)
        """
        logger.info("Step 3: Uploading file to S3...")
        s3_key = f"diagnosis_procedure_claim/{filename}"
        s3_uploaded = self._upload_to_s3(file_path, s3_key)

        if s3_uploaded:
            logger.info(f"File uploaded to S3: s3://{self.s3_bucket}/{s3_key}")
        else:
            logger.warning("S3 upload failed, but continuing with email delivery")

        logger.info("Step 4: Sending file via email (SMTP)...")
        email_sent = self.send_via_email(file_path=file_path, record_count=records_processed, date_str=date_to)

        if email_sent:
            logger.info("File sent via email successfully")
        else:
            logger.warning("Email delivery failed")

        return s3_uploaded, s3_key, email_sent

    def process_claim_file(
        self,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        output_dir: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Process diagnosis procedure claim file: fetch data, generate file, upload to S3, and send via email.

        This is a weekly job that runs every Monday and pulls the prior week's paid-claim data.

        Args:
            date_from: Start date for claims (YYYY-MM-DD format). If None, uses prior week start.
            date_to: End date for claims (YYYY-MM-DD format). If None, uses prior week end.
            output_dir: Output directory for generated file

        Returns:
            Dictionary with processing results including:
                - success: Boolean indicating overall success
                - file_path: Path to generated file
                - filename: Name of generated file
                - records_processed: Number of valid records processed
                - total_input_records: Total number of input records
                - validation_errors: List of validation errors
                - s3_uploaded: Boolean indicating S3 upload success
                - s3_key: S3 object key if uploaded
                - email_sent: Boolean indicating email delivery success
                - date_range: Date range used for fetching data
        """
        try:
            logger.info("=" * 80)
            logger.info("Starting diagnosis procedure claim file processing")
            logger.info(f"Group ID: {self.group_id}")
            logger.info("=" * 80)

            if not date_from or not date_to:
                date_from, date_to = self._get_prior_week_dates()

            logger.info(f"Processing claims for date range: {date_from} to {date_to}")

            output_dir = self._prepare_output_directory(output_dir)

            logger.info("Step 1: Fetching paid claims data from API...")
            claim_data = self.fetch_claim_data(date_from=date_from, date_to=date_to)

            if not claim_data:
                return self._handle_no_data_response(date_from, date_to)

            logger.info(f"Successfully fetched {len(claim_data)} claims")

            result = self._process_file_generation(claim_data, output_dir)
            if not result:
                return result

            file_path = result.get('file_path')
            filename = result.get('filename')
            records_processed = result.get('records_processed', 0)

            s3_uploaded, s3_key, email_sent = self._upload_and_send(file_path, filename, records_processed, date_to)

            logger.info("=" * 80)
            logger.info("Processing completed successfully")
            logger.info(f"Summary: {records_processed} records processed, S3: {s3_uploaded}, Email: {email_sent}")
            logger.info("=" * 80)

            return {
                'success': True,
                'file_path': file_path,
                'filename': filename,
                'records_processed': records_processed,
                'total_input_records': len(claim_data),
                'validation_errors': result.get('validation_errors', []),
                's3_uploaded': s3_uploaded,
                's3_key': s3_key if s3_uploaded else None,
                'email_sent': email_sent,
                'date_range': f"{date_from} to {date_to}",
                'group_id': self.group_id
            }

        except Exception as e:
            logger.error(f"Error processing claim file: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e),
                'records_processed': 0,
                'date_range': f"{date_from} to {date_to}" if date_from and date_to else "N/A",
                'group_id': self.group_id
            }

