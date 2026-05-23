from unittest.mock import patch

from app.services.cervey_accumulator_service import CerveyAccumulatorService


def test_cervey_service_defaults():
    service = CerveyAccumulatorService()
    assert service.api_path == "/cervey/accumulator"
    assert service.vendor_name == "cervey"
    assert service.s3_prefix == "cervey/accumulator"
    assert service.default_remote_directory == "/ClaimsSupport/Accumulator"
    assert service.config_default_path == "app/config/cervey_accumulator_layout.json"


def test_cervey_remote_directory_override():
    service = CerveyAccumulatorService()
    assert service._get_remote_directory() == "/ClaimsSupport/Accumulator"


@patch("app.services.cervey_accumulator_service.get_vendor_sftp_config")
def test_cervey_remote_directory_from_vendor_config(mock_get_vendor_config):
    mock_get_vendor_config.return_value = {
        "sftp_settings": {
            "ACCUMULATOR": {
                "remote_directory": "/ClaimsSupport/Accumulator-Dev",
                "remote_directory_prod": "/ClaimsSupport/Accumulator-Prod"
            }
        }
    }

    with patch.dict("os.environ", {"API_ENV": "development"}):
        service = CerveyAccumulatorService()
        assert service._get_remote_directory() == "/ClaimsSupport/Accumulator-Dev"

    with patch.dict("os.environ", {"API_ENV": "production"}):
        service = CerveyAccumulatorService()
        assert service._get_remote_directory() == "/ClaimsSupport/Accumulator-Prod"
