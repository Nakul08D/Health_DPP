"""
Tests for CAS daily SFTP ingestion job.
"""
import pytest
from unittest.mock import patch

from app.jobs.sftp_ingestion import (
    run_cas_daily_ingestion,
    _get_cas_config,
    VendorConfig,
    should_delete_remote_for_vendor,
)
from app.constants import (
    ENV_CAS_DELETE_REMOTE_AFTER_SUCCESS,
    CAS_BASE_PREFIX,
    CAS_DEFAULT_REMOTE_PATH,
    SECRET_NAME,
    ENV_DELETE_REMOTE_AFTER_SUCCESS,
)


class TestCasDailyIngestion:
    """Test cases for CAS daily ingestion job."""

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_cas_config')
    def test_run_cas_daily_ingestion_success(self, mock_get_config, mock_process_files):
        """Test successful CAS daily ingestion."""
        mock_config = VendorConfig(
            name="cas",
            host="cas.sftp.com",
            port=22,
            user="cas_user",
            remote_path="/Seva Rx/Accumulators/Prod",
            secret_name="cas_secret",
            s3_prefix=CAS_BASE_PREFIX
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 200,
            "body": "Transferred 3 files successfully"
        }

        result = run_cas_daily_ingestion()

        assert result["statusCode"] == 200
        assert "Transferred 3 files successfully" in result["body"]
        mock_get_config.assert_called_once()
        mock_process_files.assert_called_once_with(mock_config)

    @patch('app.jobs.sftp_ingestion._get_cas_config')
    def test_run_cas_daily_ingestion_no_config(self, mock_get_config):
        """Test CAS daily ingestion when configuration is missing."""
        mock_get_config.return_value = None

        result = run_cas_daily_ingestion()

        assert result["statusCode"] == 500
        assert "Configuration error" in result["body"]
        assert "CAS configuration not found" in result["body"]

    @patch('app.jobs.sftp_ingestion._get_cas_config')
    def test_run_cas_daily_ingestion_unexpected_exception(self, mock_get_config):
        """Test CAS daily ingestion with unexpected exception."""
        mock_get_config.side_effect = Exception("Unexpected error")

        result = run_cas_daily_ingestion()

        assert result["statusCode"] == 500
        assert "Unexpected error in CAS daily ingestion" in result["body"]
        assert "Unexpected error" in result["body"]


class TestCasConfig:
    """Test cases for CAS configuration parsing."""

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_defaults(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test CAS config defaults using vendor_sftp_config."""
        mock_get_vendor_config.return_value = {
            "secret_name": "cas-secret",
            "secret_keys": {"host": "host", "username": "username"},
            "sftp_settings": {"port": 22}
        }
        mock_get_secret.return_value = {"host": "cas.sftp.com", "username": "cas_user"}

        config = _get_cas_config()

        assert config is not None
        assert config.name == "cas"
        assert config.host == "cas.sftp.com"
        assert config.user == "cas_user"
        assert config.remote_path == CAS_DEFAULT_REMOTE_PATH
        assert config.secret_name == "cas-secret"
        assert config.s3_prefix == CAS_BASE_PREFIX

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_dev_path(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test CAS config uses dev remote directory when API_ENV=development."""
        mock_get_vendor_config.return_value = {
            "secret_name": "cas-secret",
            "secret_keys": {"host": "host", "username": "username"},
            "sftp_settings": {"port": 2222, "remote_directory": "/Seva Rx/Accumulators/Prod/"}
        }
        mock_get_secret.return_value = {"host": "cas.sftp.com", "username": "cas_user"}
        monkeypatch.setenv("API_ENV", "development")

        config = _get_cas_config()

        assert config is not None
        assert config.port == 2222
        assert config.remote_path == "/Seva Rx/Accumulators/Prod"

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_prod_path(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test CAS config uses prod remote directory when API_ENV=production."""
        mock_get_vendor_config.return_value = {
            "secret_name": "cas-secret",
            "secret_keys": {"host": "host", "username": "username"},
            "sftp_settings": {"port": 22, "remote_directory_prod": "/Seva Rx/Accumulators/Prod/"}
        }
        mock_get_secret.return_value = {"host": "cas.sftp.com", "username": "cas_user"}
        monkeypatch.setenv("API_ENV", "production")

        config = _get_cas_config()

        assert config is not None
        assert config.remote_path == "/Seva Rx/Accumulators/Prod"

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_invalid_port(self, mock_get_secret, mock_get_vendor_config):
        """Test CAS config with invalid port from vendor config."""
        mock_get_vendor_config.return_value = {
            "secret_name": "cas-secret",
            "secret_keys": {"host": "host", "username": "username"},
            "sftp_settings": {"port": "invalid_port"}
        }
        mock_get_secret.return_value = {"host": "cas.sftp.com", "username": "cas_user"}

        config = _get_cas_config()
        assert config is None


class TestCasDeletion:
    """Test CAS delete-after-success behavior."""

    def test_cas_deletion_disabled_by_default(self, monkeypatch):
        """CAS should NOT delete by default when vendor-specific flag is not set."""
        cas_config = VendorConfig(
            name="cas",
            host="cas.sftp.com",
            port=22,
            user="cas_user",
            remote_path="/Seva Rx/Accumulators/Prod",
            secret_name="cas_secret",
            s3_prefix=CAS_BASE_PREFIX
        )

        monkeypatch.delenv(ENV_CAS_DELETE_REMOTE_AFTER_SUCCESS, raising=False)
        monkeypatch.setenv(ENV_DELETE_REMOTE_AFTER_SUCCESS, "false")
        assert should_delete_remote_for_vendor(cas_config) is False

    def test_cas_deletion_respects_env(self, monkeypatch):
        """CAS delete flag should respect vendor-specific env var."""
        cas_config = VendorConfig(
            name="cas",
            host="cas.sftp.com",
            port=22,
            user="cas_user",
            remote_path="/Seva Rx/Accumulators/Prod",
            secret_name="cas_secret",
            s3_prefix=CAS_BASE_PREFIX
        )

        monkeypatch.setenv(ENV_CAS_DELETE_REMOTE_AFTER_SUCCESS, "false")
        assert should_delete_remote_for_vendor(cas_config) is False
