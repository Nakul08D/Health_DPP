"""
Cervey RX Claim Service.

Generates outbound TPA RX claim files as tab-delimited .txt files.
Fetches RX paid claims data stored in the local DB (via COREAPI) and
delivers the file to S3 and Cervey SFTP.

Schedule: Daily at 7:00 AM
"""

from pathlib import Path
from typing import Optional, Tuple
from datetime import datetime

from app.services.base_service import BaseService
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.utils.cervey_rx_claim_generator import CerveyRxClaimGenerator
from app.utils.s3util import S3Utils


class CerveyRxClaimService(BaseService):
    """Service for generating and delivering outbound TPA RX claim files."""

    api_path = "/cervey/rx-claims"
    vendor_name = "cervey"
    s3_prefix = "cervey/rx-claims"
    default_remote_directory = "/Seva Rx/Rx Claims/Prod"
    config_default_path = "app/config/cervey_rx_claim_layout.json"
    generator_class = CerveyRxClaimGenerator

    def __init__(self, config_path: Optional[str] = None):
        super().__init__(config_path=config_path)
        self.api_params = {}

    def _get_filename_date_str(self) -> str:
        api_params = getattr(self, "api_params", {}) or {}
        service_date = api_params.get("service_date")
        if service_date:
            if isinstance(service_date, str):
                if len(service_date) == 8 and service_date.isdigit():
                    return service_date
                try:
                    return datetime.fromisoformat(service_date).strftime("%Y%m%d")
                except ValueError:
                    pass
            elif isinstance(service_date, datetime):
                return service_date.strftime("%Y%m%d")
        return datetime.now().strftime("%Y%m%d")

    def _get_next_count_from_s3(self, date_str: str) -> int:
        """Determine the next available file count by checking existing S3 keys for that date."""
        if not self.s3_bucket:
            return 1
        try:
            s3_util = S3Utils(bucket_name=self.s3_bucket)
            count = 1
            while s3_util.object_exists(f"{self.s3_prefix}/RXCLAIMS_{date_str}_{count}.txt"):
                count += 1
            return count
        except Exception:
            return 1

    def _generate_file_path(self, output_dir: str) -> Tuple[str, str]:
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        date_str = self._get_filename_date_str()
        if self.api_env == "local":
            filename = self.generator.generate_filename(date_str=date_str, output_dir=output_dir)
        else:
            count = self._get_next_count_from_s3(date_str)
            filename = f"RXCLAIMS_{date_str}_{count}.txt"
        local_file_path = f"{output_dir}/{filename}"
        return local_file_path, filename

    def process_accumulator_file(self, api_params=None, output_dir: str = "temp") -> bool:
        self.api_params = api_params or {}
        return super().process_accumulator_file(api_params=api_params, output_dir=output_dir)

    def _get_remote_directory(self) -> str:
        vendor_config = get_vendor_sftp_config(self.vendor_name)
        if not vendor_config:
            return self.default_remote_directory

        sftp_settings = vendor_config.get("sftp_settings", {})
        rx_claim_settings = sftp_settings.get("RXCLAIMS", {})

        if self.api_env in ["development", "local"]:
            return rx_claim_settings.get("remote_directory", self.default_remote_directory)

        return rx_claim_settings.get("remote_directory_prod", self.default_remote_directory)
