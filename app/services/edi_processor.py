# app/processors/edi_processor.py

import os
import io
import time
import threading
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from pyx12.x12file import X12Reader
from app.utils.edi_creator import VendorEDIService
from app.utils.rest_client import RestClient
from app.utils.data_mapper.mapper import Mapper
from app.utils.data_mapper.reveleer_837i_mapper import Reveleer837IMapper
from app.utils.data_mapper.reveleer_837p_mapper import Reveleer837PMapper
from app.utils.s3util import S3Utils
from app.utils.logging_utils import get_logger
from app.utils.sftp_util import create_sftp_client_from_vendor_config, SFTPError
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.constants import PROD_API_ENV, API_ENV

# Initialize the custom logger
logger = get_logger()

# Timestamp format constants for EDI file naming
_EDI_DATE_FMT = "D%Y%m%d"
_EDI_TIME_FMT = "T%H%M%S"


class EDIProcessor:
    def __init__(self, s3_bucket: str, max_workers: int = 5, batch_size: int = 3000, single_transaction_set: bool = False):
        self.s3_bucket = s3_bucket
        self.edi_service = VendorEDIService()
        self.max_workers = max_workers

        # Validate and set batch size for multi-claim files (None = single claim per file)
        if batch_size is not None:
            if batch_size < 1:
                raise ValueError("Batch size must be at least 1")
            if batch_size > 3000:
                raise ValueError("Batch size cannot exceed 3000 claims per file")
        self.batch_size = batch_size

        # Configuration for transaction set mode
        self.single_transaction_set = single_transaction_set

        # Prefix (T or P) for file naming
        self.env_prefix = os.getenv("EDI_ENV_PREFIX", "T")
        # Check if running in local environment
        self.is_local = os.getenv(API_ENV, "development").lower() == "local"
        self.local_output_dir = os.getenv("LOCAL_OUTPUT_DIR", "./edi_output")

        # Only initialize S3Utils if not running locally
        if not self.is_local:
            self.s3_utils = S3Utils(bucket_name=s3_bucket)
        else:
            self.s3_utils = None
            logger.info(f"Running in local mode. Files will be saved to: {self.local_output_dir}")

        if self.batch_size:
            transaction_mode = "single transaction set" if self.single_transaction_set else "multiple transaction sets"
            logger.info(f"Batch mode enabled: {self.batch_size} claims per EDI file ({transaction_mode})")

        # Track generated files for downstream processing (e.g., SFTP upload)
        self.generated_files = []

        # Thread-safe timestamp tracking to prevent file name collisions
        self._file_name_lock = threading.Lock()
        self._last_used_timestamp = None

        # Initialize secrets manager for SFTP credentials
        self.secrets_manager = SecretsManagerUtils()

    def _get_unique_timestamp(self) -> datetime:
        """
        Get a unique timestamp for file naming, ensuring no two files share the same HHMMSS.
        This implementation avoids synthesizing timestamps that are ahead of the system
        clock by waiting until the next real second when a collision would occur.
        """
        with self._file_name_lock:
            now = datetime.now().replace(microsecond=0)
            # If the current second is not strictly greater than the last used one,
            # wait until the system clock advances to the next second.
            while self._last_used_timestamp is not None and now <= self._last_used_timestamp:
                time_to_sleep = 1.0 - (time.time() % 1.0)
                time.sleep(time_to_sleep)
                now = datetime.now().replace(microsecond=0)
            self._last_used_timestamp = now
            return now

    def validate_schema(self, edi_content: str) -> bool:
        """
        Validate the generated EDI file using pyx12's X12Reader.
        """
        try:
            start_time = time.time()
            errors = []
            edi_stream = io.StringIO(edi_content)
            reader = X12Reader(edi_stream)

            for _ in reader:
                errors.extend(reader.pop_errors())
            errors.extend(reader.pop_errors())
            reader.cleanup()
            errors.extend(reader.pop_errors())

            latency = time.time() - start_time
            logger.info(f"Schema validation took {latency:.4f} seconds.")

            if errors:
                code, msg = errors[0][1], errors[0][2]
                logger.error(f"Schema validation failed: {len(errors)} errors. Error: {code} - {msg}")

                # Debug: Count actual segments in the first transaction set for troubleshooting
                if "SE count" in msg:
                    self._debug_segment_count(edi_content)

                return False
            return True

        except Exception as e:
            logger.error(f"Schema validation exception: {e}")
            return False

    def _debug_segment_count(self, edi_content: str):
        """
        Debug helper to count segments in the first transaction set.
        """
        try:
            lines = edi_content.split('~')
            in_first_st = False
            segment_count = 0
            first_st_segments = []

            for line in lines:
                line = line.strip()
                if not line:
                    continue

                # Start counting after first ST
                if line.startswith('ST*') and not in_first_st:
                    in_first_st = True
                    segment_count = 1
                    first_st_segments.append(line)
                elif in_first_st:
                    # Stop counting at first SE
                    if line.startswith('SE*'):
                        segment_count += 1
                        first_st_segments.append(line)
                        break
                    else:
                        segment_count += 1
                        first_st_segments.append(line)

            logger.error(f"DEBUG: Actual segment count in first transaction set: {segment_count}")
            logger.error(f"DEBUG: SE segment reports: {first_st_segments[-1] if first_st_segments else 'N/A'}")

            # Log all segments for detailed analysis
            for i, seg in enumerate(first_st_segments, 1):
                logger.error(f"DEBUG: Segment {i:02d}: {seg}")

        except Exception as e:
            logger.error(f"DEBUG: Error counting segments: {e}")

    def _save_file_locally(self, file_name: str, content: str) -> dict:
        """
        Save EDI content to local file system.
        """
        try:
            # Ensure local output directory exists
            output_dir = Path(self.local_output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)

            # Full file path
            file_path = output_dir / file_name

            # Write content to file
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)

            logger.info(f"File saved locally: {file_path}")
            return {"success": True, "path": str(file_path)}

        except Exception as e:
            logger.error(f"Failed to save file locally: {e}")
            return {"error": str(e)}

    def _build_834_context(self, record: dict) -> dict:
        """
        Build context for 834 EDI type from pre-formatted data.
        Used by Scripius and Avesis vendors.
        """
        data_section = record.get('data', {})

        context = {
            'transactions': data_section.get('transactions', [])
        }

        # Extract headers - only include if they exist
        isa_header = data_section.get('isa_header')
        gs_header = data_section.get('gs_header')

        if isa_header is not None:
            context['isa_header'] = isa_header
        if gs_header is not None:
            context['gs_header'] = gs_header

        return context

    def _is_834_vendor(self, vendor: str, edi_type: str) -> bool:
        """Check if vendor uses 834 EDI type with pre-formatted data."""
        return vendor.lower() in ('scripius', 'avesis', 'cigna', 'hri') and edi_type.upper() == '834'

    def _get_reveleer_context(self, edi_type: str, record: dict) -> dict:
        """Get mapper context for Reveleer vendor."""
        if edi_type.upper() == '837I':
            return Reveleer837IMapper._map_single_claim(record)
        elif edi_type.upper() == '837P':
            mapper = Reveleer837PMapper()
            return mapper.map_query_result(record)
        return Mapper.map(record)

    def _get_mapper_context(self, vendor: str, edi_type: str, record: dict, seq_idx: int) -> dict:
        """
        Get the appropriate mapper context based on vendor and EDI type.
        """
        # Handle vendors with pre-formatted 834 data
        if self._is_834_vendor(vendor, edi_type):
            context = self._build_834_context(record)
            # For Scripius, Cigna, and HRI, always force single transaction set mode
            if vendor.lower() in ('scripius', 'cigna', 'hri'):
                context['single_transaction_set'] = True
                logger.info(f"{vendor} vendor: forcing single transaction set mode")
            else:
                # Add transaction set configuration to context for other 834 vendors
                context['single_transaction_set'] = self.single_transaction_set
            return context

        # Extract JSON data if present
        if record.get('json'):
            record = record.get('json')

        # Use appropriate mapper based on vendor and EDI type
        if vendor.lower() == 'reveleer':
            context = self._get_reveleer_context(edi_type, record)
        else:
            context = Mapper.map(record)

        # Add transaction set configuration to context for all vendors
        # For Scripius and Cigna, always force single transaction set mode
        if vendor.lower() in ('scripius', 'cigna'):
            context['single_transaction_set'] = True
        else:
            context['single_transaction_set'] = self.single_transaction_set
        return context



    def _get_template_path(self, vendor: str, edi_type: str, is_batch: bool = False) -> str:
        """
        Get the appropriate template path based on vendor, EDI type, batch mode, and transaction set configuration.

        Args:
            vendor: Vendor name
            edi_type: EDI transaction type
            is_batch: Whether this is for batch processing

        Returns:
            Template file path
        """
        base_template = f"{vendor}_{edi_type}"
        if is_batch:
            return f"vendors/{base_template}_batch.j2"
        else:
            return f"vendors/{base_template}.j2"

    def _build_s3_key(self, file_name: str, vendor: str = None, edi_type: str = None) -> str:
        """
        Build S3 key with vendor-specific folder structure.

        Args:
            file_name: Base file name
            vendor: Vendor name (optional)
            edi_type: EDI type (optional)

        Returns:
            S3 key path
        """
        # For Avesis 834, use the B2BI inbound path structure
        if vendor and vendor.lower() == 'avesis' and edi_type and edi_type.upper() == '834':
            trading_partner_id = os.getenv("AVESIS_B2BI_TRADING_PARTNER_ID", "tp-avesis")
            return f"avesis/inbound/{edi_type}/input/{trading_partner_id}/{file_name}"
        # Scripius 834 uses the B2BI inbound path structure
        if vendor and vendor.lower() == 'scripius' and edi_type and edi_type.upper() == '834':
            trading_partner_id = os.getenv("SCRIPIUS_B2BI_TRADING_PARTNER_ID", "tp-scripius")
            return f"scripius/inbound/{edi_type}/input/{trading_partner_id}/{file_name}"
        # Reveleer uses the B2BI inbound path structure
        if vendor and vendor.lower() == 'reveleer':
            trading_partner_id = os.getenv("REVELEER_B2BI_TRADING_PARTNER_ID", "tp-ff3ff22f13214994b")
            return f"reveleer/inbound/{edi_type}/input/{trading_partner_id}/{file_name}"
        # Cigna 834 uses the same B2BI inbound path structure
        if vendor and vendor.lower() == 'cigna' and edi_type and edi_type.upper() == '834':
            trading_partner_id = os.getenv("CIGNA_B2BI_TRADING_PARTNER_ID", "tp-cigna")
            return f"cigna/inbound/{edi_type}/input/{trading_partner_id}/{file_name}"
        # HRI 834 uses the B2BI inbound path structure
        if vendor and vendor.lower() == 'hri' and edi_type and edi_type.upper() == '834':
            trading_partner_id = os.getenv("HRI_B2BI_TRADING_PARTNER_ID", "tp-hri")
            return f"hri/inbound/{edi_type}/input/{trading_partner_id}/{file_name}"
        # Default path for all other vendors
        return f"{vendor.lower()}/{edi_type}/{file_name}"

    def _get_avesis_file_name(self) -> str:
        """
        Generate Avesis-specific file name in the format:
        [T/P].MEMBER.ELIGIBILITY.EXPORT.YYYYMMDD_HHMMSS.834

        Returns:
            Formatted file name
        """
        # Get unique timestamp to avoid file name collisions across concurrent workers
        unique_ts = self._get_unique_timestamp()
        date_str = unique_ts.strftime("%Y%m%d")
        time_str = unique_ts.strftime("%H%M%S")

        # Determine environment suffix based on API_ENV variable
        environment = os.getenv(API_ENV, "").lower()
        env_suffix = "P" if environment in ["production", "prod"] else "T"

        # Build file name: [T/P].MEMBER.ELIGIBILITY.EXPORT.YYYYMMDD_HHMMSS.834
        file_name = f"{env_suffix}.MEMBER.ELIGIBILITY.EXPORT.{date_str}_{time_str}.834"

        return file_name

    def _get_cigna_file_name(self) -> str:
        """
        Generate Cigna-specific file name in the format:
        Qualexa_Eligibility_CIGNA_CCYYMMDD.txt (production)
        Qualexa_Eligibility_Test_CIGNA_CCYYMMDD.txt (other environments)

        Returns:
            Formatted file name
        """
        # Get current date in CCYYMMDD format (e.g., 20260128)
        date_str = datetime.now().strftime("%Y%m%d")

        # Determine environment based on API_ENV variable
        environment = os.getenv(API_ENV, "").lower()
        
        if environment == PROD_API_ENV:
            # Production format: Qualexa_Eligibility_CIGNA_CCYYMMDD.txt
            file_name = f"Qualexa_Eligibility_CIGNA_{date_str}.txt"
        else:
            # Other environments: Qualexa_Eligibility_Test_CIGNA_CCYYMMDD.txt
            file_name = f"Qualexa_Eligibility_Test_CIGNA_{date_str}.txt"

        return file_name

    def _get_hri_file_name(self) -> str:
        """
        Generate HRI-specific file name.
        Production: HealthyMississippi_834_yyyymmdd_hhmmss.txt (HRI-approved naming convention)
        Other environments: [T/P].EDPS.HRI.Dyyyymmdd.Thhmmss.DAT (standard naming)

        Returns:
            Formatted file name
        """
        # Get unique timestamp to avoid file name collisions across concurrent workers
        unique_ts = self._get_unique_timestamp()

        environment = os.getenv(API_ENV, "").lower()

        if environment == PROD_API_ENV:
            # Production: use HRI-approved naming convention
            date_str = unique_ts.strftime("%Y%m%d")
            time_str = unique_ts.strftime("%H%M%S")
            file_name = f"HealthyMississippi_834_{date_str}_{time_str}.txt"
        else:
            # Other environments: use standard naming format
            date_str = unique_ts.strftime(_EDI_DATE_FMT)
            time_str = unique_ts.strftime(_EDI_TIME_FMT)
            file_name = f"{self.env_prefix}.EDPS.HRI.{date_str}.{time_str}.DAT"

        return file_name

    def _upload_to_sftp(self, file_name: str, file_content: str, vendor: str) -> bool:
        """
        Upload file to vendor SFTP server if EDI key is present in sftp_settings.
        
        Args:
            file_name: Name of the file to upload
            file_content: Content of the file to upload
            vendor: Vendor name for SFTP configuration
            
        Returns:
            bool: True if upload successful, False if skipped
            
        Raises:
            SFTPError: If SFTP upload fails
        """
        try:
            # Skip SFTP upload in local mode
            if self.is_local:
                logger.info(f"Skipping SFTP upload in local mode for vendor: {vendor}")
                return False

            # Get vendor SFTP configuration
            vendor_config = get_vendor_sftp_config(vendor)
            if not vendor_config:
                logger.info(f"No SFTP configuration found for vendor: {vendor}")
                return False

            sftp_settings = vendor_config.get('sftp_settings', {})
            
            # Check if EDI key exists in sftp_settings
            if 'EDI' not in sftp_settings:
                logger.info(f"EDI key not found in SFTP settings for vendor: {vendor}")
                return False

            logger.info(f"Starting SFTP upload for vendor: {vendor}")

            # Get secrets data using secrets manager
            secret_name = vendor_config.get('secret_name')
            if not secret_name:
                raise SFTPError(f"Secret name not configured for vendor: {vendor}")

            secrets_data = self.secrets_manager.get_secret(secret_name)
            if 'error' in secrets_data:
                raise SFTPError(f"Failed to retrieve secrets for {vendor}: {secrets_data['error']}")

            # Determine environment and remote directory
            environment = os.getenv(API_ENV, "development").lower()
            edi_settings = sftp_settings['EDI']
            
            if environment == PROD_API_ENV:
                remote_directory = edi_settings.get('remote_directory_prod')
            else:
                remote_directory = edi_settings.get('remote_directory')

            if not remote_directory:
                raise SFTPError(f"Remote directory not configured for environment: {environment}")

            logger.info(f"Using remote directory: {remote_directory} for environment: {environment}")

            # Create SFTP client from vendor configuration
            sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)

            # Upload file using SFTP client
            with sftp_client:
                remote_file_path = f"{remote_directory.rstrip('/')}/{file_name}"
                success = sftp_client.upload_file_content(file_content, remote_file_path)
                
                if success:
                    logger.info(f"Successfully uploaded file to SFTP: {remote_file_path}")
                    return True
                else:
                    raise SFTPError(f"SFTP upload returned False for file: {file_name}")

        except Exception as e:
            logger.error(f"SFTP upload failed for vendor {vendor}: {e}")
            raise SFTPError(f"SFTP upload failed: {e}")

    def _register_with_tracker(
        self,
        file_name: str,
        vendor: str,
        edi_type: str,
        s3_bucket: str,
        s3_key: str | None,
        file_size_bytes: int,
        total_claims: int | None = None,
        batch_index: int | None = None,
    ) -> None:
        """
        Register a generated EDI file with the coreapi outbound file tracker.

        This is called only for Reveleer 837P/837I files. The tracker records
        the file's initial GENERATED status so downstream processing (B2BI
        validation → SFTP upload) can update the same record.

        The call is fire-and-forget: failures are logged but do NOT block
        the EDI generation pipeline.
        """
        try:
            coreapi_base_url = os.getenv("COREAPI_BASE_URL")
            if not coreapi_base_url:
                logger.warning("COREAPI_BASE_URL not set — skipping tracker registration")
                return

            rest = RestClient(coreapi_base_url)
            payload = {
                "file_name": file_name,
                "vendor": vendor.lower(),
                "edi_type": edi_type.upper(),
                "s3_bucket": s3_bucket,
                "s3_key": s3_key,
                "file_size_bytes": file_size_bytes,
                "total_claims": total_claims,
                "batch_index": batch_index,
            }

            resp = rest.post_data("edi-tracker/files", json_data=payload)
            if resp and resp.get("data"):
                tracker_data = resp["data"]
                tracker_id = tracker_data.get("id")
                logger.info(
                    f"Tracker record created (id={tracker_id}) for {file_name}"
                )
            else:
                logger.warning(
                    f"Tracker API returned unexpected response for {file_name}: {resp}"
                )

        except Exception as e:
            # Non-fatal — don't break the EDI pipeline for tracker issues
            logger.warning(f"Failed to register {file_name} with tracker: {e}")

    def _save_edi_file(self, file_name: str, edi_content: str, seq_idx: int, vendor: str = None, edi_type: str = None, total_claims: int = None) -> dict:
        """
        Save EDI file either locally or to S3 based on environment.
        Also upload to SFTP if vendor configuration supports it.

        Args:
            file_name: Name of the file to save
            edi_content: EDI content to save
            seq_idx: Sequence index for logging
            vendor: Vendor name (optional, for S3 path organization and SFTP upload)
            edi_type: EDI type (optional, for S3 path organization)
            total_claims: Number of claims in this file (optional, for tracker)

        Returns:
            dict: Response with file metadata including 'filename' and 'content'
        """
        response, s3_key = self._persist_edi_file(file_name, edi_content, seq_idx, vendor, edi_type)

        # Add file metadata to response for downstream processing (e.g., SFTP upload)
        response['filename'] = file_name
        response['content'] = edi_content
        response['s3_key'] = s3_key

        # Handle SFTP upload or tracker registration
        self._handle_post_save(response, file_name, edi_content, seq_idx, vendor, edi_type, s3_key, total_claims)

        return response

    def _persist_edi_file(self, file_name: str, edi_content: str, seq_idx: int, vendor: str = None, edi_type: str = None) -> tuple:
        """Persist EDI content to local storage or S3. Returns (response, s3_key)."""
        upload_start = time.time()

        if self.is_local:
            response = self._save_file_locally(file_name, edi_content)
            upload_latency = time.time() - upload_start
            logger.info(f"Local file save for seq {seq_idx} took {upload_latency:.4f} seconds.")
            s3_key = None
        else:
            if self.s3_utils is None:
                raise ValueError("S3Utils not initialized but not running in local mode")
            s3_key = self._build_s3_key(file_name, vendor, edi_type)
            response = self.s3_utils.put_object(s3_key, edi_content)
            upload_latency = time.time() - upload_start
            logger.info(f"S3 upload for seq {seq_idx} took {upload_latency:.4f} seconds.")

        if 'error' in response:
            storage_type = "local file save" if self.is_local else "S3 upload"
            raise ValueError(f"{storage_type} failed for seq {seq_idx}: {response['error']}")

        if self.is_local:
            logger.info(f"File saved locally: {response.get('path', file_name)}")
        else:
            logger.info(f"Upload complete: {s3_key}")

        return response, s3_key

    def _handle_post_save(self, response: dict, file_name: str, edi_content: str, seq_idx: int,
                          vendor: str, edi_type: str, s3_key: str | None, total_claims: int | None) -> None:
        """Register with tracker (B2BI validation flow) or upload directly to SFTP."""
        # Vendors going through B2BI validation: Reveleer 837P/837I, Cigna 834, Scripius 834, Avesis 834, HRI 834
        is_b2bi_vendor = (
            (vendor and vendor.lower() == 'reveleer' and edi_type and edi_type.upper() in ('837P', '837I'))
            or (vendor and vendor.lower() == 'cigna' and edi_type and edi_type.upper() == '834')
            or (vendor and vendor.lower() == 'scripius' and edi_type and edi_type.upper() == '834')
            or (vendor and vendor.lower() == 'avesis' and edi_type and edi_type.upper() == '834')
            or (vendor and vendor.lower() == 'hri' and edi_type and edi_type.upper() == '834')
        )
        if is_b2bi_vendor:
            self._register_with_tracker(
                file_name=file_name,
                vendor=vendor,
                edi_type=edi_type,
                s3_bucket=self.s3_bucket,
                s3_key=s3_key,
                file_size_bytes=len(edi_content.encode('utf-8')),
                total_claims=total_claims,
                batch_index=seq_idx,
            )
            response['sftp_uploaded'] = False  # Will be uploaded after B2BI validation
        elif vendor:
            try:
                sftp_success = self._upload_to_sftp(file_name, edi_content, vendor)
                response['sftp_uploaded'] = sftp_success
            except SFTPError as e:
                logger.error(f"SFTP upload failed but continuing: {e}")
                response['sftp_error'] = str(e)
                response['sftp_uploaded'] = False

    def _process_batch_records(self,
                               vendor: str,
                               edi_type: str,
                               records: list,
                               template_path: str,
                               file_code: str,
                               batch_idx: int) -> dict:
        """
        Process multiple records into a single EDI file with multiple transaction sets.
        For Scripius 834: Each member becomes its own ST/SE transaction set.
        For other vendors: Each claim becomes its own ST/SE transaction set.

        Returns:
            dict: File metadata including filename and content
        """
        logger.info(f"Processing batch {batch_idx} with {len(records)} records")

        # Handle Scripius, Cigna, and HRI 834 as special case - they come pre-formatted with multiple members per transaction
        if vendor.lower() in ('scripius', 'cigna', 'hri') and edi_type.upper() == '834':
            # For Scripius 834, extract the nested data structure
            raw_record = records[0] if records else {}
            data_section = raw_record.get('data', {})

            # Count total members across all transactions for logging
            total_members = 0
            transactions = data_section.get('transactions', [])
            for transaction in transactions:
                total_members += len(transaction.get('members', []))

            # Pass the data structure directly to template (template will flatten members into separate ST/SE pairs)
            # Force single_transaction_set to True for Scripius to ensure one transaction set per file
            context = {
                'isa_header': data_section.get('isa_header', {}),
                'gs_header': data_section.get('gs_header', {}),
                'transactions': transactions,
                'single_transaction_set': True  # Always force single transaction set for Scripius
            }

            logger.info(f"{vendor} 834: {len(transactions)} transactions with {total_members} total members (forced single transaction set)")
        # Handle Avesis 834 as special case - similar to Scripius
        elif vendor.lower() == 'avesis' and edi_type.upper() == '834':
            # For Avesis 834, extract the nested data structure
            raw_record = records[0] if records else {}
            data_section = raw_record.get('data', {})

            # Count total members across all transactions for logging
            total_members = 0
            transactions = data_section.get('transactions', [])
            for transaction in transactions:
                total_members += len(transaction.get('members', []))

            # Extract headers - only include if they exist
            isa_header = data_section.get('isa_header')
            gs_header = data_section.get('gs_header')

            # Pass the data structure directly to template (template will flatten members into separate ST/SE pairs)
            context = {
                'transactions': transactions,
                'single_transaction_set': self.single_transaction_set
            }

            if isa_header is not None:
                context['isa_header'] = isa_header
            if gs_header is not None:
                context['gs_header'] = gs_header

            logger.info(f"Avesis 834: {len(transactions)} transactions with {total_members} total members")
        else:
            # Standard batch processing for other vendors - each record becomes a transaction set
            mapped_claims = []
            for idx, record in enumerate(records, 1):
                context = self._get_mapper_context(vendor, edi_type, record, batch_idx)

                # Add transaction set control info for each claim
                if 'st' not in context:
                    context['st'] = {}
                context['st']['control_number'] = idx
                context['st']['usage'] = 'R'

                # Add BHT for each claim
                if 'bht' not in context:
                    context['bht'] = {}
                context['bht']['usage'] = 'R'

                # Add SE trailer for each claim (segment count calculated in template)
                if 'se' not in context:
                    context['se'] = {}
                context['se']['usage'] = 'R'

                mapped_claims.append(context)

            # Create batch context with header info from first claim
            first_claim = mapped_claims[0] if mapped_claims else {}

            # Build batch context for multiple transaction sets
            context = {
                # ISA/GS headers (shared across all transaction sets)
                'isa': first_claim.get('isa', {}),
                'gs': first_claim.get('gs', {}),
                'st': first_claim.get('st', {}),
                'bht': first_claim.get('bht', {}),

                # Submitter/Receiver info (shared)
                'submitter': first_claim.get('submitter', {}),
                'per_submitter': first_claim.get('per_submitter', {}),
                'receiver': first_claim.get('receiver', {}),

                # Claims array for multiple transaction sets
                'claims': mapped_claims,

                # Control segments (calculated for entire file)
                'ge': {
                    'usage': 'R',
                    'transaction_set_count': len(mapped_claims),
                    'control_number': first_claim.get('gs', {}).get('control_number', 1)
                },
                'iea': {
                    'usage': 'R',
                    'functional_group_count': 1,
                    'control_number': first_claim.get('isa', {}).get('control_number', 1)
                },
                # Add transaction set configuration
                'single_transaction_set': self.single_transaction_set
            }

        # Generate EDI content using appropriate template
        gen_start = time.time()

        # For Scripius 834, Avesis 834, Cigna 834, and HRI 834, use the configured template directly (it handles multiple ST/SE internally)
        # For other vendors, use batch template if available, otherwise use standard template
        if vendor.lower() in ('scripius', 'avesis', 'cigna', 'hri') and edi_type.upper() == '834':
            actual_template_path = template_path
        else:
            actual_template_path = self._get_template_path(vendor, edi_type, is_batch=True)

        edi_content = self.edi_service.generate_edi(
            vendor,
            edi_type,
            context,
            template_path=actual_template_path
        )

        # Apply dynamic segment counting for ALL vendors and EDI types
        edi_content = self._fix_segment_counts(edi_content)

        gen_latency = time.time() - gen_start
        logger.info(f"Batch EDI generation for batch {batch_idx} took {gen_latency:.4f} seconds.")

        # Validate schema
        if not self.validate_schema(edi_content):
            raise ValueError(f"Schema validation failed for batch {batch_idx}")
        logger.info(f"Schema validation passed for batch {batch_idx}.")

        # Build filename based on vendor
        if vendor.lower() == 'avesis' and edi_type.upper() == '834':
            # Use custom Avesis file naming format
            file_name = self._get_avesis_file_name()
        elif vendor.lower() == 'scripius' and edi_type.upper() == '834':
            # Use custom Scripius file naming format
            date_str = datetime.now().strftime("%Y%m%d")
            file_name = f"HMI_{edi_type}_{date_str}.dat"
        elif vendor.lower() == 'cigna' and edi_type.upper() == '834':
            # Use custom Cigna file naming format
            file_name = self._get_cigna_file_name()
        elif vendor.lower() == 'hri' and edi_type.upper() == '834':
            # Use HRI-approved naming convention: HealthyMississippi_834_yyyymmdd_hhmmss.txt
            file_name = self._get_hri_file_name()
        else:
            # Standard file naming: [T/P].EDPS.[file_code].Dyyyymmdd.Thhmmss.DAT
            unique_ts = self._get_unique_timestamp()
            date_str = unique_ts.strftime(_EDI_DATE_FMT)
            time_str = unique_ts.strftime(_EDI_TIME_FMT)
            file_name = f"{self.env_prefix}.EDPS.{file_code}.{date_str}.{time_str}.DAT"

        # Save file and get metadata
        # For Reveleer 837, pass total_claims so the tracker can record it
        claims_count = len(records) if not self._is_834_vendor(vendor, edi_type) else None
        file_metadata = self._save_edi_file(file_name, edi_content, batch_idx, vendor=vendor, edi_type=edi_type, total_claims=claims_count)

        # Track generated file for downstream processing
        self.generated_files.append(file_metadata)

        # Log completion with appropriate details
        if vendor.lower() in ('scripius', 'cigna', 'hri', 'avesis') and edi_type.upper() == '834':
            logger.info(f"Batch {batch_idx} processed: {total_members} members as separate ST/SE transaction sets")
        else:
            logger.info(
                f"Batch {batch_idx} processed: {len(records)} claims as {len(context.get('claims', []))} transaction sets")

        return file_metadata

    def _fix_segment_counts(self, edi_content: str) -> str:
        """
        Fix SE segment counts by counting actual segments in each transaction set.
        This works generically for all EDI types (837P, 837I, 834, etc.) and vendors.
        """
        lines = edi_content.split('~')
        fixed_lines = []
        current_st_start = None

        for i, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue  # Skip empty lines completely

            # Track start of transaction set
            if line.startswith('ST*'):
                current_st_start = len(fixed_lines)
                fixed_lines.append(line)
            elif line.startswith('SE*') and current_st_start is not None:
                # Count segments from ST to SE (inclusive)
                actual_count = len(fixed_lines) - current_st_start + 1  # +1 for SE itself

                # Extract control number from SE segment
                se_parts = line.split('*')
                if len(se_parts) >= 3:
                    control_number = se_parts[2]
                    # Replace with correct count
                    fixed_se = f"SE*{actual_count}*{control_number}"
                    fixed_lines.append(fixed_se)
                else:
                    fixed_lines.append(line)
                current_st_start = None
            else:
                fixed_lines.append(line)

        # Join with ~\n to preserve line breaks for readability
        return '~\n'.join(fixed_lines) + '~'

    def _process_record(self,
                        vendor: str,
                        edi_type: str,
                        record: dict,
                        template_path: str,
                        file_code: str,
                        seq_idx: int) -> dict:
        """
        Internal helper to map, generate, validate, and upload a single EDI record
        using a specific template and file code.

        Returns:
            dict: File metadata including filename and content
        """
        # Get mapper context
        context = self._get_mapper_context(vendor, edi_type, record, seq_idx)

        # Generate EDI content (with template override)
        gen_start = time.time()
        edi_content = self.edi_service.generate_edi(
            vendor,
            edi_type,
            context,
            template_path=template_path
        )

        # Apply dynamic segment counting for ALL vendors and EDI types
        edi_content = self._fix_segment_counts(edi_content)

        gen_latency = time.time() - gen_start
        logger.info(f"EDI generation for seq {seq_idx} took {gen_latency:.4f} seconds.")

        # Validate schema
        if not self.validate_schema(edi_content):
            raise ValueError(f"Schema validation failed for seq {seq_idx}")
        logger.info(f"Schema validation passed for seq {seq_idx}.")

        # Build filename based on vendor
        if vendor.lower() == 'avesis' and edi_type.upper() == '834':
            # Use custom Avesis file naming format
            file_name = self._get_avesis_file_name()
        else:
            # Standard file naming: [T/P].EDPS.[file_code].Dyyyymmdd.Thhmmss.DAT
            unique_ts = self._get_unique_timestamp()
            date_str = unique_ts.strftime(_EDI_DATE_FMT)
            time_str = unique_ts.strftime(_EDI_TIME_FMT)
            file_name = f"{self.env_prefix}.EDPS.{file_code}.{date_str}.{time_str}.DAT"

        # Save file and get metadata (single claim = total_claims of 1)
        file_metadata = self._save_edi_file(file_name, edi_content, seq_idx, vendor=vendor, edi_type=edi_type, total_claims=1)

        # Track generated file for downstream processing
        self.generated_files.append(file_metadata)

        return file_metadata

    def _validate_vendor_config(self, vendor: str, edi_type: str) -> tuple:
        """
        Validate and extract vendor configuration settings.

        Returns:
            tuple: (base_url, endpoint, template, file_code, path_params)
        """
        vendor_cfg = self.edi_service.vendor_config.get(vendor)
        if not vendor_cfg:
            raise ValueError(f"No configuration for vendor '{vendor}'")

        type_cfg = vendor_cfg.get("edi_types", {}).get(edi_type)
        if not type_cfg:
            raise ValueError(f"No EDI type config for vendor={vendor}, type={edi_type}")

        # Extract API and naming settings
        base_url = vendor_cfg.get("base_url")
        endpoint = type_cfg.get("endpoint")
        template = type_cfg.get("template")
        file_code = type_cfg.get("file_code")
        path_params = type_cfg.get("pathparams", {})  # Get path parameters if they exist

        if not base_url or not endpoint or not template or not file_code:
            raise ValueError(f"Incomplete config for vendor={vendor}, type={edi_type}")

        return base_url, endpoint, template, file_code, path_params

    def _build_endpoint_with_path_params(self, endpoint: str, path_params: dict) -> str:
        """
        Build endpoint URL by replacing path parameter placeholders.

        Args:
            endpoint: Base endpoint with placeholders like "scripius/{group_id}/834/generate/"
            path_params: Dict of path parameters like {"group_id": "HMH8879"}

        Returns:
            Complete endpoint with path parameters substituted
        """
        if not path_params:
            return endpoint

        # Replace path parameters in the endpoint
        formatted_endpoint = endpoint
        for param_name, param_value in path_params.items():
            placeholder = f"{{{param_name}}}"
            if placeholder in formatted_endpoint:
                formatted_endpoint = formatted_endpoint.replace(placeholder, str(param_value))

        return formatted_endpoint

    def _check_api_response_errors(self, raw: dict, page: int) -> None:
        """
        Check API response for errors and raise ValueError if found.
        """
        if not isinstance(raw, dict):
            return

        # Check for JSONResponse error format
        if 'status_code' in raw and raw.get('status_code') >= 400:
            content = raw.get('content', {})
            error_msg = content.get('error', content.get('message', 'Unknown API error'))
            logger.error(f"API error on page {page} (status {raw.get('status_code')}): {error_msg}")
            raise ValueError(f"API returned error (status {raw.get('status_code')}): {error_msg}")

        # Check for simple error key format
        elif 'error' in raw:
            error_msg = raw.get('error', 'Unknown API error')
            logger.error(f"API error on page {page}: {error_msg}")
            raise ValueError(f"API returned error: {error_msg}")

    def _process_page_data(self, raw: dict, vendor: str, edi_type: str, template: str,
                           file_code: str, seq_counter: int, executor: ThreadPoolExecutor) -> tuple:
        """
        DEPRECATED: This method is no longer used. Record accumulation and batching
        is now handled directly in generate_and_upload() method.
        
        This method remains for backward compatibility but should not be called.
        """
        raise NotImplementedError("This method has been deprecated. Use generate_and_upload() instead.")

    def _fetch_page_data(self, rest: RestClient, final_endpoint: str, request_params: dict, page: int) -> dict:
        """Fetch data from API for a specific page."""
        try:
            raw = rest.fetch_data(final_endpoint, request_params)
            logger.info(f"API response received: type={type(raw)}")
            if isinstance(raw, dict):
                logger.info(f"Response keys: {list(raw.keys())}")
            return raw
        except Exception as e:
            logger.error(f"API request failed for page {page}: {e}")
            raise

    def _log_vendor_transactions(self, vendor: str, raw: dict) -> None:
        """Log transaction information for specific vendors."""
        if vendor.lower() in ('scripius', 'avesis', 'cigna', 'hri') and 'data' in raw and 'transactions' in raw.get('data', {}):
            transactions = raw['data']['transactions']
            logger.info(
                f"{vendor} transactions type: {type(transactions)}, count: {len(transactions) if isinstance(transactions, list) else 1}")

    def _extract_records_from_response(self, raw, vendor: str, page: int) -> tuple:
        """
        Extract records from API response based on vendor format.

        Returns:
            tuple: (records, should_continue)
        """
        # Handle list response
        if isinstance(raw, list):
            records = raw
            if not records:
                logger.info(f"No records in list response on page {page}, ending pagination.")
                return records, False
            return records, True

        # Handle Scripius/Avesis/Cigna/HRI format
        if vendor.lower() in ('scripius', 'avesis', 'cigna', 'hri') and 'data' in raw and 'transactions' in raw.get('data', {}):
            transactions = raw['data']['transactions']
            if not transactions:
                logger.info(f"No transactions in {vendor} response on page {page}, ending pagination.")
                return [], False
            # Process the entire response as one record
            return [raw], True

        # Handle standard format
        records = raw.get('data', [])
        if not records:
            logger.info(f"No records in data field on page {page}, ending pagination.")
            return records, False
        return records, True

    def _log_page_records(self, vendor: str, raw: dict, records: list, page: int) -> None:
        """Log information about records found on the page."""
        if vendor.lower() in ('scripius', 'avesis', 'cigna', 'hri') and 'data' in raw and 'transactions' in raw.get('data', {}):
            logger.info(
                f"Page {page}: Found 1 complete EDI record with {len(raw['data']['transactions'])} transactions")
        else:
            logger.info(f"Page {page}: Found {len(records)} records")

    def _await_all_futures(self, all_futures: list) -> None:
        """Wait for all futures to complete and handle errors."""
        for i, future in enumerate(all_futures):
            try:
                future.result()
            except Exception as e:
                logger.error(f"Future {i + 1}/{len(all_futures)} failed: {e}")
                raise

    def generate_and_upload(self, vendor: str, edi_type: str, params: dict = None) -> list:
        """
        Fetch paginated data from the vendor API, then concurrently process each record
        against all configured templates, validate, and upload to S3.

        Returns:
            list: List of generated file metadata dictionaries
        """
        # Reset generated files list and timestamp tracker for this run
        self.generated_files = []
        self._last_used_timestamp = None

        try:
            # Validate configuration
            base_url, endpoint, template, file_code, path_params = self._validate_vendor_config(vendor, edi_type)

            # Build endpoint with path parameters if they exist
            final_endpoint = self._build_endpoint_with_path_params(endpoint, path_params)
            logger.info(f"Using endpoint: {final_endpoint}")

            rest = RestClient(base_url)
            request_params = params.copy() if params else {}
            page = request_params.get('page', 1)
            has_next = True
            seq_counter = 0

            # Accumulate records across pages for batch processing
            accumulated_records = []

            # For 834 vendors, accumulate individual members (not API response objects)
            # so that batch_size correctly refers to member count per file
            accumulated_834_members = []
            accumulated_834_headers = None  # ISA/GS level headers
            accumulated_834_transaction_header = None  # Transaction-level header (bgn, sponsor, payer, etc.)
            accumulated_834_control_number = None  # Transaction-level control number

            # Concurrent processing
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                all_futures = []

                while has_next:
                    request_params['page'] = page
                    logger.info(f"Fetching page {page} with params: {request_params}")

                    # Fetch page data
                    raw = self._fetch_page_data(rest, final_endpoint, request_params, page)

                    # Log vendor-specific transaction info
                    if isinstance(raw, dict):
                        self._log_vendor_transactions(vendor, raw)

                    # Check for API errors
                    self._check_api_response_errors(raw, page)

                    # Extract records from response
                    records, should_continue = self._extract_records_from_response(raw, vendor, page)
                    if not should_continue:
                        break

                    # Log page records
                    self._log_page_records(vendor, raw, records, page)

                    # Check pagination status before accumulating
                    if isinstance(raw, dict):
                        # Check pagination from multiple possible locations
                        pagination = raw.get('pagination', {}) or raw.get('meta', {})
                        has_next = pagination.get('hasNext', False) or pagination.get('has_next', False)
                        
                        # Also check if there are more pages based on page numbers
                        current_page = pagination.get('page', 1)
                        total_pages = pagination.get('pages', 1)
                        if current_page < total_pages:
                            has_next = True
                        
                        logger.info(f"Pagination status: page={current_page}/{total_pages}, hasNext={has_next}")

                    # Accumulate records across pages for batch processing OR single mode
                    if self.batch_size:
                        # For 834 vendors, accumulate individual members so batch_size
                        # correctly controls how many members go into each file
                        if self._is_834_vendor(vendor, edi_type):
                            for record in records:
                                data_section = record.get('data', {})
                                # Capture headers from the first record
                                if accumulated_834_headers is None:
                                    accumulated_834_headers = {
                                        'isa_header': data_section.get('isa_header'),
                                        'gs_header': data_section.get('gs_header')
                                    }
                                # Flatten all members from all transactions
                                for transaction in data_section.get('transactions', []):
                                    # Capture transaction-level header (bgn, sponsor, payer) from first transaction
                                    if accumulated_834_transaction_header is None:
                                        accumulated_834_transaction_header = transaction.get('header')
                                    if accumulated_834_control_number is None:
                                        accumulated_834_control_number = transaction.get('control_number')
                                    accumulated_834_members.extend(transaction.get('members', []))

                            logger.info(f"Accumulated {len(accumulated_834_members)} members so far (target batch size: {self.batch_size})")

                            # Process when we have enough members for a batch
                            while len(accumulated_834_members) >= self.batch_size:
                                batch_members = accumulated_834_members[:self.batch_size]
                                accumulated_834_members = accumulated_834_members[self.batch_size:]

                                # Reconstruct a record dict that _process_batch_records expects
                                batch_record = {
                                    'data': {
                                        'transactions': [{
                                            'control_number': accumulated_834_control_number,
                                            'header': accumulated_834_transaction_header,
                                            'members': batch_members
                                        }]
                                    }
                                }
                                if accumulated_834_headers:
                                    if accumulated_834_headers.get('isa_header') is not None:
                                        batch_record['data']['isa_header'] = accumulated_834_headers['isa_header']
                                    if accumulated_834_headers.get('gs_header') is not None:
                                        batch_record['data']['gs_header'] = accumulated_834_headers['gs_header']

                                seq_counter += 1
                                logger.info(f"Processing batch {seq_counter} with {len(batch_members)} members")

                                future = executor.submit(
                                    self._process_batch_records,
                                    vendor,
                                    edi_type,
                                    [batch_record],
                                    template,
                                    file_code,
                                    seq_counter
                                )
                                all_futures.append(future)

                            # If no more pages and we have remaining members, process them
                            if not has_next and len(accumulated_834_members) > 0:
                                batch_record = {
                                    'data': {
                                        'transactions': [{
                                            'control_number': accumulated_834_control_number,
                                            'header': accumulated_834_transaction_header,
                                            'members': accumulated_834_members
                                        }]
                                    }
                                }
                                if accumulated_834_headers:
                                    if accumulated_834_headers.get('isa_header') is not None:
                                        batch_record['data']['isa_header'] = accumulated_834_headers['isa_header']
                                    if accumulated_834_headers.get('gs_header') is not None:
                                        batch_record['data']['gs_header'] = accumulated_834_headers['gs_header']

                                seq_counter += 1
                                logger.info(f"Processing final batch {seq_counter} with {len(accumulated_834_members)} remaining members")

                                future = executor.submit(
                                    self._process_batch_records,
                                    vendor,
                                    edi_type,
                                    [batch_record],
                                    template,
                                    file_code,
                                    seq_counter
                                )
                                all_futures.append(future)
                                accumulated_834_members = []
                        else:
                            # Standard record-level accumulation for non-834 vendors
                            accumulated_records.extend(records)
                            logger.info(f"Accumulated {len(accumulated_records)} records so far (target batch size: {self.batch_size})")

                            # Process accumulated records when we have enough for a batch
                            while len(accumulated_records) >= self.batch_size:
                                # Extract batch of records
                                batch_records = accumulated_records[:self.batch_size]
                                accumulated_records = accumulated_records[self.batch_size:]

                                seq_counter += 1
                                logger.info(f"Processing batch {seq_counter} with {len(batch_records)} records")

                                future = executor.submit(
                                    self._process_batch_records,
                                    vendor,
                                    edi_type,
                                    batch_records,
                                    template,
                                    file_code,
                                    seq_counter
                                )
                                all_futures.append(future)

                            # If no more pages and we have remaining records, process them
                            if not has_next and len(accumulated_records) > 0:
                                seq_counter += 1
                                logger.info(f"Processing final batch {seq_counter} with {len(accumulated_records)} remaining records")

                                future = executor.submit(
                                    self._process_batch_records,
                                    vendor,
                                    edi_type,
                                    accumulated_records,
                                    template,
                                    file_code,
                                    seq_counter
                                )
                                all_futures.append(future)
                                accumulated_records = []
                    else:
                        # Single claim processing mode - process immediately
                        logger.info(f"Single mode: processing {len(records)} records individually")
                        for record in records:
                            seq_counter += 1
                            future = executor.submit(
                                self._process_record,
                                vendor,
                                edi_type,
                                record,
                                template,
                                file_code,
                                seq_counter
                            )
                            all_futures.append(future)

                    page += 1

                logger.info(f"Total futures submitted: {len(all_futures)}")

                # Await completion and catch errors
                self._await_all_futures(all_futures)

            logger.info(f"Generated {len(self.generated_files)} EDI files")
            return self.generated_files

        except Exception as e:
            logger.error(f"Failed to generate and upload EDI: {e}")
            raise

