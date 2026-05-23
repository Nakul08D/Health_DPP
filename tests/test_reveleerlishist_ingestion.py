"""
Tests for REVELEERLISHIST SFTP ingestion job.
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
import os

from app.jobs.sftp_ingestion import (
    run_reveleerlishist_ingestion,
    get_reveleerlishist_config,
    VendorConfig,
)


class TestReveleerlishistIngestion:
    """Test cases for REVELEERLISHIST ingestion job."""

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion.get_reveleerlishist_config')
    def test_run_reveleerlishist_ingestion_success(self, mock_get_config, mock_process_files):
        """Test successful REVELEERLISHIST ingestion."""
        # Setup
        mock_config = VendorConfig(
            name="reveleerlishist",
            host="sftp.reveleerlishist.com",
            port=22,
            user="reveleer_user",
            remote_path="/reveleer/files",
            secret_name="reveleer_secret",
            s3_prefix="reveleerlishist"
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 200,
            "body": "Transferred 5 files successfully"
        }

        # Execute
        result = run_reveleerlishist_ingestion()

        # Verify
        assert result["statusCode"] == 200
        assert "Transferred 5 files successfully" in result["body"]
        mock_get_config.assert_called_once()
        mock_process_files.assert_called_once_with(mock_config)

    @patch('app.jobs.sftp_ingestion.get_reveleerlishist_config')
    def test_run_reveleerlishist_ingestion_config_error(self, mock_get_config):
        """Test REVELEERLISHIST ingestion when configuration is missing."""
        # Setup - simulate missing environment variables
        mock_get_config.side_effect = ValueError("Missing required REVELEERLISHIST environment variables: REVELEERLISHIST_SFTP_HOST")

        # Execute
        result = run_reveleerlishist_ingestion()

        # Verify
        assert result["statusCode"] == 400
        assert "REVELEERLISHIST configuration error" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion.get_reveleerlishist_config')
    def test_run_reveleerlishist_ingestion_process_failure(self, mock_get_config, mock_process_files):
        """Test REVELEERLISHIST ingestion when file processing fails."""
        # Setup
        mock_config = VendorConfig(
            name="reveleerlishist",
            host="sftp.reveleerlishist.com",
            port=22,
            user="reveleer_user",
            remote_path="/reveleer/files",
            secret_name="reveleer_secret",
            s3_prefix="reveleerlishist"
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 500,
            "body": "Transfer failed: Connection timeout"
        }

        # Execute
        result = run_reveleerlishist_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Transfer failed: Connection timeout" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion.get_reveleerlishist_config')
    def test_run_reveleerlishist_ingestion_unexpected_exception(self, mock_get_config, mock_process_files):
        """Test REVELEERLISHIST ingestion with unexpected exception."""
        # Setup
        mock_config = VendorConfig(
            name="reveleerlishist",
            host="sftp.reveleerlishist.com",
            port=22,
            user="reveleer_user",
            remote_path="/reveleer/files",
            secret_name="reveleer_secret",
            s3_prefix="reveleerlishist"
        )
        mock_get_config.return_value = mock_config
        mock_process_files.side_effect = Exception("Unexpected error")

        # Execute
        result = run_reveleerlishist_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "REVELEERLISHIST SFTP ingestion job failed" in result["body"]


class TestReveleerlishistConfig:
    """Test cases for REVELEERLISHIST configuration."""

    @patch.dict(os.environ, {
        'REVELEERLISHIST_SFTP_HOST': 'sftp.reveleerlishist.com',
        'REVELEERLISHIST_SFTP_PORT': '22',
        'REVELEERLISHIST_SFTP_USER': 'reveleer_user',
        'REVELEERLISHIST_REMOTE_PATH': '/reveleer/files',
        'REVELEERLISHIST_SECRET_NAME': 'reveleer_secret',
        'REVELEERLISHIST_BASE_PREFIX': 'reveleerlishist'
    })
    def test_get_reveleerlishist_config_success(self):
        """Test successful REVELEERLISHIST configuration retrieval."""
        config = get_reveleerlishist_config()

        assert config.name == "reveleerlishist"
        assert config.host == "sftp.reveleerlishist.com"
        assert config.port == 22
        assert config.user == "reveleer_user"
        assert config.remote_path == "/reveleer/files"
        assert config.secret_name == "reveleer_secret"
        assert config.s3_prefix == "reveleerlishist"

    @patch.dict(os.environ, {}, clear=True)
    def test_get_reveleerlishist_config_missing_host(self):
        """Test REVELEERLISHIST configuration with missing host."""
        with pytest.raises(ValueError) as exc_info:
            get_reveleerlishist_config()

        assert "Missing required REVELEERLISHIST environment variables" in str(exc_info.value)
        assert "REVELEERLISHIST_SFTP_HOST" in str(exc_info.value)




    def test_get_reveleerlishist_config_missing_user(self, monkeypatch):
        """Test REVELEERLISHIST configuration with missing user."""
        monkeypatch.setenv('REVELEERLISHIST_SFTP_HOST', 'sftp.reveleerlishist.com')
        monkeypatch.setenv('REVELEERLISHIST_SFTP_PORT', '22')
        monkeypatch.setenv('REVELEERLISHIST_REMOTE_PATH', '/reveleer/files')
        monkeypatch.delenv('REVELEERLISHIST_SFTP_USER', raising=False)

        with pytest.raises(ValueError) as exc_info:
            get_reveleerlishist_config()

        assert "Missing required REVELEERLISHIST environment variables" in str(exc_info.value)
        assert "REVELEERLISHIST_SFTP_USER" in str(exc_info.value)

    def test_get_reveleerlishist_config_missing_remote_path(self, monkeypatch):
        """Test REVELEERLISHIST configuration with missing remote path."""
        monkeypatch.setenv('REVELEERLISHIST_SFTP_HOST', 'sftp.reveleerlishist.com')
        monkeypatch.setenv('REVELEERLISHIST_SFTP_PORT', '22')
        monkeypatch.setenv('REVELEERLISHIST_SFTP_USER', 'reveleer_user')
        monkeypatch.delenv('REVELEERLISHIST_REMOTE_PATH', raising=False)

        with pytest.raises(ValueError) as exc_info:
            get_reveleerlishist_config()

        assert "Missing required REVELEERLISHIST environment variables" in str(exc_info.value)
        assert "REVELEERLISHIST_REMOTE_PATH" in str(exc_info.value)

    @patch.dict(os.environ, {
        'REVELEERLISHIST_SFTP_HOST': 'sftp.reveleerlishist.com',
        'REVELEERLISHIST_SFTP_USER': 'reveleer_user',
        'REVELEERLISHIST_REMOTE_PATH': '/reveleer/files/'
    })
    def test_get_reveleerlishist_config_default_port(self):
        """Test REVELEERLISHIST configuration uses default port when not specified."""
        config = get_reveleerlishist_config()

        assert config.port == 22  # Default port

    @patch.dict(os.environ, {
        'REVELEERLISHIST_SFTP_HOST': 'sftp.reveleerlishist.com',
        'REVELEERLISHIST_SFTP_USER': 'reveleer_user',
        'REVELEERLISHIST_REMOTE_PATH': '/reveleer/files/'
    }, clear=False)
    def test_get_reveleerlishist_config_default_prefix(self):
        """Test REVELEERLISHIST configuration uses default S3 prefix when not specified."""
        # Ensure REVELEERLISHIST_BASE_PREFIX is not set
        if 'REVELEERLISHIST_BASE_PREFIX' in os.environ:
            del os.environ['REVELEERLISHIST_BASE_PREFIX']

        config = get_reveleerlishist_config()

        # The default value from the code is "reveleerlishist"
        assert config.s3_prefix == "reveleerlishist"  # Default prefix

    @patch.dict(os.environ, {
        'REVELEERLISHIST_SFTP_HOST': 'sftp.reveleerlishist.com',
        'REVELEERLISHIST_SFTP_USER': 'reveleer_user',
        'REVELEERLISHIST_REMOTE_PATH': '/reveleer/files/',
        'REVELEERLISHIST_BASE_PREFIX': 'custom-reveleer-prefix'
    })
    def test_get_reveleerlishist_config_custom_prefix(self):
        """Test REVELEERLISHIST configuration with custom S3 prefix."""
        config = get_reveleerlishist_config()

        assert config.s3_prefix == "custom-reveleer-prefix"

    @patch.dict(os.environ, {
        'REVELEERLISHIST_SFTP_HOST': 'sftp.reveleerlishist.com',
        'REVELEERLISHIST_SFTP_USER': 'reveleer_user',
        'REVELEERLISHIST_REMOTE_PATH': '/reveleer/files/',
        'REVELEERLISHIST_SFTP_PORT': '2222'
    })
    def test_get_reveleerlishist_config_custom_port(self):
        """Test REVELEERLISHIST configuration with custom port."""
        config = get_reveleerlishist_config()

        assert config.port == 2222

    @patch.dict(os.environ, {
        'REVELEERLISHIST_SFTP_HOST': 'sftp.reveleerlishist.com',
        'REVELEERLISHIST_SFTP_USER': 'reveleer_user',
        'REVELEERLISHIST_REMOTE_PATH': '/reveleer/files/'
    })
    def test_get_reveleerlishist_config_strips_trailing_slash(self):
        """Test that remote path trailing slash is removed."""
        config = get_reveleerlishist_config()

        assert config.remote_path == "/reveleer/files"
        assert not config.remote_path.endswith('/')
