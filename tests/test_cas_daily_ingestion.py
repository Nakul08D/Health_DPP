"""
Tests for CAS daily SFTP ingestion job.
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
import os

from app.jobs.sftp_ingestion import (
    run_cas_daily_ingestion,
    _get_cas_config,
    VendorConfig,
)
from app.constants import CAS_BASE_PREFIX


class TestCasDailyIngestion:
    """Test cases for CAS daily ingestion job."""

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_cas_config')
    def test_run_cas_daily_ingestion_success(self, mock_get_config, mock_process_files):
        """Test successful CAS daily ingestion."""
        # Setup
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

        # Execute
        result = run_cas_daily_ingestion()

        # Verify
        assert result["statusCode"] == 200
        assert "Transferred 3 files successfully" in result["body"]
        mock_get_config.assert_called_once()
        mock_process_files.assert_called_once_with(mock_config)

    @patch('app.jobs.sftp_ingestion._get_cas_config')
    def test_run_cas_daily_ingestion_no_config(self, mock_get_config):
        """Test CAS daily ingestion when configuration is missing."""
        # Setup
        mock_get_config.return_value = None

        # Execute
        result = run_cas_daily_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Configuration error" in result["body"]
        assert "CAS configuration not found" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_cas_config')
    def test_run_cas_daily_ingestion_process_failure(self, mock_get_config, mock_process_files):
        """Test CAS daily ingestion when file processing fails."""
        # Setup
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
            "statusCode": 500,
            "body": "Transfer failed: Connection timeout"
        }

        # Execute
        result = run_cas_daily_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Transfer failed: Connection timeout" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_cas_config')
    def test_run_cas_daily_ingestion_unexpected_exception(self, mock_get_config, mock_process_files):
        """Test CAS daily ingestion with unexpected exception."""
        # Setup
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
        mock_process_files.side_effect = Exception("Unexpected error")

        # Execute
        result = run_cas_daily_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Unexpected error" in result["body"]


class TestCasConfig:
    """Test cases for CAS configuration parsing."""

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_success_development(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test getting CAS config successfully in development environment."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {
                "host": "cas_host_key",
                "username": "cas_user_key"
            },
            "sftp_settings": {
                "port": "22",
                "remote_directory": "/dev/path",
                "remote_directory_prod": "/prod/path"
            }
        }

        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com",
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is not None
        assert config.name == "cas"
        assert config.host == "cas.sftp.com"
        assert config.port == 22
        assert config.user == "cas_user"


    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_success_production(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test getting CAS config successfully in production environment."""
        # Setup
        monkeypatch.setenv('API_ENV', 'production')

        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {
                "host": "cas_host_key",
                "username": "cas_user_key"
            },
            "sftp_settings": {
                "port": "2222",
                "remote_directory": "/dev/path",
                "remote_directory_prod": "/prod/path"
            }
        }

        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com",
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is not None
        assert config.remote_path == "/prod/path"  # Should use prod path
        assert config.port == 2222

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    def test_get_cas_config_no_vendor_config(self, mock_get_vendor_config):
        """Test CAS config when vendor config is not found."""
        # Setup
        mock_get_vendor_config.return_value = None

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_secret_retrieval_failure(self, mock_get_secret, mock_get_vendor_config):
        """Test CAS config when secret retrieval fails."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {"port": "22", "remote_directory": "/dev/path"}
        }

        mock_get_secret.return_value = {"error": "Secret not found"}

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_incomplete_secrets(self, mock_get_secret, mock_get_vendor_config):
        """Test CAS config when secrets are incomplete."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {"port": "22", "remote_directory": "/dev/path"}
        }

        # Missing username in secrets
        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_value_error(self, mock_get_secret, mock_get_vendor_config):
        """Test CAS config handles ValueError gracefully."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {"port": "invalid_port", "remote_directory": "/dev/path"}
        }

        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com",
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_strips_trailing_slash(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test that CAS config strips trailing slash from remote path."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {
                "port": "22",
                "remote_directory": "/dev/path/",
                "remote_directory_prod": "/prod/path/"
            }
        }

        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com",
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is not None
        assert config.remote_path == "/dev/path"
        assert not config.remote_path.endswith('/')

        assert config.remote_path == "/dev/path"
        assert config.secret_name == "cas_secret"
        assert config.s3_prefix == CAS_BASE_PREFIX

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_default_secret_name(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test CAS config uses default secret name when not specified."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            # No secret_name specified
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {
                "port": "22",
                "remote_directory": "/dev/path"
            }
        }

        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com",
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is not None
        # Should use SECRET_NAME constant as default
        from app.jobs.sftp_ingestion import SECRET_NAME
        assert config.secret_name == SECRET_NAME

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_none_secrets_data(self, mock_get_secret, mock_get_vendor_config):
        """Test CAS config when secrets_data is None."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {"port": "22", "remote_directory": "/dev/path"}
        }

        mock_get_secret.return_value = None

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_missing_secret_keys(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test CAS config when secret_keys are missing from vendor config."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            # No secret_keys specified
            "sftp_settings": {
                "port": "22",
                "remote_directory": "/dev/path"
            }
        }

        mock_get_secret.return_value = {
            "some_key": "some_value"
        }

        # Execute
        config = _get_cas_config()

        # Verify - should return None because host and user will be None
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_type_error_exception(self, mock_get_secret, mock_get_vendor_config):
        """Test CAS config handles TypeError exception from port conversion."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {"port": None, "remote_directory": "/dev/path"}  # None will cause TypeError
        }

        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com",
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify - should catch TypeError and return None
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_default_remote_path_dev(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test CAS config uses default remote path in development when not specified."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {
                "port": "22"
                # No remote_directory specified
            }
        }

        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com",
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is not None
        from app.constants import CAS_DEFAULT_REMOTE_PATH
        assert config.remote_path == CAS_DEFAULT_REMOTE_PATH

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_default_remote_path_prod(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test CAS config uses default remote path in production when not specified."""
        # Setup
        monkeypatch.setenv('API_ENV', 'production')

        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {
                "port": "22"
                # No remote_directory_prod specified
            }
        }

        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com",
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is not None
        from app.constants import CAS_DEFAULT_REMOTE_PATH
        assert config.remote_path == CAS_DEFAULT_REMOTE_PATH

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_missing_host_only(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test CAS config when only host is missing."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {
                "port": "22",
                "remote_directory": "/dev/path"
            }
        }

        # Missing host in secrets
        mock_get_secret.return_value = {
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cas_config_default_port(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test CAS config uses default port when not specified."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cas_secret",
            "secret_keys": {"host": "cas_host_key", "username": "cas_user_key"},
            "sftp_settings": {
                # No port specified
                "remote_directory": "/dev/path"
            }
        }

        mock_get_secret.return_value = {
            "cas_host_key": "cas.sftp.com",
            "cas_user_key": "cas_user"
        }

        # Execute
        config = _get_cas_config()

        # Verify
        assert config is not None
        assert config.port == 22  # Default port

