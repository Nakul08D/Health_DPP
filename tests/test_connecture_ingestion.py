"""
Tests for CONNECTURE hourly SFTP ingestion job.
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
import os

from app.jobs.sftp_ingestion import (
    run_connecture_hourly_ingestion,
    _get_connecture_config,
    VendorConfig,
)
from app.constants import (
    ENV_CONNECTURE_SFTP_HOST,
    ENV_CONNECTURE_SFTP_PORT,
    ENV_CONNECTURE_SFTP_USER,
    ENV_CONNECTURE_REMOTE_PATH,
    ENV_CONNECTURE_SECRET_NAME,
    CONNECTURE_BASE_PREFIX,
    SECRET_NAME,
)


class TestConnectureHourlyIngestion:
    """Test cases for CONNECTURE hourly ingestion job."""

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_connecture_config')
    def test_run_connecture_hourly_ingestion_success(self, mock_get_config, mock_process_files):
        """Test successful CONNECTURE hourly ingestion."""
        # Setup
        mock_config = VendorConfig(
            name="connecture",
            host="connecture.sftp.com",
            port=22,
            user="connecture_user",
            remote_path="/connecture/files",
            secret_name="connecture_secret",
            s3_prefix=CONNECTURE_BASE_PREFIX
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 200,
            "body": "Transferred 5 files successfully"
        }

        # Execute
        result = run_connecture_hourly_ingestion()

        # Verify
        assert result["statusCode"] == 200
        assert "Transferred 5 files successfully" in result["body"]
        mock_get_config.assert_called_once()
        mock_process_files.assert_called_once_with(mock_config)

    @patch('app.jobs.sftp_ingestion._get_connecture_config')
    def test_run_connecture_hourly_ingestion_no_config(self, mock_get_config):
        """Test CONNECTURE hourly ingestion when configuration is missing."""
        # Setup
        mock_get_config.return_value = None

        # Execute
        result = run_connecture_hourly_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Configuration error" in result["body"]
        assert "CONNECTURE configuration not found" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_connecture_config')
    def test_run_connecture_hourly_ingestion_process_failure(self, mock_get_config, mock_process_files):
        """Test CONNECTURE hourly ingestion when file processing fails."""
        # Setup
        mock_config = VendorConfig(
            name="connecture",
            host="connecture.sftp.com",
            port=22,
            user="connecture_user",
            remote_path="/connecture/files",
            secret_name="connecture_secret",
            s3_prefix=CONNECTURE_BASE_PREFIX
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 500,
            "body": "Transfer failed: Connection timeout"
        }

        # Execute
        result = run_connecture_hourly_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Transfer failed: Connection timeout" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_connecture_config')
    def test_run_connecture_hourly_ingestion_unexpected_exception(self, mock_get_config, mock_process_files):
        """Test CONNECTURE hourly ingestion with unexpected exception."""
        # Setup
        mock_get_config.side_effect = Exception("Unexpected error")

        # Execute
        result = run_connecture_hourly_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Unexpected error in CONNECTURE hourly ingestion" in result["body"]
        assert "Unexpected error" in result["body"]


class TestConnectureConfig:
    """Test cases for CONNECTURE configuration parsing."""

    def test_get_connecture_config_complete(self, monkeypatch):
        """Test getting CONNECTURE config with all required environment variables."""
        # Setup
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_HOST, "connecture.sftp.com")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_PORT, "2222")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_USER, "connecture_user")
        monkeypatch.setenv(ENV_CONNECTURE_REMOTE_PATH, "/connecture/files/")
        monkeypatch.setenv(ENV_CONNECTURE_SECRET_NAME, "connecture_secret")

        # Execute
        config = _get_connecture_config()

        # Verify
        assert config is not None
        assert config.name == "connecture"
        assert config.host == "connecture.sftp.com"
        assert config.port == 2222
        assert config.user == "connecture_user"
        assert config.remote_path == "/connecture/files"  # Should strip trailing slash
        assert config.secret_name == "connecture_secret"
        assert config.s3_prefix == CONNECTURE_BASE_PREFIX

    def test_get_connecture_config_missing_host(self, monkeypatch):
        """Test getting CONNECTURE config with missing host."""
        # Setup - clear all CONNECTURE env vars first
        monkeypatch.delenv(ENV_CONNECTURE_SFTP_HOST, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_SFTP_USER, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_REMOTE_PATH, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_SECRET_NAME, raising=False)

        # Set only some vars - missing host
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_PORT, "22")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_USER, "connecture_user")
        monkeypatch.setenv(ENV_CONNECTURE_REMOTE_PATH, "/connecture/files")

        # Execute
        config = _get_connecture_config()

        # Verify
        assert config is None

    def test_get_connecture_config_missing_user(self, monkeypatch):
        """Test getting CONNECTURE config with missing user."""
        # Setup - clear all CONNECTURE env vars first
        monkeypatch.delenv(ENV_CONNECTURE_SFTP_HOST, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_SFTP_USER, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_REMOTE_PATH, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_SECRET_NAME, raising=False)

        # Set only some vars - missing user
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_HOST, "connecture.sftp.com")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_PORT, "22")
        monkeypatch.setenv(ENV_CONNECTURE_REMOTE_PATH, "/connecture/files")

        # Execute
        config = _get_connecture_config()

        # Verify
        assert config is None

    def test_get_connecture_config_missing_remote_path(self, monkeypatch):
        """Test getting CONNECTURE config with missing remote path."""
        # Setup - clear all CONNECTURE env vars first
        monkeypatch.delenv(ENV_CONNECTURE_SFTP_HOST, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_SFTP_USER, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_REMOTE_PATH, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_SECRET_NAME, raising=False)

        # Set only some vars - missing remote path
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_HOST, "connecture.sftp.com")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_PORT, "22")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_USER, "connecture_user")

        # Execute
        config = _get_connecture_config()

        # Verify
        assert config is None

    def test_get_connecture_config_default_port(self, monkeypatch):
        """Test getting CONNECTURE config with default port."""
        # Setup - no port specified
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_HOST, "connecture.sftp.com")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_USER, "connecture_user")
        monkeypatch.setenv(ENV_CONNECTURE_REMOTE_PATH, "/connecture/files")

        # Execute
        config = _get_connecture_config()

        # Verify
        assert config is not None
        assert config.port == 22  # Default port

    def test_get_connecture_config_default_secret_name(self, monkeypatch):
        """Test getting CONNECTURE config with default secret name."""
        # Setup - clear all CONNECTURE env vars first
        monkeypatch.delenv(ENV_CONNECTURE_SFTP_HOST, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_SFTP_USER, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_REMOTE_PATH, raising=False)
        monkeypatch.delenv(ENV_CONNECTURE_SECRET_NAME, raising=False)

        # Set required vars - no secret name specified
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_HOST, "connecture.sftp.com")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_USER, "connecture_user")
        monkeypatch.setenv(ENV_CONNECTURE_REMOTE_PATH, "/connecture/files")

        # Execute
        config = _get_connecture_config()

        # Verify
        assert config is not None
        assert config.secret_name == SECRET_NAME  # Default secret name

    def test_get_connecture_config_invalid_port(self, monkeypatch):
        """Test getting CONNECTURE config with invalid port."""
        # Setup - invalid port
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_HOST, "connecture.sftp.com")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_PORT, "invalid_port")
        monkeypatch.setenv(ENV_CONNECTURE_SFTP_USER, "connecture_user")
        monkeypatch.setenv(ENV_CONNECTURE_REMOTE_PATH, "/connecture/files")

        # Execute
        config = _get_connecture_config()

        # Verify
        assert config is None


class TestConnectureDeletion:
    """Test CONNECTURE file deletion logic."""

    def test_connecture_deletion_enabled(self, monkeypatch):
        """Test that CONNECTURE deletion works when enabled."""
        from app.jobs.sftp_ingestion import should_delete_remote_for_vendor, VendorConfig
        from app.constants import ENV_CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS

        # Setup CONNECTURE config
        connecture_config = VendorConfig(
            name="connecture",
            host="connecture.sftp.com",
            port=22,
            user="connecture_user",
            remote_path="/connecture/files",
            secret_name="connecture_secret",
            s3_prefix="connecture"
        )

        # Test deletion enabled
        monkeypatch.setenv(ENV_CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS, "true")
        assert should_delete_remote_for_vendor(connecture_config) is True

        # Test deletion disabled
        monkeypatch.setenv(ENV_CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS, "false")
        assert should_delete_remote_for_vendor(connecture_config) is False

    def test_connecture_deletion_fallback_to_global(self, monkeypatch):
        """Test that CONNECTURE deletion falls back to global setting."""
        from app.jobs.sftp_ingestion import should_delete_remote_for_vendor, VendorConfig
        from app.constants import ENV_CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS, ENV_DELETE_REMOTE_AFTER_SUCCESS

        # Setup CONNECTURE config
        connecture_config = VendorConfig(
            name="connecture",
            host="connecture.sftp.com",
            port=22,
            user="connecture_user",
            remote_path="/connecture/files",
            secret_name="connecture_secret",
            s3_prefix="connecture"
        )

        # Clear CONNECTURE-specific setting
        monkeypatch.delenv(ENV_CONNECTURE_DELETE_REMOTE_AFTER_SUCCESS, raising=False)

        # Test fallback to global true
        monkeypatch.setenv(ENV_DELETE_REMOTE_AFTER_SUCCESS, "true")
        assert should_delete_remote_for_vendor(connecture_config) is True

        # Test fallback to global false
        monkeypatch.setenv(ENV_DELETE_REMOTE_AFTER_SUCCESS, "false")
        assert should_delete_remote_for_vendor(connecture_config) is False
