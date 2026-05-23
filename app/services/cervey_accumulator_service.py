"""
Cervey Accumulator Service.

This service handles the generation and delivery of accumulator files for Cervey.
"""

from typing import Optional

from app.services.base_service import BaseService
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.cervey_accumulator_generator import CerveyAccumulatorGenerator


class CerveyAccumulatorService(BaseService):
    """Service for generating and delivering Cervey accumulator files."""

    api_path = "/cervey/accumulator"
    vendor_name = "cervey"
    s3_prefix = "cervey/accumulator"
    default_remote_directory = "/ClaimsSupport/Accumulator"
    config_default_path = "app/config/cervey_accumulator_layout.json"
    generator_class = CerveyAccumulatorGenerator

    def __init__(self, config_path: Optional[str] = None):
        super().__init__(config_path=config_path)

    def _get_remote_directory(self) -> str:
        vendor_config = get_vendor_sftp_config(self.vendor_name)
        if not vendor_config:
            return self.default_remote_directory

        sftp_settings = vendor_config.get("sftp_settings", {})
        accumulator_settings = sftp_settings.get("ACCUMULATOR", {})

        if self.api_env in ['development', 'local']:
            return accumulator_settings.get("remote_directory", self.default_remote_directory)

        return accumulator_settings.get("remote_directory_prod", self.default_remote_directory)

