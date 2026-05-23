"""
Baldwin County Eligibility File Service

Handles S3 ingestion from qhs-xfer buckets, CSV parsing, transformation to Cervey format,
and delivery to Cervey SFTP.
"""

import os
import tempfile
import shutil
from datetime import datetime
from typing import List, Dict, Any, Optional
import pandas as pd

from app.utils.logging_utils import setup_logging
from app.utils.s3util import S3Utils
from app.utils.sftp_util import SFTPUtil
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.cas_to_cervey_eligibility_generator import CASToCerveyEligibilityGenerator
from app.constants import (
    API_ENV,
    ENV_S3_BUCKET,
    BALDWIN_COUNTY_BASE_PREFIX,
    DATE_FORMAT,
)

logger = setup_logging()


class BaldwinCountyEligibilityError(Exception):
    """Custom exception for Baldwin County eligibility processing errors."""
    pass


class BaldwinCountyEligibilityService:
    """
    Service for processing Baldwin County eligibility files.

    Workflow:
    1. Fetch CSV files from qhs-xfer S3 bucket (/Eligibility/In)
    2. Archive original CSV to main S3 bucket (different prefix)
    3. Parse CSV and transform to Cervey format
    4. Generate Excel file using CAS to Cervey generator
    5. Upload Excel to main S3 bucket (for tracking)
    6. Upload Excel to Cervey SFTP (production only)
    7. Move original CSV to /Eligibility/Processed in qhs-xfer S3 bucket
    """

    def __init__(self):
        """Initialize the service with S3 and SFTP utilities."""
        self.s3_bucket = os.getenv(ENV_S3_BUCKET, "")
        self.s3_utils = S3Utils(self.s3_bucket) if self.s3_bucket else None
        self.api_env = os.getenv(API_ENV, "development").lower()

        # Get Baldwin County configuration from Cervey vendor config
        vendor_config = get_vendor_sftp_config("cervey")
        if not vendor_config:
            raise ValueError("Cervey vendor SFTP configuration not found")

        baldwin_settings = vendor_config.get("sftp_settings", {}).get("BALDWIN_COUNTY", {})
        if not baldwin_settings:
            raise ValueError("Baldwin County SFTP settings not found in Cervey vendor config")

        # S3 configuration for Baldwin County files
        # Map environment to S3 bucket
        env_bucket_map = {
            "development": "qhs-xfer-qa",
            "qa": "qhs-xfer-qa",
            "staging": "qhs-xfer-qa",
            "production": "qhs-xfer-prod"
        }
        if self.api_env not in env_bucket_map:
            raise ValueError(f"Unknown API_ENV '{self.api_env}' for Baldwin County S3 bucket mapping")
        self.baldwin_s3_bucket = env_bucket_map[self.api_env]
        self.baldwin_s3_utils = S3Utils(self.baldwin_s3_bucket)

        # S3 paths (full path from root: baldwin-county/Eligibility/In)
        self.s3_input_dir = "baldwin-county" + baldwin_settings.get("remote_directory", "/Eligibility/In")
        self.s3_archive_dir = "baldwin-county" + baldwin_settings.get("remote_directory_archive", "/Eligibility/Processed")

        # SFTP configuration for Cervey delivery
        secret_name = vendor_config.get("secret_name")
        if not secret_name:
            raise ValueError("Cervey secret name not found in vendor config")
        cervey_settings = vendor_config.get("sftp_settings", {})

        # Load credentials from secret
        self.sftp_host, self.sftp_user = self._load_sftp_credentials(secret_name, vendor_config)
        self.sftp_port = cervey_settings.get("port", 22)
        self.secret_name = secret_name

        # S3 prefix for archiving
        self.s3_prefix = baldwin_settings.get("s3_prefix", BALDWIN_COUNTY_BASE_PREFIX)

        # Cervey delivery SFTP path
        self.cervey_delivery_dir = cervey_settings.get("remote_directory_prod", "/ClaimsSupport/Eligibility")

        logger.info(f"[BALDWIN] Initialized with env={self.api_env}, baldwin_bucket={self.baldwin_s3_bucket}, input_dir={self.s3_input_dir}")

    def _load_sftp_credentials(self, secret_name: str, vendor_config: Dict[str, Any]) -> tuple:
        """
        Load SFTP credentials from AWS Secrets Manager.

        Args:
            secret_name: Name of the secret in AWS Secrets Manager
            vendor_config: Vendor configuration dictionary

        Returns:
            Tuple of (host, username)
        """
        try:
            sm = SecretsManagerUtils()
            secrets = sm.get_secret(secret_name)

            secret_keys = vendor_config.get("secret_keys", {})
            host_key = secret_keys.get("host")
            user_key = secret_keys.get("username")

            host = secrets.get(host_key) if host_key else None
            user = secrets.get(user_key) if user_key else None

            if not all([host, user]):
                raise ValueError(f"SFTP credentials not found in secret '{secret_name}'")

            return host, user

        except Exception as e:
            logger.error(f"[BALDWIN] Failed to load SFTP credentials: {e}")
            raise

    def process_eligibility_files(self) -> Dict[str, Any]:
        """
        Process all Baldwin County eligibility files from S3.

        Returns:
            dict: Result with success/failure status, files processed, and any errors
        """
        try:
            logger.info("[BALDWIN] Starting Baldwin County eligibility file processing")

            # Step 1: List CSV files in S3 directory
            csv_files = self._list_csv_files()
            if not csv_files:
                logger.info("[BALDWIN] No CSV files found in input directory")
                return {
                    "success": True,
                    "files_processed": 0,
                    "files_found": [],
                    "message": "No files to process"
                }

            logger.info(f"[BALDWIN] Found {len(csv_files)} CSV file(s) to process")

            # Step 2: Process each CSV file
            results = []
            for csv_file in csv_files:
                result = self._process_single_file(csv_file)
                results.append(result)

            # Summary
            successful = [r for r in results if r["success"]]
            failed = [r for r in results if not r["success"]]

            return {
                "success": len(failed) == 0,
                "files_processed": len(successful),
                "files_failed": len(failed),
                "results": results,
                "message": f"Processed {len(successful)}/{len(csv_files)} files successfully"
            }

        except Exception as e:
            logger.exception(f"[BALDWIN] Error during file processing: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Processing failed"
            }

    def _list_csv_files(self) -> List[str]:
        """List all CSV files in the S3 input directory."""
        try:
            # List all objects in the S3 input directory with .csv extension
            prefix = self.s3_input_dir.lstrip('/')
            csv_files = []

            paginator = self.baldwin_s3_utils.s3_client.get_paginator('list_objects_v2')
            for page in paginator.paginate(Bucket=self.baldwin_s3_bucket, Prefix=prefix):
                for obj in page.get('Contents', []):
                    key = obj['Key']
                    # Get the relative path after the prefix
                    rel_path = key[len(prefix):].lstrip('/')
                    # Only get CSV files directly in the input directory (not subdirectories)
                    if key.lower().endswith('.csv') and rel_path.count('/') == 0:
                        # Extract just the filename
                        filename = key.split('/')[-1]
                        csv_files.append(filename)

            logger.info(f"[BALDWIN] Found {len(csv_files)} CSV file(s) in s3://{self.baldwin_s3_bucket}{self.s3_input_dir}")
            return csv_files

        except Exception as e:
            logger.error(f"[BALDWIN] Error listing CSV files from S3: {e}")
            raise

    def _process_single_file(self, csv_filename: str) -> Dict[str, Any]:
        """
        Process a single CSV file through the complete workflow.

        Args:
            csv_filename: Name of the CSV file to process

        Returns:
            dict: Result with success status and details
        """
        temp_dir = None
        sftp = None
        try:
            logger.info(f"[BALDWIN] Processing file: {csv_filename}")

            # Get today's date for S3 paths
            today = datetime.now().strftime(DATE_FORMAT)

            # Create temp directory
            temp_dir = tempfile.mkdtemp(prefix="baldwin_")
            local_csv_path = os.path.join(temp_dir, csv_filename)

            # Step 1: Download CSV from S3
            s3_csv_key = f"{self.s3_input_dir}/{csv_filename}".replace('//', '/')
            self.baldwin_s3_utils.s3_client.download_file(
                Bucket=self.baldwin_s3_bucket,
                Key=s3_csv_key,
                Filename=local_csv_path
            )
            logger.info(f"[BALDWIN] Downloaded {csv_filename} from S3: s3://{self.baldwin_s3_bucket}/{s3_csv_key}")

            # Step 2: Archive original CSV to S3 (in main bucket, not Baldwin bucket)
            if self.s3_utils:
                s3_key = f"{self.s3_prefix}/archive/{today}/{csv_filename}"
                self.s3_utils.upload_file(local_csv_path, self.s3_bucket, s3_key)
                logger.info(f"[BALDWIN] Archived {csv_filename} to S3: {s3_key}")

            # Step 3: Parse CSV data
            member_data = self._parse_csv_file(local_csv_path)
            logger.info(f"[BALDWIN] Parsed {len(member_data)} member records from {csv_filename}")

            # Step 4: Transform to Cervey format and generate Excel
            # Generate filename using TUCK_eligibility_YYYYMMDD format (like CAS job)
            layout_path = os.path.join(
                os.path.dirname(__file__),
                '..',
                'config',
                'baldwin_county_eligibility_layout.json'
            )
            generator = CASToCerveyEligibilityGenerator(layout_path=layout_path)
            date_str = datetime.now().strftime("%Y%m%d")
            excel_filename = generator.generate_filename(date_str)
            local_excel_path = os.path.join(temp_dir, excel_filename)
            self._generate_cervey_excel(member_data, local_excel_path, generator)
            logger.info(f"[BALDWIN] Generated Cervey Excel file: {excel_filename}")

            # Step 5: Upload Excel to S3 (for tracking)
            if self.s3_utils:
                s3_key = f"{self.s3_prefix}/output/{today}/{excel_filename}"
                self.s3_utils.upload_file(local_excel_path, self.s3_bucket, s3_key)
                logger.info(f"[BALDWIN] Uploaded Excel to S3: {s3_key}")

            # Step 6: Upload Excel to Cervey SFTP (production only)
            if self.api_env == "production":
                # Get password field from vendor config
                cervey_vendor_config = get_vendor_sftp_config("cervey")
                if not cervey_vendor_config:
                    raise ValueError("Cervey vendor config not found")
                cervey_password_field = cervey_vendor_config.get("secret_keys", {}).get("password")
                if not cervey_password_field:
                    raise ValueError("Cervey password field not found in vendor config")

                sftp = SFTPUtil(
                    host=self.sftp_host,
                    username=self.sftp_user,
                    secret_name=self.secret_name,
                    port=self.sftp_port,
                    use_password=True,
                    password_field=cervey_password_field
                )
                remote_excel_path = f"{self.cervey_delivery_dir}/{excel_filename}"
                sftp.upload_file(local_excel_path, remote_excel_path)
                logger.info(f"[BALDWIN] Uploaded Excel to Cervey SFTP: {remote_excel_path}")
            else:
                logger.info(f"[BALDWIN] Skipping Cervey SFTP upload in {self.api_env} environment")

            # Step 7: Move original CSV to archive directory in S3
            s3_archive_key = f"{self.s3_archive_dir}/{csv_filename}".replace('//', '/')
            self._move_s3_file(s3_csv_key, s3_archive_key)
            logger.info(f"[BALDWIN] Moved {csv_filename} to S3 archive: s3://{self.baldwin_s3_bucket}/{s3_archive_key}")

            return {
                "success": True,
                "file": csv_filename,
                "records_processed": len(member_data),
                "excel_generated": excel_filename
            }

        except Exception as e:
            logger.exception(f"[BALDWIN] Error processing {csv_filename}: {e}")
            return {
                "success": False,
                "file": csv_filename,
                "error": str(e)
            }
        finally:
            # Clean up temp directory
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
                logger.debug(f"[BALDWIN] Cleaned up temp directory: {temp_dir}")

            # Close SFTP connection
            if sftp:
                try:
                    sftp.close()
                except Exception as e:
                    logger.warning(f"[BALDWIN] Error closing SFTP connection: {e}")

    def _parse_csv_file(self, csv_path: str) -> List[Dict[str, Any]]:
        """
        Parse Baldwin County CSV file and return list of member records.

        Applies crosswalk transformations:
        - Derive ARType from OTHSTSDTL (101/102 → BLDWNC, 103 → BLDWN3)
        - Cap Relationship values > 3 to 3

        Args:
            csv_path: Local path to CSV file

        Returns:
            List of dictionaries with member data
        """
        try:
            # Read CSV with pandas
            df = pd.read_csv(csv_path, dtype=str)

            # Convert to list of dictionaries
            records = df.to_dict('records')

            # Clean up NaN values and apply crosswalk transformations
            for record in records:
                for key, value in record.items():
                    if pd.isna(value):
                        record[key] = ""

                # Derive ARType from OTHSTSDTL per crosswalk rules
                self._derive_artype(record)

                # Cap Relationship values > 3 to 3
                self._cap_relationship(record)

            logger.info(f"[BALDWIN] Parsed {len(records)} records from CSV")
            return records

        except Exception as e:
            logger.error(f"[BALDWIN] Error parsing CSV file: {e}")
            raise

    def _derive_artype(self, record: Dict[str, Any]):
        """
        Derive ARType from OTHSTSDTL per crosswalk rules.

        Rules:
        - If OTHSTSDTL ends with 101 or 102 → BLDWNC
        - If OTHSTSDTL ends with 103 → BLDWN3

        Args:
            record: Member record dictionary (modified in place)
        """
        othstsdtl = str(record.get("OTHSTSDTL", "")).strip()
        if othstsdtl.endswith("101") or othstsdtl.endswith("102"):
            record["ARTYPE"] = "BLDWNC"
        elif othstsdtl.endswith("103"):
            record["ARTYPE"] = "BLDWN3"

    def _cap_relationship(self, record: Dict[str, Any]):
        """
        Cap Relationship values greater than 3 to 3 per crosswalk rules.

        Args:
            record: Member record dictionary (modified in place)
        """
        rel = str(record.get("REL", "")).strip()
        if rel:
            try:
                rel_int = int(rel)
                if rel_int > 3:
                    record["REL"] = "3"
                    logger.debug(f"[BALDWIN] Capped REL from {rel} to 3 for record {record.get('CARDID', 'unknown')}")
            except ValueError:
                pass

    def _generate_cervey_excel(
        self,
        member_data: List[Dict[str, Any]],
        output_path: str,
        generator: Optional[CASToCerveyEligibilityGenerator] = None
    ):
        """
        Generate Cervey-format Excel file from member data.

        Args:
            member_data: List of member record dictionaries
            output_path: Local path for output Excel file
            generator: Optional CASToCerveyEligibilityGenerator instance
        """
        try:
            # Use provided generator or create new one with Baldwin layout
            if generator is None:
                layout_path = os.path.join(
                    os.path.dirname(__file__),
                    '..',
                    'config',
                    'baldwin_county_eligibility_layout.json'
                )
                generator = CASToCerveyEligibilityGenerator(layout_path=layout_path)
            result = generator.generate_file(
                member_data=member_data,
                output_path=output_path
            )

            if not result.get('success'):
                raise BaldwinCountyEligibilityError(f"Excel generation failed: {result.get('error')}")

            logger.info(f"[BALDWIN] Generated Cervey Excel with {len(member_data)} records")

        except Exception as e:
            logger.error(f"[BALDWIN] Error generating Cervey Excel: {e}")
            raise

    def _move_s3_file(self, s3_source_key: str, s3_dest_key: str):
        """
        Move a file within the Baldwin S3 bucket from source to destination.

        This is done by copying the file to the new location and then deleting the original.

        Args:
            s3_source_key: Source S3 key
            s3_dest_key: Destination S3 key
        """
        try:
            # Copy the file to the new location
            copy_source = {
                'Bucket': self.baldwin_s3_bucket,
                'Key': s3_source_key
            }
            self.baldwin_s3_utils.s3_client.copy_object(
                CopySource=copy_source,
                Bucket=self.baldwin_s3_bucket,
                Key=s3_dest_key
            )
            logger.info(f"[BALDWIN] Copied file from s3://{self.baldwin_s3_bucket}/{s3_source_key} to s3://{self.baldwin_s3_bucket}/{s3_dest_key}")

            # Delete the original file
            self.baldwin_s3_utils.s3_client.delete_object(
                Bucket=self.baldwin_s3_bucket,
                Key=s3_source_key
            )
            logger.info(f"[BALDWIN] Deleted original file from s3://{self.baldwin_s3_bucket}/{s3_source_key}")

        except Exception as e:
            logger.error(f"[BALDWIN] Error moving file in S3 from {s3_source_key} to {s3_dest_key}: {e}")
            raise
