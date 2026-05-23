"""
Tests for REVELEER MSPCOBMA SFTP ingestion job.
"""
from unittest.mock import patch

from app.jobs.sftp_ingestion import (
    run_reveleer_mspcobma_ingestion,
    get_reveleer_mspcobma_config,
    VendorConfig,
)
from app.constants import (
    REVELEER_MSPCOBMA_BASE_PREFIX,
)


class TestReveleerMspcobmaIngestion:
    @patch("app.jobs.sftp_ingestion.process_sftp_files_for_vendor")
    @patch("app.jobs.sftp_ingestion.get_reveleer_mspcobma_config")
    def test_run_reveleer_mspcobma_ingestion_success(self, mock_get_config, mock_process):
        cfg = VendorConfig(
            name="reveleermspcobma",
            host="sftp.reveleer.com",
            port=22,
            user="qualexa",
            remote_path="/path/to/mspcobma",
            secret_name="reveleer-sftp-cred",
            s3_prefix=REVELEER_MSPCOBMA_BASE_PREFIX,
        )
        mock_get_config.return_value = cfg
        mock_process.return_value = {"statusCode": 200, "body": "Transferred files"}

        result = run_reveleer_mspcobma_ingestion()

        assert result["statusCode"] == 200
        mock_get_config.assert_called_once()
        mock_process.assert_called_once_with(cfg)

    @patch("app.jobs.sftp_ingestion.get_reveleer_mspcobma_config")
    def test_run_reveleer_mspcobma_ingestion_no_config(self, mock_get_config):
        mock_get_config.return_value = None

        result = run_reveleer_mspcobma_ingestion()

        assert result["statusCode"] == 500
        assert "Configuration error" in result["body"]


class TestReveleerMspcobmaConfig:
    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_get_reveleer_mspcobma_config_prod_path(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {
                "port": 22,
                "MSPCOBMA": {
                    "remote_directory": "/dev/path",
                    "remote_directory_prod": "/prod/path",
                },
            },
        }
        mock_get_secret.return_value = {"Host": "sftp.reveleer.com", "User": "qualexa"}
        monkeypatch.setenv("API_ENV", "production")

        cfg = get_reveleer_mspcobma_config()

        assert cfg is not None
        assert cfg.name == "reveleermspcobma"
        assert cfg.remote_path == "/prod/path"
        assert cfg.s3_prefix == REVELEER_MSPCOBMA_BASE_PREFIX

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_get_reveleer_mspcobma_config_dev_path(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {
                "port": 22,
                "MSPCOBMA": {
                    "remote_directory": "/dev/path/",
                    "remote_directory_prod": "/prod/path",
                },
            },
        }
        mock_get_secret.return_value = {"Host": "sftp.reveleer.com", "User": "qualexa"}
        monkeypatch.setenv("API_ENV", "development")

        cfg = get_reveleer_mspcobma_config()

        assert cfg is not None
        assert cfg.remote_path == "/dev/path"

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_get_reveleer_mspcobma_config_missing_mspcobma_block(self, mock_get_secret, mock_get_vendor_config):
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {"port": 22},
        }
        mock_get_secret.return_value = {"Host": "sftp.reveleer.com", "User": "qualexa"}

        cfg = get_reveleer_mspcobma_config()
        assert cfg is None
