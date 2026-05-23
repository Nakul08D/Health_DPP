"""
Tests for Cervey Paid Claims SFTP ingestion job.
"""
import pytest
from unittest.mock import patch

from app.jobs.sftp_ingestion import (
    run_cervey_paidclaims_ingestion,
    _get_cervey_paidclaims_config,
    VendorConfig,
    should_delete_remote_for_vendor,
)


class TestCerveyPaidClaimsIngestion:
    """Test cases for Cervey Paid Claims ingestion job."""

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_cervey_paidclaims_config')
    def test_run_cervey_paidclaims_ingestion_success(self, mock_get_config, mock_process_files):
        """Test successful Cervey Paid Claims ingestion."""
        # Setup
        mock_config = VendorConfig(
            name="cervey_paidclaims",
            host="cervey.sftp.com",
            port=22,
            user="qualexahealthcare",
            remote_path="/ClaimsSupport/PaidClaims",
            secret_name="cervey-sftp-cred",
            s3_prefix="cervey-rxpaidclaims-dailyjob"
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 200,
            "body": "Transferred 5 files successfully"
        }

        # Execute
        result = run_cervey_paidclaims_ingestion()

        # Verify
        assert result["statusCode"] == 200
        assert "Transferred 5 files successfully" in result["body"]
        mock_get_config.assert_called_once()
        mock_process_files.assert_called_once_with(mock_config)

    @patch('app.jobs.sftp_ingestion._get_cervey_paidclaims_config')
    def test_run_cervey_paidclaims_ingestion_no_config(self, mock_get_config):
        """Test Cervey Paid Claims ingestion when configuration is missing."""
        # Setup
        mock_get_config.return_value = None

        # Execute
        result = run_cervey_paidclaims_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Configuration error" in result["body"]
        assert "Cervey Paid Claims configuration not found" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_cervey_paidclaims_config')
    def test_run_cervey_paidclaims_ingestion_process_failure(self, mock_get_config, mock_process_files):
        """Test Cervey Paid Claims ingestion when file processing fails."""
        # Setup
        mock_config = VendorConfig(
            name="cervey_paidclaims",
            host="cervey.sftp.com",
            port=22,
            user="qualexahealthcare",
            remote_path="/ClaimsSupport/PaidClaims",
            secret_name="cervey-sftp-cred",
            s3_prefix="cervey-rxpaidclaims-dailyjob"
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 500,
            "body": "Transfer failed: Connection timeout"
        }

        # Execute
        result = run_cervey_paidclaims_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Transfer failed: Connection timeout" in result["body"]

    @patch('app.jobs.sftp_ingestion.process_sftp_files_for_vendor')
    @patch('app.jobs.sftp_ingestion._get_cervey_paidclaims_config')
    def test_run_cervey_paidclaims_ingestion_unexpected_exception(self, mock_get_config, mock_process_files):
        """Test Cervey Paid Claims ingestion with unexpected exception."""
        # Setup
        mock_config = VendorConfig(
            name="cervey_paidclaims",
            host="cervey.sftp.com",
            port=22,
            user="qualexahealthcare",
            remote_path="/ClaimsSupport/PaidClaims",
            secret_name="cervey-sftp-cred",
            s3_prefix="cervey-rxpaidclaims-dailyjob"
        )
        mock_get_config.return_value = mock_config
        mock_process_files.side_effect = Exception("Unexpected error")

        # Execute
        result = run_cervey_paidclaims_ingestion()

        # Verify
        assert result["statusCode"] == 500
        assert "Unexpected error" in result["body"]


