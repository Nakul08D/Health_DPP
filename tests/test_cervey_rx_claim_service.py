"""
Tests for Cervey RX Claim Service.
Covers: defaults, remote directory resolution (test/prod), SFTP config lookup.
"""

import pytest
from unittest.mock import patch

from app.services.cervey_rx_claim_service import CerveyRxClaimService


def test_service_defaults():
    service = CerveyRxClaimService()
    assert service.api_path == "/cervey/rx-claims"
    assert service.vendor_name == "cervey"
    assert service.s3_prefix == "cervey/rx-claims"
    assert service.default_remote_directory == "/Seva Rx/Rx Claims/Prod"
    assert service.config_default_path == "app/config/cervey_rx_claim_layout.json"


def test_remote_directory_fallback_when_no_vendor_config():
    with patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config", return_value=None):
        service = CerveyRxClaimService()
        assert service._get_remote_directory() == "/Seva Rx/Rx Claims/Prod"


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
def test_remote_directory_dev(mock_get_config):
    mock_get_config.return_value = {
        "sftp_settings": {
            "RXCLAIMS": {
                "remote_directory": "/Seva Rx/Rx Claims/Test",
                "remote_directory_prod": "/Seva Rx/Rx Claims/Prod"
            }
        }
    }

    with patch.dict("os.environ", {"API_ENV": "local"}):
        service = CerveyRxClaimService()
        assert service._get_remote_directory() == "/Seva Rx/Rx Claims/Test"


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
def test_remote_directory_prod(mock_get_config):
    mock_get_config.return_value = {
        "sftp_settings": {
            "RXCLAIMS": {
                "remote_directory": "/Seva Rx/Rx Claims/Test",
                "remote_directory_prod": "/Seva Rx/Rx Claims/Prod"
            }
        }
    }

    with patch.dict("os.environ", {"API_ENV": "production"}):
        service = CerveyRxClaimService()
        assert service._get_remote_directory() == "/Seva Rx/Rx Claims/Prod"


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
def test_remote_directory_fallback_missing_rxclaims_key(mock_get_config):
    mock_get_config.return_value = {
        "sftp_settings": {}
    }

    service = CerveyRxClaimService()
    assert service._get_remote_directory() == "/Seva Rx/Rx Claims/Prod"


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
def test_generate_file_path_uses_output_dir(mock_get_config, tmp_path):
    mock_get_config.return_value = None
    service = CerveyRxClaimService()

    file_path, filename = service._generate_file_path(str(tmp_path))

    assert filename.startswith("RXCLAIMS_")
    assert filename.endswith(".txt")
    assert str(tmp_path) in file_path



@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
def test_generate_file_path_uses_service_date_from_api_params(mock_get_config, tmp_path):
    mock_get_config.return_value = None
    service = CerveyRxClaimService()
    service.api_params = {"service_date": "2026-04-06"}

    _, filename = service._generate_file_path(str(tmp_path))

    assert "20260406" in filename


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
def test_get_filename_date_str_with_iso_date(mock_get_config):
    mock_get_config.return_value = None
    service = CerveyRxClaimService()
    service.api_params = {"service_date": "2026-03-10"}

    assert service._get_filename_date_str() == "20260310"


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
def test_get_filename_date_str_with_yyyymmdd(mock_get_config):
    mock_get_config.return_value = None
    service = CerveyRxClaimService()
    service.api_params = {"service_date": "20260310"}

    assert service._get_filename_date_str() == "20260310"


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
def test_get_filename_date_str_fallback_to_today(mock_get_config):
    from datetime import datetime
    mock_get_config.return_value = None
    service = CerveyRxClaimService()
    service.api_params = {}

    result = service._get_filename_date_str()
    assert result == datetime.now().strftime("%Y%m%d")


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
def test_process_accumulator_file_stores_api_params(mock_get_config):
    mock_get_config.return_value = None
    service = CerveyRxClaimService()

    with patch.object(service.__class__.__bases__[0], "process_accumulator_file", return_value=True):
        service.process_accumulator_file(api_params={"service_date": "2026-04-06"}, output_dir="temp")
        assert service.api_params == {"service_date": "2026-04-06"}


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
@patch("app.services.cervey_rx_claim_service.S3Utils")
def test_generate_file_path_non_local_uses_s3_count(mock_s3_utils, mock_get_config, tmp_path):
    """In non-local mode, count is derived from S3 — not the local filesystem."""
    mock_get_config.return_value = None
    mock_s3_instance = mock_s3_utils.return_value
    mock_s3_instance.object_exists.side_effect = [True, False]  # _1 exists, _2 does not

    with patch.dict("os.environ", {"API_ENV": "development", "S3_BUCKET": "test-bucket"}):
        service = CerveyRxClaimService()
        service.api_params = {"service_date": "2026-04-06"}
        _, filename = service._generate_file_path(str(tmp_path))

    assert filename == "RXCLAIMS_20260406_2.txt"


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
@patch("app.services.cervey_rx_claim_service.S3Utils")
def test_generate_file_path_non_local_first_run_is_1(mock_s3_utils, mock_get_config, tmp_path):
    """First run of the day in non-local mode produces count=1."""
    mock_get_config.return_value = None
    mock_s3_instance = mock_s3_utils.return_value
    mock_s3_instance.object_exists.return_value = False  # nothing in S3 yet

    with patch.dict("os.environ", {"API_ENV": "development", "S3_BUCKET": "test-bucket"}):
        service = CerveyRxClaimService()
        service.api_params = {"service_date": "2026-04-06"}
        _, filename = service._generate_file_path(str(tmp_path))

    assert filename == "RXCLAIMS_20260406_1.txt"


@patch("app.services.cervey_rx_claim_service.get_vendor_sftp_config")
@patch("app.services.cervey_rx_claim_service.S3Utils")
def test_get_next_count_from_s3_no_bucket_returns_1(mock_s3_utils, mock_get_config):
    """Falls back to count=1 when S3_BUCKET is not configured."""
    mock_get_config.return_value = None

    with patch.dict("os.environ", {"API_ENV": "development"}, clear=False):
        service = CerveyRxClaimService()
        service.s3_bucket = None
        count = service._get_next_count_from_s3("20260406")

    assert count == 1
    mock_s3_utils.assert_not_called()