def main():
    """
    Main function to run EDI processor from command line

    Usage:
        python -m app.services.edi_processor <vendor> <edi_type> [options]

    Examples:
        # Generate Reveleer 837P files (local mode)
        python -m app.services.edi_processor reveleer 837P --page 1 --limit 10

        # Generate Reveleer 837I files (S3 mode)
        python -m app.services.edi_processor reveleer 837I --page 1

        # Generate with custom parameters
        python -m app.services.edi_processor reveleer 837P --page 1 --limit 5 --status active

        # Generate 834 files with single transaction set mode
        python -m app.services.edi_processor avesis 834 --page 1 --single-transaction-set
    """
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description='EDI File Processor - Generate and upload EDI files',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Environment Variables:
  Required:
    EDI_ENV_PREFIX     : File prefix (T for test, P for production) [default: T]
    COREAPI_BASE_URL   : Base URL for vendor API endpoints [e.g., http://127.0.0.1:3000]

  For Local Mode:
    API_ENV            : Set to 'local' for local file output
    LOCAL_OUTPUT_DIR   : Local directory path for output files [default: ./edi_output]

  For S3 Mode:
    AWS_ACCESS_KEY_ID  : AWS access key
    AWS_SECRET_ACCESS_KEY : AWS secret key
    AWS_DEFAULT_REGION : AWS region [default: us-east-1]
    S3_BUCKET     : S3 bucket name for file uploads

Examples:
  # Local mode with environment variables:
  export ENVIRONMENT=local
  export LOCAL_OUTPUT_DIR=/path/to/output
  export EDI_ENV_PREFIX=T
  python -m app.services.edi_processor reveleer 837P --page 1 --batch-size 5

  # S3 mode with environment variables:
  export AWS_ACCESS_KEY_ID=your_key
  export AWS_SECRET_ACCESS_KEY=your_secret
  export S3_BUCKET=your-bucket
  export EDI_ENV_PREFIX=P
  python -m app.services.edi_processor reveleer 837P --page 1 --batch-size 10

  # Generate 834 files with single transaction set mode:
  python -m app.services.edi_processor avesis 834 --page 1 --single-transaction-set
        """
    )

    # Positional arguments
    parser.add_argument('vendor', help='Vendor name (e.g., reveleer)')
    parser.add_argument('edi_type', help='EDI type (e.g., 837P, 837I, 834)')

    # Optional arguments
    parser.add_argument('--page', type=int, default=1, help='Starting page number (default: 1)')
    parser.add_argument('--limit', type=int, help='Records per page limit')
    parser.add_argument('--batch-size', type=int, default=3000,
                        help='Number of claims per EDI file (default: 3000 claims per file, max: 3000)')
    parser.add_argument('--single-transaction-set', action='store_true',
                        help='Generate single ST/SE transaction set for all members/claims (default: multiple ST/SE)')
    parser.add_argument('--status', help='Record status filter')
    parser.add_argument('--date_from', help='Date from filter (YYYY-MM-DD)')
    parser.add_argument('--date_to', help='Date to filter (YYYY-MM-DD)')
    parser.add_argument('--max-workers', type=int, default=5, help='Max concurrent workers (default: 5)')
    parser.add_argument('--s3-bucket', help='S3 bucket name (overrides env var)')
    parser.add_argument('--dry-run', action='store_true', help='Validate configuration without processing')
    
    args = parser.parse_args()

    try:
        # Validate environment
        env_prefix = os.getenv("EDI_ENV_PREFIX", "T")
        coreapi_base_url = os.getenv("COREAPI_BASE_URL")
        is_local = os.getenv(API_ENV, "").lower() == "local"

        # Check required environment variables
        if not coreapi_base_url:
            print("ERROR: COREAPI_BASE_URL environment variable is required")
            print("Example: export COREAPI_BASE_URL=http://127.0.0.1:3000")
            sys.exit(1)

        print("EDI Processor Configuration:")
        print(f"  Vendor: {args.vendor}")
        print(f"  EDI Type: {args.edi_type}")
        print(f"  Environment: {'Local' if is_local else 'S3'}")
        print(f"  File Prefix: {env_prefix}")
        print(f"  Core API URL: {coreapi_base_url}")
        print(f"  Max Workers: {args.max_workers}")
        print(f"  Transaction Set Mode: {'Single ST/SE' if args.single_transaction_set else 'Multiple ST/SE'}")
        if args.batch_size:
            print(f"  Batch Mode: {args.batch_size} claims per file")
        else:
            print("  Single Mode: 1 claim per file")

        if is_local:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "./edi_output")
            print(f"  Local Output: {output_dir}")
        else:
            s3_bucket = args.s3_bucket or os.getenv("S3_BUCKET")
            if not s3_bucket:
                print("ERROR: S3_BUCKET environment variable or --s3-bucket argument required for S3 mode")
                sys.exit(1)
            print(f"  S3 Bucket: {s3_bucket}")

        # Build parameters
        params = {'page': args.page}
        if args.limit:
            params['limit'] = args.limit
        if args.status:
            params['status'] = args.status
        if args.date_from:
            params['date_from'] = args.date_from
        if args.date_to:
            params['date_to'] = args.date_to

        print(f"  Parameters: {params}")
        print()

        if args.dry_run:
            print("Dry run mode - configuration validated successfully!")
            return

        # Initialize processor
        s3_bucket = args.s3_bucket or os.getenv("S3_BUCKET", "default-bucket")
        processor = EDIProcessor(
            s3_bucket=s3_bucket, 
            max_workers=args.max_workers, 
            batch_size=args.batch_size,
            single_transaction_set=args.single_transaction_set
        )

        print("Starting EDI processing...")
        start_time = time.time();

        # Process files
        processor.generate_and_upload(args.vendor, args.edi_type, params)

        total_time = time.time() - start_time
        print(f"\nEDI processing completed successfully in {total_time:.2f} seconds!")

    except KeyboardInterrupt:
        print("\nProcess interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: {e}")
        logger.error(f"EDI processing failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
