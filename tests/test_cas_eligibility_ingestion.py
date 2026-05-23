"""
Tests for CAS_ELIGIBILITY daily SFTP ingestion job.
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
import os

from app.jobs.sftp_ingestion import (
    run_cas_eligibility_ingestion,
    get_cas_eligibility_config,
    VendorConfig,
)


class TestCasEligibilityIngestion:
    """Test cases for CAS_ELIGIBILITY daily ingestion job."""

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion.get_cas_eligibility_config')
    def test_run_cas_eligibility_ingestion_success(self, mock_get_config, mock_process_files):
        """Test successful CAS_ELIGIBILITY daily ingestion."""
        # Setup
        mock_config = VendorConfig(
            name="cas_eligibility",
            host="sftp.casbenefits.com",
            port=22,
            user="SVRXVEN",
            remote_path="/Seva Rx/Eligibility/Prod",
            secret_name="qualexa/sftp/cas-benefits/credentials",
            s3_prefix="cas-eligibility"
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 200,
            "body": "Transferred 3 files successfully"
        }

        # Execute
        result = run_cas_eligibility_ingestion()

        # Verify
        assert result["statusCode"] == 200
        assert "Transferred 3 files successfully" in result["body"]
        mock_get_config.assert_called_once()
        mock_process_files.assert_called_once_with(mock_config)

    @patch('app.jobs.sftp_ingestion.get_cas_eligibility_config')
    def test_run_cas_eligibility_ingestion_config_error(self, mock_get_config):
        """Test CAS_ELIGIBILITY ingestion when configuration is missing."""
        # Setup - simulate missing environment variables
        mock_get_config.side_effect = ValueError("Missing required CAS_ELIGIBILITY environment variables: CAS_ELIGIBILITY_SFTP_HOST")

        # Execute
        result = run_cas_eligibility_ingestion()

        # Verify
        assert result["statusCode"] == 400
        assert "CAS_ELIGIBILITY configuration error" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion.get_cas_eligibility_config')
    def test_run_cas_eligibility_ingestion_process_failure(self, mock_get_config, mock_process_files):
        """Test CAS_ELIGIBILITY ingestion when file processing fails."""
        # Setup
        mock_config = VendorConfig(
            name="cas_eligibility",
            host="sftp.casbenefits.com",
            port=22,
            user="SVRXVEN",
            remote_path="/Seva Rx/Eligibility/Prod",
            secret_name="qualexa/sftp/cas-benefits/credentials",
            s3_prefix="cas-eligibility"
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 500,
            "body": "Transfer failed: Connection timeout"
        }

        # Execute
        result = run_cas_eligibility_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Transfer failed: Connection timeout" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion.get_cas_eligibility_config')
    def test_run_cas_eligibility_ingestion_unexpected_exception(self, mock_get_config, mock_process_files):
        """Test CAS_ELIGIBILITY ingestion with unexpected exception."""
        # Setup
        mock_config = VendorConfig(
            name="cas_eligibility",
            host="sftp.casbenefits.com",
            port=22,
            user="SVRXVEN",
            remote_path="/Seva Rx/Eligibility/Prod",
            secret_name="qualexa/sftp/cas-benefits/credentials",
            s3_prefix="cas-eligibility"
        )
        mock_get_config.return_value = mock_config
        mock_process_files.side_effect = Exception("Unexpected error")

        # Execute
        result = run_cas_eligibility_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "CAS_ELIGIBILITY SFTP ingestion job failed" in result["body"]


class TestCasEligibilityConfig:
    """Test cases for CAS_ELIGIBILITY configuration."""

    @patch.dict(os.environ, {
        'CAS_ELIGIBILITY_SFTP_HOST': 'sftp.casbenefits.com',
        'CAS_ELIGIBILITY_SFTP_PORT': '22',
        'CAS_ELIGIBILITY_SFTP_USER': 'SVRXVEN',
        'CAS_ELIGIBILITY_REMOTE_PATH': '/Seva Rx/Eligibility/Prod',
        'CAS_ELIGIBILITY_SECRET_NAME': 'qualexa/sftp/cas-benefits/credentials',
        'CAS_ELIGIBILITY_BASE_PREFIX': 'cas-eligibility'
    })
    def test_get_cas_eligibility_config_success(self):
        """Test successful CAS_ELIGIBILITY configuration retrieval."""
        config = get_cas_eligibility_config()

        assert config.name == "cas_eligibility"
        assert config.host == "sftp.casbenefits.com"
        assert config.port == 22
        assert config.user == "SVRXVEN"
        assert config.remote_path == "/Seva Rx/Eligibility/Prod"
        assert config.secret_name == "qualexa/sftp/cas-benefits/credentials"
        assert config.s3_prefix == "cas-eligibility"

    @patch.dict(os.environ, {}, clear=True)
    def test_get_cas_eligibility_config_missing_host(self):
        """Test CAS_ELIGIBILITY configuration with missing host."""
        with pytest.raises(ValueError) as exc_info:
            get_cas_eligibility_config()

        assert "Missing required CAS_ELIGIBILITY environment variables" in str(exc_info.value)
        assert "CAS_ELIGIBILITY_SFTP_HOST" in str(exc_info.value)

    def test_get_cas_eligibility_config_missing_user(self, monkeypatch):
        """Test CAS_ELIGIBILITY configuration with missing user."""
        monkeypatch.setenv('CAS_ELIGIBILITY_SFTP_HOST', 'sftp.casbenefits.com')
        monkeypatch.setenv('CAS_ELIGIBILITY_SFTP_PORT', '22')
        monkeypatch.setenv('CAS_ELIGIBILITY_REMOTE_PATH', '/Seva Rx/Eligibility/Prod')
        monkeypatch.delenv('CAS_ELIGIBILITY_SFTP_USER', raising=False)

        with pytest.raises(ValueError) as exc_info:
            get_cas_eligibility_config()

        assert "Missing required CAS_ELIGIBILITY environment variables" in str(exc_info.value)
        assert "CAS_ELIGIBILITY_SFTP_USER" in str(exc_info.value)

    def test_get_cas_eligibility_config_missing_remote_path(self, monkeypatch):
        """Test CAS_ELIGIBILITY configuration with missing remote path."""
        monkeypatch.setenv('CAS_ELIGIBILITY_SFTP_HOST', 'sftp.casbenefits.com')
        monkeypatch.setenv('CAS_ELIGIBILITY_SFTP_PORT', '22')
        monkeypatch.setenv('CAS_ELIGIBILITY_SFTP_USER', 'SVRXVEN')
        monkeypatch.delenv('CAS_ELIGIBILITY_REMOTE_PATH', raising=False)

        with pytest.raises(ValueError) as exc_info:
            get_cas_eligibility_config()

        assert "Missing required CAS_ELIGIBILITY environment variables" in str(exc_info.value)
        assert "CAS_ELIGIBILITY_REMOTE_PATH" in str(exc_info.value)

    @patch.dict(os.environ, {
        'CAS_ELIGIBILITY_SFTP_HOST': 'sftp.casbenefits.com',
        'CAS_ELIGIBILITY_SFTP_USER': 'SVRXVEN',
        'CAS_ELIGIBILITY_REMOTE_PATH': '/Seva Rx/Eligibility/Prod/'
    })
    def test_get_cas_eligibility_config_default_port(self):
        """Test CAS_ELIGIBILITY configuration uses default port when not specified."""
        config = get_cas_eligibility_config()

        assert config.port == 22  # Default port

    @patch.dict(os.environ, {
        'CAS_ELIGIBILITY_SFTP_HOST': 'sftp.casbenefits.com',
        'CAS_ELIGIBILITY_SFTP_USER': 'SVRXVEN',
        'CAS_ELIGIBILITY_REMOTE_PATH': '/Seva Rx/Eligibility/Prod/'
    })
    def test_get_cas_eligibility_config_default_prefix(self):
        """Test CAS_ELIGIBILITY configuration uses default S3 prefix when not specified."""
        config = get_cas_eligibility_config()

        assert config.s3_prefix == "cas-eligibility"  # Default prefix

    @patch.dict(os.environ, {
        'CAS_ELIGIBILITY_SFTP_HOST': 'sftp.casbenefits.com',
        'CAS_ELIGIBILITY_SFTP_USER': 'SVRXVEN',
        'CAS_ELIGIBILITY_REMOTE_PATH': '/Seva Rx/Eligibility/Prod/',
        'CAS_ELIGIBILITY_BASE_PREFIX': 'custom-prefix'
    })
    def test_get_cas_eligibility_config_custom_prefix(self):
        """Test CAS_ELIGIBILITY configuration with custom S3 prefix."""
        config = get_cas_eligibility_config()

        assert config.s3_prefix == "custom-prefix"

    @patch.dict(os.environ, {
        'CAS_ELIGIBILITY_SFTP_HOST': 'sftp.casbenefits.com',
        'CAS_ELIGIBILITY_SFTP_USER': 'SVRXVEN',
        'CAS_ELIGIBILITY_REMOTE_PATH': '/Seva Rx/Eligibility/Prod/',
        'CAS_ELIGIBILITY_SFTP_PORT': '2222'
    })
    def test_get_cas_eligibility_config_custom_port(self):
        """Test CAS_ELIGIBILITY configuration with custom port."""
        config = get_cas_eligibility_config()

        assert config.port == 2222

    @patch.dict(os.environ, {
        'CAS_ELIGIBILITY_SFTP_HOST': 'sftp.casbenefits.com',
        'CAS_ELIGIBILITY_SFTP_USER': 'SVRXVEN',
        'CAS_ELIGIBILITY_REMOTE_PATH': '/Seva Rx/Eligibility/Prod/'
    })
    def test_get_cas_eligibility_config_strips_trailing_slash(self):
        """Test that remote path trailing slash is removed."""
        config = get_cas_eligibility_config()

        assert config.remote_path == "/Seva Rx/Eligibility/Prod"
        assert not config.remote_path.endswith('/')

