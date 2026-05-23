"""
Avesis EDI 834 export orchestration module.
Handles coordinating Avesis EDI file generation and SFTP upload.
"""
import os
from datetime import datetime
from typing import Dict, Any, Optional

from app.services.edi_processor import EDIProcessor
from app.utils.sftp_util import SFTPError, create_sftp_client_from_vendor_config
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.config.vendor_sftp_config import get_vendor_sftp_config, get_supported_vendors
from app.constants import API_ENV, PROD_API_ENV
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class AvesisEDIExporter:
    """Orchestrates Avesis EDI 834 file export and SFTP upload."""

    def __init__(self, s3_bucket: Optional[str] = None, max_workers: int = 5, batch_size: int = None):
        """
        Initialize Avesis EDI exporter.
        
        Args:
            s3_bucket: S3 bucket name for file storage
            max_workers: Maximum concurrent workers for processing
            batch_size: Number of records per EDI file (None = all in one file)
        """
        # Get S3 bucket from environment if not provided
        if s3_bucket is None:
            s3_bucket = os.getenv('S3_BUCKET', 'avesis-edi-dev')
        
        # Initialize EDI processor
        self.edi_processor = EDIProcessor(
            s3_bucket=s3_bucket,
            max_workers=max_workers,
            batch_size=batch_size
        )
        
        # Environment configuration
        self.environment = os.getenv(API_ENV, 'local').lower()
        
        # Initialize secrets manager for SFTP configurations
        self.secrets_manager = SecretsManagerUtils()
        
        # Vendor configuration
        self.vendor_name = 'avesis'
        
        logger.info(f"Avesis EDI Exporter initialized - Environment: {self.environment}")

    def export_edi_files(self,
                        params: Optional[Dict[str, Any]] = None,
                        upload_to_sftp: bool = True) -> Dict[str, Any]:
        """
        Export Avesis EDI 834 files and optionally upload to SFTP.

        Args:
            params: Query parameters for API (page, limit, etc.)
            upload_to_sftp: Whether to upload generated files to SFTP

        Returns:
            Export result dictionary
        """
        result = {
            'success': False,
            'vendor_name': self.vendor_name,
            'edi_type': '834',
            'files_generated': [],
            'sftp_uploaded': False,
            'sftp_files': [],
            'errors': [],
            'warnings': [],
            'export_timestamp': datetime.now()
        }

        try:
            # Validate vendor SFTP configuration if upload is requested
            vendor_config = None
            if upload_to_sftp:
                vendor_config = self._validate_vendor_config(result)
                if not vendor_config:
                    return result

            logger.info("Starting Avesis EDI 834 export...")

            # Generate EDI files using EDI processor
            try:
                generated_files_metadata = self.edi_processor.generate_and_upload(
                    vendor='Avesis',
                    edi_type='834',
                    params=params or {}
                )

                logger.info("EDI files generated successfully")
                result['success'] = True

                # Extract file metadata for Avesis 834 files
                avesis_files_metadata = [
                    f for f in generated_files_metadata
                    if f.get('filename', '').endswith('.834') and 'MEMBER.ELIGIBILITY.EXPORT' in f.get('filename', '')
                ]

                # Store file metadata for SFTP upload
                result['files_metadata'] = avesis_files_metadata
                result['files_generated'] = [f['filename'] for f in avesis_files_metadata]
                logger.info(f"Generated {len(avesis_files_metadata)} new Avesis EDI files")

            except Exception as e:
                error_msg = f"Failed to generate EDI files: {e}"
                logger.error(error_msg)
                result['errors'].append(error_msg)
                return result

            # Upload to SFTP if requested
            if upload_to_sftp and vendor_config:
                try:
                    logger.info(f"Uploading {len(result['files_generated'])} files to SFTP...")
                    sftp_result = self._upload_files_to_sftp(vendor_config, result['files_metadata'])
                    result.update(sftp_result)
                except Exception as e:
                    error_msg = f"Error uploading to SFTP: {e}"
                    logger.error(error_msg)
                    result['errors'].append(error_msg)

            if result['success']:
                logger.info("✅ Avesis EDI export completed successfully")
                if result.get('sftp_uploaded'):
                    logger.info(f"📤 SFTP upload successful: {len(result.get('sftp_files', []))} files")

            return result

        except Exception as e:
            error_msg = f"Avesis EDI export failed: {e}"
            logger.error(error_msg, exc_info=True)
            result['errors'].append(error_msg)
            return result

    def _validate_vendor_config(self, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Validate vendor SFTP configuration.
        
        Args:
            result: Result dictionary to update with errors
            
        Returns:
            Vendor configuration dictionary or None if invalid
        """
        try:
            vendor_config = get_vendor_sftp_config(self.vendor_name)
            if not vendor_config:
                supported_vendors = get_supported_vendors()
                error_msg = f"Unsupported vendor '{self.vendor_name}'. Supported vendors: {supported_vendors}"
                logger.error(error_msg)
                result['errors'].append(error_msg)
                return None
            
            logger.info(f"Using SFTP configuration for vendor: {self.vendor_name}")
            return vendor_config
            
        except Exception as e:
            error_msg = f"Error validating vendor configuration: {e}"
            logger.error(error_msg)
            result['errors'].append(error_msg)
            return None

    def _get_remote_directory(self, vendor_config: Dict[str, Any]) -> str:
        """Get remote directory based on environment."""
        if self.environment == PROD_API_ENV:
            return vendor_config['sftp_settings'].get('remote_directory_prod', 'inbound')
        return vendor_config['sftp_settings'].get('remote_directory', 'inbound')

    def _ensure_remote_directory_exists(self, sftp_client, remote_directory: str) -> None:
        """Ensure remote directory exists on SFTP server."""
        if remote_directory != '/':
            try:
                sftp_client.create_directory(remote_directory)
            except SFTPError as e:
                logger.debug(f"Directory creation info: {e}")

    def _upload_single_file(self, sftp_client, file_meta: Dict[str, Any], remote_directory: str) -> Optional[Dict[str, Any]]:
        """
        Upload a single file to SFTP server.

        Returns:
            File metadata dict if successful, None if skipped
        """
        filename = file_meta.get('filename')
        content = file_meta.get('content')

        if not filename or not content:
            logger.warning(f"Skipping file with missing metadata: {file_meta}")
            return None

        remote_path = f"{remote_directory.rstrip('/')}/{filename}"

        # Upload file content directly from memory
        success = sftp_client.upload_file_content(content, remote_path)
        if success:
            logger.info(f"✅ Uploaded: {filename} -> {remote_path}")
            return {
                'filename': filename,
                'remote_path': remote_path,
                's3_key': file_meta.get('s3_key')
            }
        return None

    def _upload_files_to_sftp(self, vendor_config: Dict[str, Any], files_metadata: list) -> Dict[str, Any]:
        """
        Upload generated EDI files to Avesis SFTP server.

        Uploads files directly from memory (file content) without requiring local files.
        This works in both local and S3 environments.

        Args:
            vendor_config: Vendor SFTP configuration
            files_metadata: List of file metadata dicts with 'filename' and 'content' keys

        Returns:
            Dictionary with SFTP upload results
        """
        sftp_result = {
            'sftp_uploaded': False,
            'sftp_files': []
        }

        if not files_metadata:
            logger.info("No new files to upload")
            return sftp_result

        try:
            logger.info("Uploading EDI files to Avesis SFTP server...")

            # Get SFTP credentials from secrets manager
            secret_name = vendor_config['secret_name']
            secrets_data = self.secrets_manager.get_secret(secret_name)

            if 'error' in secrets_data:
                raise SFTPError(f"Failed to retrieve SFTP secrets: {secrets_data['error']}")

            # Create SFTP client
            sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)
            remote_directory = self._get_remote_directory(vendor_config)

            logger.info(f"Uploading {len(files_metadata)} newly generated files from memory")

            # Upload files
            uploaded_files = []
            with sftp_client:
                self._ensure_remote_directory_exists(sftp_client, remote_directory)

                # Upload each file from memory
                for file_meta in files_metadata:
                    try:
                        uploaded_file = self._upload_single_file(sftp_client, file_meta, remote_directory)
                        if uploaded_file:
                            uploaded_files.append(uploaded_file)
                    except Exception as e:
                        logger.error(f"❌ Failed to upload {file_meta.get('filename')}: {e}")
                        raise

            if uploaded_files:
                sftp_result['sftp_uploaded'] = True
                sftp_result['sftp_files'] = uploaded_files
                logger.info(f"Successfully uploaded {len(uploaded_files)} files to SFTP")

        except Exception as e:
            logger.error(f"SFTP upload failed: {e}", exc_info=True)
            raise SFTPError(f"SFTP upload failed: {e}")

        return sftp_result

    def health_check(self) -> bool:
        """
        Perform health check for Avesis EDI export.
        
        Returns:
            True if health check passes
        """
        try:
            logger.info("Performing Avesis EDI export health check...")
            
            # Validate vendor configuration
            result = {}
            vendor_config = self._validate_vendor_config(result)
            if not vendor_config:
                logger.error("Health check failed: Invalid Avesis vendor configuration")
                return False
            
            # Check if secrets are accessible
            secret_name = vendor_config['secret_name']
            secrets_data = self.secrets_manager.get_secret(secret_name)
            if 'error' in secrets_data:
                logger.error(f"Health check failed: Cannot access secrets: {secrets_data['error']}")
                return False
            
            logger.info("✅ Avesis EDI export health check passed")
            return True
            
        except Exception as e:
            logger.error(f"Avesis EDI export health check failed: {e}", exc_info=True)
            return False


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run Avesis EDI 834 Exporter")
    parser.add_argument('--page', type=int, default=1, help='Starting page number')
    parser.add_argument('--limit', type=int, help='Records per page limit')
    parser.add_argument('--batch-size', type=int, help='Records per EDI file')
    parser.add_argument('--s3-bucket', help='S3 bucket name')
    parser.add_argument('--no-sftp', action='store_true', help='Skip SFTP upload')
    parser.add_argument('--health-check', action='store_true', help='Run health check only')
    parser.add_argument('--date_from', help='Date from filter (YYYY-MM-DD)')
    parser.add_argument('--date_to', help='Date to filter (YYYY-MM-DD)')

    args = parser.parse_args()

    # Initialize exporter
    exporter = AvesisEDIExporter(
        s3_bucket=args.s3_bucket,
        batch_size=args.batch_size
    )

    # Run health check if requested
    if args.health_check:
        success = exporter.health_check()
        exit(0 if success else 1)

    # Build parameters
    params = {'page': args.page}
    if args.limit:
        params['limit'] = args.limit
    if args.date_from:
        params['date_from'] = args.date_from
    if args.date_to:
        params['date_to'] = args.date_to

    # Run export
    result = exporter.export_edi_files(
        params=params,
        upload_to_sftp=not args.no_sftp
    )



