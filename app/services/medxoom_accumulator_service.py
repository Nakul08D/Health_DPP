"""
Medxoom Accumulator Service.

This service handles the generation and delivery of accumulator files for Medxoom.
"""

from typing import Optional

from app.services.base_service import BaseService
from app.utils.medxoom_accumulator_generator import MedxoomAccumulatorGenerator
from app.utils.logging_utils import get_logger
from app.config.vendor_sftp_config import get_vendor_sftp_config
logger = get_logger(__name__)


class MedxoomAccumulatorService(BaseService):
    """Service for generating and delivering Medxoom accumulator files."""

    api_path = "/medxoom/accumulator"
    vendor_name = "medxoom"
    s3_prefix = "medxoom/accumulator"
    default_remote_directory = "/Medxoom/accumulator"
    config_default_path = "app/config/medxoom_accumulator_layout.json"
    generator_class = MedxoomAccumulatorGenerator

    def __init__(self, config_path: Optional[str] = None):
        super().__init__(config_path=config_path)

    def upload_to_sftp(self, local_file_path: str, remote_filename: str) -> bool:
        """
        Upload the generated file to SFTP server with enhanced error handling.
        """
        try:
            if not self.sftp_client:
                self._initialize_sftp_client()

            remote_directory = self._get_remote_directory()
            
            # Get vendor configuration for remote directory
            vendor_config = get_vendor_sftp_config("medxoom")
            sftp_settings = vendor_config['sftp_settings']
            
            # Determine remote directory based on environment
            if self.api_env in ['development', 'local']:
                remote_directory = sftp_settings.get('remote_directory', '/')
            else:
                remote_directory = sftp_settings.get('remote_directory_prod', '/')
            
            # Construct full remote path
            remote_path = f"{remote_directory.rstrip('/')}/{remote_filename}"

            logger.info(f"Uploading file to SFTP: {local_file_path} -> {remote_path}")

            try:
                with self.sftp_client:
                    success = self.sftp_client.upload_file(local_file_path, remote_path)

                if success:
                    logger.info(f"Successfully uploaded file to Medxoom SFTP: {remote_path}")
                    return True

                logger.error("Medxoom SFTP upload returned False")
                return False

            except Exception as upload_error:
                error_msg = str(upload_error).lower()
                if any(keyword in error_msg for keyword in ['connection', 'timeout', '10060', 'network', 'host']):
                    logger.error(f"Medxoom SFTP connection/network error: {upload_error}")
                    logger.error("This may indicate IP whitelisting issues or network connectivity problems")
                    logger.error("Please verify:")
                    logger.error("1. Your IP address is whitelisted with Medxoom")
                    logger.error("2. Network connectivity to Medxoom's SFTP servers")
                    logger.error("3. Firewall settings allow outbound SFTP connections")
                else:
                    logger.error(f"Medxoom SFTP upload error: {upload_error}")
                raise

        except Exception as e:
            logger.error(f"Error uploading file to Medxoom SFTP: {e}")
            return False
