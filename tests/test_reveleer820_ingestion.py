"""
Tests for REVELEER CMS 820 SFTP ingestion job.
"""
from unittest.mock import patch

from app.jobs.sftp_ingestion import (
    run_reveleer_820_ingestion,
    _get_reveleer_820_config,
    VendorConfig,
    should_delete_remote_for_vendor,
)
from app.constants import (
    REVELEER820_BASE_PREFIX,
    ENV_DELETE_REMOTE_AFTER_SUCCESS,
)


class TestReveleer820Ingestion:
    @patch("app.jobs.sftp_ingestion.process_sftp_files_for_vendor")
    @patch("app.jobs.sftp_ingestion._get_reveleer_820_config")
    def test_run_reveleer_820_ingestion_success(self, mock_get_config, mock_process):
        cfg = VendorConfig(
            name="reveleer820",
            host="sftp.reveleer.com",
            port=22,
            user="qualexa",
            remote_path="/VOYAGER_MA/Prod/File_Transfer/From_CMS/820 Format Payment Advice Data File [PLAN820D]",
            secret_name="reveleer-sftp-cred",
            s3_prefix=REVELEER820_BASE_PREFIX,
        )
        mock_get_config.return_value = cfg
        mock_process.return_value = {"statusCode": 200, "body": "Transferred files"}

        result = run_reveleer_820_ingestion()

        assert result["statusCode"] == 200
        mock_get_config.assert_called_once()
        mock_process.assert_called_once_with(cfg)

    @patch("app.jobs.sftp_ingestion._get_reveleer_820_config")
    def test_run_reveleer_820_ingestion_no_config(self, mock_get_config):
        mock_get_config.return_value = None

        result = run_reveleer_820_ingestion()

        assert result["statusCode"] == 500
        assert "Configuration error" in result["body"]


class TestReveleer820Config:
    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_get_reveleer_820_config_prod_path(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {
                "port": 22,
                "CMS_820": {
                    "remote_directory": "/dev/path",
                    "remote_directory_prod": "/prod/path",
                },
            },
        }
        mock_get_secret.return_value = {"Host": "sftp.reveleer.com", "User": "qualexa"}
        monkeypatch.setenv("API_ENV", "production")

        cfg = _get_reveleer_820_config()

        assert cfg is not None
        assert cfg.name == "reveleer820"
        assert cfg.remote_path == "/prod/path"
        assert cfg.s3_prefix == REVELEER820_BASE_PREFIX

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_get_reveleer_820_config_dev_path(self, mock_get_secret, mock_get_vendor_config, monkeypatch):
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {
                "port": 22,
                "CMS_820": {
                    "remote_directory": "/dev/path/",
                    "remote_directory_prod": "/prod/path",
                },
            },
        }
        mock_get_secret.return_value = {"Host": "sftp.reveleer.com", "User": "qualexa"}
        monkeypatch.setenv("API_ENV", "development")

        cfg = _get_reveleer_820_config()

        assert cfg is not None
        assert cfg.remote_path == "/dev/path"

    @patch("app.jobs.sftp_ingestion.get_vendor_sftp_config")
    @patch("app.jobs.sftp_ingestion.sm.get_secret")
    def test_get_reveleer_820_config_missing_cms_820_block(self, mock_get_secret, mock_get_vendor_config):
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {"port": 22},
        }
        mock_get_secret.return_value = {"Host": "sftp.reveleer.com", "User": "qualexa"}

        cfg = _get_reveleer_820_config()
        assert cfg is None


class TestReveleer820Deletion:
    def test_reveleer_820_deletion_disabled_by_default(self, monkeypatch):
        cfg = VendorConfig(
            name="reveleer820",
            host="sftp.reveleer.com",
            port=22,
            user="qualexa",
            remote_path="/prod/path",
            secret_name="reveleer-sftp-cred",
            s3_prefix=REVELEER820_BASE_PREFIX,
        )
        monkeypatch.delenv("REVELEER820_DELETE_REMOTE_AFTER_SUCCESS", raising=False)
        monkeypatch.setenv(ENV_DELETE_REMOTE_AFTER_SUCCESS, "false")
        assert should_delete_remote_for_vendor(cfg) is False

    def test_reveleer_820_deletion_respects_env(self, monkeypatch):
        cfg = VendorConfig(
            name="reveleer820",
            host="sftp.reveleer.com",
            port=22,
            user="qualexa",
            remote_path="/prod/path",
            secret_name="reveleer-sftp-cred",
            s3_prefix=REVELEER820_BASE_PREFIX,
        )
        monkeypatch.setenv("REVELEER820_DELETE_REMOTE_AFTER_SUCCESS", "false")
        assert should_delete_remote_for_vendor(cfg) is False