class TestCerveyPaidClaimsConfig:
    """Test cases for Cervey Paid Claims configuration parsing."""

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_success_development(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test getting Cervey Paid Claims config successfully in development environment."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {
                "host": "host",
                "username": "user"
            },
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {
                    "remote_directory": "/ClaimsSupport/PaidClaims",
                    "remote_directory_prod": "/ClaimsSupport/PaidClaims",
                    "s3_prefix": "cervey-rxpaidclaims-dailyjob"
                }
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is not None
        assert config.name == "cervey_paidclaims"
        assert config.host == "cervey.sftp.com"
        assert config.port == 22
        assert config.user == "qualexahealthcare"
        assert config.remote_path == "/ClaimsSupport/PaidClaims"
        assert config.s3_prefix == "cervey-rxpaidclaims-dailyjob"

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_success_production(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test getting Cervey Paid Claims config successfully in production environment."""
        # Setup
        monkeypatch.setenv('API_ENV', 'production')

        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {
                "host": "host",
                "username": "user"
            },
            "sftp_settings": {
                "port": "2222",
                "PAIDCLAIMS": {
                    "remote_directory": "/ClaimsSupport/PaidClaims/Dev",
                    "remote_directory_prod": "/ClaimsSupport/PaidClaims/Prod",
                    "s3_prefix": "cervey-rxpaidclaims-dailyjob"
                }
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is not None
        assert config.remote_path == "/ClaimsSupport/PaidClaims/Prod"  # Should use prod path
        assert config.port == 2222

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    def test_get_cervey_paidclaims_config_no_vendor_config(self, mock_get_vendor_config):
        """Test Cervey Paid Claims config when vendor config is not found."""
        # Setup
        mock_get_vendor_config.return_value = None

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_secret_retrieval_failure(self, mock_get_secret, mock_get_vendor_config):
        """Test Cervey Paid Claims config when secret retrieval fails."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {"remote_directory": "/ClaimsSupport/PaidClaims"}
            }
        }

        mock_get_secret.return_value = {"error": "Secret not found"}

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_incomplete_secrets(self, mock_get_secret, mock_get_vendor_config):
        """Test Cervey Paid Claims config when secrets are incomplete."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {"remote_directory": "/ClaimsSupport/PaidClaims"}
            }
        }

        # Missing username in secrets
        mock_get_secret.return_value = {
            "host": "cervey.sftp.com"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_strips_trailing_slash(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test that Cervey Paid Claims config strips trailing slash from remote path."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {
                    "remote_directory": "/ClaimsSupport/PaidClaims/",
                    "remote_directory_prod": "/ClaimsSupport/PaidClaims/Prod/",
                    "s3_prefix": "cervey-rxpaidclaims-dailyjob"
                }
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is not None
        assert config.remote_path == "/ClaimsSupport/PaidClaims"
        assert not config.remote_path.endswith('/')
        assert config.secret_name == "cervey-sftp-cred"
        assert config.s3_prefix == "cervey-rxpaidclaims-dailyjob"

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_default_s3_prefix(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test Cervey Paid Claims config uses default S3 prefix when not specified."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {
                    "remote_directory": "/ClaimsSupport/PaidClaims"
                    # No s3_prefix specified
                }
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is not None
        assert config.s3_prefix == "cervey-rxpaidclaims-dailyjob"

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_value_error(self, mock_get_secret, mock_get_vendor_config):
        """Test Cervey Paid Claims config handles ValueError gracefully."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                "port": "invalid_port",
                "PAIDCLAIMS": {"remote_directory": "/ClaimsSupport/PaidClaims"}
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_default_secret_name(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test Cervey Paid Claims config uses default secret name when not specified."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            # No secret_name specified
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {"remote_directory": "/ClaimsSupport/PaidClaims"}
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is not None
        # Should use SECRET_NAME constant as default
        from app.jobs.sftp_ingestion import SECRET_NAME
        assert config.secret_name == SECRET_NAME

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_none_secrets_data(self, mock_get_secret, mock_get_vendor_config):
        """Test Cervey Paid Claims config when secrets_data is None."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {"remote_directory": "/ClaimsSupport/PaidClaims"}
            }
        }

        mock_get_secret.return_value = None

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_missing_paidclaims_settings(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test Cervey Paid Claims config when PAIDCLAIMS settings are missing."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                "port": "22"
                # No PAIDCLAIMS section
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify - should use default remote path
        assert config is not None
        assert config.remote_path == "/ClaimsSupport/PaidClaims"

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_type_error_exception(self, mock_get_secret, mock_get_vendor_config):
        """Test Cervey Paid Claims config handles TypeError exception from port conversion."""
        # Setup
        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                "port": None,  # None will cause TypeError
                "PAIDCLAIMS": {"remote_directory": "/ClaimsSupport/PaidClaims"}
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify - should catch TypeError and return None
        assert config is None

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_get_cervey_paidclaims_config_default_port(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test Cervey Paid Claims config uses default port when not specified."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {"host": "host", "username": "user"},
            "sftp_settings": {
                # No port specified
                "PAIDCLAIMS": {"remote_directory": "/ClaimsSupport/PaidClaims"}
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is not None
        assert config.port == 22  # Default port


class TestCerveyPaidClaimsDeleteBehavior:
    """Test cases for Cervey Paid Claims delete_remote_after_success behavior."""

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_delete_remote_after_success_false_from_config(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test that delete_remote_after_success=False is honored from config."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {
                "host": "host",
                "username": "user"
            },
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {
                    "remote_directory": "/ClaimsSupport/PaidClaims",
                    "remote_directory_prod": "/ClaimsSupport/PaidClaims",
                    "s3_prefix": "cervey-rxpaidclaims-dailyjob",
                    "delete_remote_after_success": False
                }
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is not None
        assert config.delete_remote_after_success is False
        assert should_delete_remote_for_vendor(config) is False

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_delete_remote_after_success_true_from_config(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test that delete_remote_after_success=True is honored from config."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')

        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {
                "host": "host",
                "username": "user"
            },
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {
                    "remote_directory": "/ClaimsSupport/PaidClaims",
                    "remote_directory_prod": "/ClaimsSupport/PaidClaims",
                    "s3_prefix": "cervey-rxpaidclaims-dailyjob",
                    "delete_remote_after_success": True
                }
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is not None
        assert config.delete_remote_after_success is True
        assert should_delete_remote_for_vendor(config) is True

    @patch('app.jobs.sftp_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.sftp_ingestion.sm.get_secret')
    def test_delete_remote_after_success_not_specified_in_config(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        """Test that when delete_remote_after_success is not in config, it falls back to env vars."""
        # Setup
        monkeypatch.setenv('API_ENV', 'development')
        monkeypatch.setenv('CERVEY_PAIDCLAIMS_DELETE_REMOTE_AFTER_SUCCESS', 'true')

        mock_get_vendor_config.return_value = {
            "secret_name": "cervey-sftp-cred",
            "secret_keys": {
                "host": "host",
                "username": "user"
            },
            "sftp_settings": {
                "port": "22",
                "PAIDCLAIMS": {
                    "remote_directory": "/ClaimsSupport/PaidClaims",
                    "remote_directory_prod": "/ClaimsSupport/PaidClaims",
                    "s3_prefix": "cervey-rxpaidclaims-dailyjob"
                    # No delete_remote_after_success specified
                }
            }
        }

        mock_get_secret.return_value = {
            "host": "cervey.sftp.com",
            "user": "qualexahealthcare"
        }

        # Execute
        config = _get_cervey_paidclaims_config()

        # Verify
        assert config is not None
        assert config.delete_remote_after_success is None
        # Should fall back to environment variable
        assert should_delete_remote_for_vendor(config) is True

    def test_delete_remote_config_overrides_env_var(self, monkeypatch):
        """Test that config value takes priority over environment variable."""
        # Setup - env var says True, but config says False
        monkeypatch.setenv('CERVEY_PAIDCLAIMS_DELETE_REMOTE_AFTER_SUCCESS', 'true')
        monkeypatch.setenv('DELETE_REMOTE_AFTER_SUCCESS', 'true')

        config = VendorConfig(
            name="cervey_paidclaims",
            host="cervey.sftp.com",
            port=22,
            user="qualexahealthcare",
            remote_path="/ClaimsSupport/PaidClaims",
            secret_name="cervey-sftp-cred",
            s3_prefix="cervey-rxpaidclaims-dailyjob",
            delete_remote_after_success=False  # Config explicitly says False
        )

        # Verify - config value should override env var
        assert should_delete_remote_for_vendor(config) is False

