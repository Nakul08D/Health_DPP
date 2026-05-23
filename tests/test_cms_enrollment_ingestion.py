"""
Comprehensive tests for CMS Enrollment daily SFTP ingestion job.
Ensures 90%+ code coverage for all functions and edge cases.
"""
import pytest
from unittest.mock import patch, MagicMock, mock_open, call
import io
import os
from paramiko.ssh_exception import SSHException

from app.jobs.cms_enrollment_ingestion import (
    run_cms_enrollment_daily_ingestion,
    get_cms_enrollment_config,
    CMSEnrollmentConfig,
    process_cms_enrollment_files,
    _transfer_cms_enrollment_file,
    _do_cms_enrollment_transfer,
    _normalize_transfer_result,
    _filter_existing_files,
    CMS_ENROLLMENT_S3_PREFIX,
    CMS_ENROLLMENT_VENDOR,
    CMS_ENROLLMENT_REMOTE_DIR_KEY,
)
from app.jobs.sftp_ingestion import VendorConfig


class TestCMSEnrollmentDailyIngestion:
    """Test cases for CMS enrollment daily ingestion main function."""

    @patch('app.jobs.cms_enrollment_ingestion.process_cms_enrollment_files')
    @patch('app.jobs.cms_enrollment_ingestion.get_cms_enrollment_config')
    def test_run_cms_enrollment_daily_ingestion_success(self, mock_get_config, mock_process_files):
        """Test successful CMS enrollment daily ingestion."""
        mock_config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/VOYAGER_MA/UAT/File_Transfer/From_CMS/Monthly Full Enrollment Data File [FEFD]",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 200,
            "body": "Transferred 5 files successfully"
        }

        result = run_cms_enrollment_daily_ingestion()

        assert result["statusCode"] == 200
        assert "Transferred 5 files successfully" in result["body"]
        mock_get_config.assert_called_once()
        mock_process_files.assert_called_once_with(mock_config)

    @patch('app.jobs.cms_enrollment_ingestion.get_cms_enrollment_config')
    def test_run_cms_enrollment_daily_ingestion_no_config(self, mock_get_config):
        """Test CMS enrollment daily ingestion when configuration is missing."""
        mock_get_config.return_value = None

        result = run_cms_enrollment_daily_ingestion()

        assert result["statusCode"] == 400
        assert "Configuration error" in result["body"]
        assert "CMS enrollment configuration not found" in result["body"]

    @patch('app.jobs.cms_enrollment_ingestion.get_cms_enrollment_config')
    def test_run_cms_enrollment_daily_ingestion_unexpected_exception(self, mock_get_config):
        """Test CMS enrollment daily ingestion with unexpected exception."""
        mock_get_config.side_effect = Exception("Unexpected database error")

        result = run_cms_enrollment_daily_ingestion()

        assert result["statusCode"] == 500
        assert "Unexpected error in CMS enrollment daily ingestion" in result["body"]
        assert "Unexpected database error" in result["body"]

    @patch('app.jobs.cms_enrollment_ingestion.process_cms_enrollment_files')
    @patch('app.jobs.cms_enrollment_ingestion.get_cms_enrollment_config')
    def test_run_cms_enrollment_daily_ingestion_failure(self, mock_get_config, mock_process_files):
        """Test CMS enrollment daily ingestion when file processing fails."""
        mock_config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/VOYAGER_MA/Prod/File_Transfer/From_CMS/Monthly Full Enrollment Data File [FEFD]",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )
        mock_get_config.return_value = mock_config
        mock_process_files.return_value = {
            "statusCode": 500,
            "body": "Failed to transfer some files"
        }

        result = run_cms_enrollment_daily_ingestion()

        assert result["statusCode"] == 500
        assert "Failed to transfer some files" in result["body"]


class TestCMSEnrollmentConfig:
    """Test cases for CMS enrollment configuration parsing."""

    @patch('app.jobs.cms_enrollment_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.cms_enrollment_ingestion.SecretsManagerUtils')
    def test_get_cms_enrollment_config_dev_environment(self, mock_sm_class, mock_get_vendor_config, monkeypatch):
        """Test CMS config uses dev remote directory when API_ENV=development."""
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {
                "port": 22,
                "ENROLLMENT": {
                    "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/From_CMS/Monthly Full Enrollment Data File [FEFD]",
                    "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Monthly Full Enrollment Data File [FEFD]"
                }
            }
        }
        mock_sm_instance = MagicMock()
        mock_sm_instance.get_secret.return_value = {
            "Host": "reveleer.sftp.com",
            "User": "reveleer_user"
        }
        mock_sm_class.return_value = mock_sm_instance
        monkeypatch.setenv("API_ENV", "development")

        config = get_cms_enrollment_config()

        assert config is not None
        assert config.name == "reveleer_enrollment"
        assert config.host == "reveleer.sftp.com"
        assert config.user == "reveleer_user"
        assert config.port == 22
        assert "/UAT/File_Transfer/From_CMS" in config.remote_path
        assert config.secret_name == "reveleer-sftp-cred"
        assert config.s3_prefix == CMS_ENROLLMENT_S3_PREFIX

    @patch('app.jobs.cms_enrollment_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.cms_enrollment_ingestion.SecretsManagerUtils')
    def test_get_cms_enrollment_config_prod_environment(self, mock_sm_class, mock_get_vendor_config, monkeypatch):
        """Test CMS config uses prod remote directory when API_ENV=production."""
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {
                "port": 22,
                "ENROLLMENT": {
                    "remote_directory": "/VOYAGER_MA/UAT/File_Transfer/From_CMS/Monthly Full Enrollment Data File [FEFD]",
                    "remote_directory_prod": "/VOYAGER_MA/Prod/File_Transfer/From_CMS/Monthly Full Enrollment Data File [FEFD]"
                }
            }
        }
        mock_sm_instance = MagicMock()
        mock_sm_instance.get_secret.return_value = {
            "Host": "reveleer.sftp.com",
            "User": "reveleer_user"
        }
        mock_sm_class.return_value = mock_sm_instance
        monkeypatch.setenv("API_ENV", "production")

        config = get_cms_enrollment_config()

        assert config is not None
        assert "/Prod/File_Transfer/From_CMS" in config.remote_path

    @patch('app.jobs.cms_enrollment_ingestion.get_vendor_sftp_config')
    def test_get_cms_enrollment_config_no_vendor_config(self, mock_get_vendor_config):
        """Test CMS config when vendor configuration is not found."""
        mock_get_vendor_config.return_value = None

        config = get_cms_enrollment_config()

        assert config is None

    @patch('app.jobs.cms_enrollment_ingestion.get_vendor_sftp_config')
    def test_get_cms_enrollment_config_exception(self, mock_get_vendor_config):
        """Test CMS config when exception occurs."""
        mock_get_vendor_config.side_effect = Exception("Config fetch error")

        config = get_cms_enrollment_config()

        assert config is None

    @patch('app.jobs.cms_enrollment_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.cms_enrollment_ingestion.SecretsManagerUtils')
    def test_cms_enrollment_config_from_vendor_config_missing_host(self, mock_sm_class, mock_get_vendor_config):
        """Test config creation fails when host is missing."""
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {
                "ENROLLMENT": {
                    "remote_directory": "/path"
                }
            }
        }
        mock_sm_instance = MagicMock()
        mock_sm_instance.get_secret.return_value = {
            "User": "reveleer_user"  # Host missing
        }
        mock_sm_class.return_value = mock_sm_instance

        config = get_cms_enrollment_config()

        assert config is None

    @patch('app.jobs.cms_enrollment_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.cms_enrollment_ingestion.SecretsManagerUtils')
    def test_cms_enrollment_config_from_vendor_config_secret_error(self, mock_sm_class, mock_get_vendor_config):
        """Test config creation fails when secret retrieval has error."""
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {
                "ENROLLMENT": {"remote_directory": "/path"}
            }
        }
        mock_sm_instance = MagicMock()
        mock_sm_instance.get_secret.return_value = {"error": "Secret not found"}
        mock_sm_class.return_value = mock_sm_instance

        config = get_cms_enrollment_config()

        assert config is None

    @patch('app.jobs.cms_enrollment_ingestion.get_vendor_sftp_config')
    @patch('app.jobs.cms_enrollment_ingestion.SecretsManagerUtils')
    def test_cms_enrollment_config_invalid_port(self, mock_sm_class, mock_get_vendor_config):
        """Test config creation fails with invalid port."""
        mock_get_vendor_config.return_value = {
            "secret_name": "reveleer-sftp-cred",
            "secret_keys": {"host": "Host", "username": "User"},
            "sftp_settings": {
                "port": "invalid_port",
                "ENROLLMENT": {"remote_directory": "/path"}
            }
        }
        mock_sm_instance = MagicMock()
        mock_sm_instance.get_secret.return_value = {
            "Host": "reveleer.sftp.com",
            "User": "reveleer_user"
        }
        mock_sm_class.return_value = mock_sm_instance

        config = get_cms_enrollment_config()

        assert config is None


class TestProcessCMSEnrollmentFiles:
    """Test cases for processing CMS enrollment files."""

    @patch('app.jobs.cms_enrollment_ingestion._transfer_cms_enrollment_file')
    @patch('app.jobs.cms_enrollment_ingestion._filter_existing_files')
    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_process_cms_enrollment_files_success(self, mock_get_client, mock_filter, mock_transfer):
        """Test successful processing of CMS enrollment files."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_sftp.listdir.return_value = ['file1.txt', 'file2.txt', 'file3.txt']
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh
        mock_filter.return_value = ['file1.txt', 'file2.txt', 'file3.txt']
        mock_transfer.side_effect = [
            ('file1.txt', {'status': 'success'}),
            ('file2.txt', {'status': 'success'}),
            ('file3.txt', {'status': 'success'})
        ]

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = process_cms_enrollment_files(config)

        assert result["statusCode"] == 200
        assert "Transferred all 3 files" in result["body"]
        mock_sftp.close.assert_called()
        mock_ssh.close.assert_called()

    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_process_cms_enrollment_files_sftp_listing_failure(self, mock_get_client):
        """Test handling of SFTP listing failure."""
        mock_get_client.side_effect = Exception("SFTP connection failed")

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = process_cms_enrollment_files(config)

        assert result["statusCode"] == 500
        assert "SFTP listing failed" in result["body"]

    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_process_cms_enrollment_files_no_files(self, mock_get_client):
        """Test processing when no files are found."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_sftp.listdir.return_value = []
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = process_cms_enrollment_files(config)

        assert result["statusCode"] == 200
        assert "No files to transfer" in result["body"]

    @patch('app.jobs.cms_enrollment_ingestion._filter_existing_files')
    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_process_cms_enrollment_files_all_filtered(self, mock_get_client, mock_filter):
        """Test processing when all files are filtered out."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_sftp.listdir.return_value = ['file1.txt', 'file2.txt']
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh
        mock_filter.return_value = []  # All files already processed

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = process_cms_enrollment_files(config)

        assert result["statusCode"] == 200
        assert "No new files to transfer" in result["body"]

    @patch('app.jobs.cms_enrollment_ingestion._transfer_cms_enrollment_file')
    @patch('app.jobs.cms_enrollment_ingestion._filter_existing_files')
    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_process_cms_enrollment_files_partial_failure(self, mock_get_client, mock_filter, mock_transfer):
        """Test processing with some files succeeding and some failing."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_sftp.listdir.return_value = ['file1.txt', 'file2.txt', 'file3.txt']
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh
        mock_filter.return_value = ['file1.txt', 'file2.txt', 'file3.txt']
        mock_transfer.side_effect = [
            ('file1.txt', {'status': 'success'}),
            ('file2.txt', False, 'SSH connection timeout'),
            ('file3.txt', {'status': 'success'})
        ]

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = process_cms_enrollment_files(config)

        assert result["statusCode"] == 500
        assert "transferred" in str(result["body"])
        assert "failed" in str(result["body"])

    @patch('app.jobs.cms_enrollment_ingestion._transfer_cms_enrollment_file')
    @patch('app.jobs.cms_enrollment_ingestion._filter_existing_files')
    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_process_cms_enrollment_files_executor_exception(self, mock_get_client, mock_filter, mock_transfer):
        """Test processing when executor future raises exception."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_sftp.listdir.return_value = ['file1.txt', 'file2.txt']
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh
        mock_filter.return_value = ['file1.txt', 'file2.txt']
        # Simulate an exception when normalizing result
        mock_transfer.side_effect = [
            ('file1.txt', {'status': 'success'}),
            RuntimeError("Unexpected error")
        ]

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = process_cms_enrollment_files(config)

        # Should handle exception and mark as failure
        assert result["statusCode"] == 500

    @patch('app.jobs.cms_enrollment_ingestion._filter_existing_files')
    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_process_cms_enrollment_files_filtering_with_exception(self, mock_get_client, mock_filter):
        """Test processing continues even when filtering raises exception."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_sftp.listdir.return_value = ['file1.txt', 'file2.txt']
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh
        mock_filter.side_effect = Exception("S3 connection timeout")

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = process_cms_enrollment_files(config)

        # Should continue processing despite filtering error
        assert result["statusCode"] == 500  # Will fail because files can't be transferred in test


class TestTransferCMSEnrollmentFile:
    """Test cases for individual file transfer logic."""

    @patch('app.jobs.cms_enrollment_ingestion._do_cms_enrollment_transfer')
    def test_transfer_cms_enrollment_file_success(self, mock_do_transfer):
        """Test successful file transfer."""
        mock_do_transfer.return_value = {"status": "success", "s3_key": "cms/enrollment/file1.txt"}

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        entry, result = _transfer_cms_enrollment_file("file1.txt", config)

        assert entry == "file1.txt"
        assert result["status"] == "success"
        mock_do_transfer.assert_called_once()

    @patch('app.jobs.cms_enrollment_ingestion._do_cms_enrollment_transfer')
    def test_transfer_cms_enrollment_file_ssh_exception_retry_success(self, mock_do_transfer):
        """Test file transfer succeeds on retry after SSH exception."""
        mock_do_transfer.side_effect = [
            SSHException("Banner timeout"),
            {"status": "success"}
        ]

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        entry, result = _transfer_cms_enrollment_file("file1.txt", config)

        assert entry == "file1.txt"
        assert result["status"] == "success"
        assert mock_do_transfer.call_count == 2

    @patch('app.jobs.cms_enrollment_ingestion._do_cms_enrollment_transfer')
    def test_transfer_cms_enrollment_file_ssh_exception_both_attempts_fail(self, mock_do_transfer):
        """Test file transfer fails after both retry attempts."""
        mock_do_transfer.side_effect = [
            SSHException("Banner timeout"),
            SSHException("Connection reset")
        ]

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        entry, ok, msg = _transfer_cms_enrollment_file("file1.txt", config)

        assert entry == "file1.txt"
        assert ok is False
        assert "Connection reset" in msg

    @patch('app.jobs.cms_enrollment_ingestion._do_cms_enrollment_transfer')
    def test_transfer_cms_enrollment_file_unexpected_exception(self, mock_do_transfer):
        """Test file transfer with unexpected exception."""
        mock_do_transfer.side_effect = Exception("Disk full")

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        entry, ok, msg = _transfer_cms_enrollment_file("file1.txt", config)

        assert entry == "file1.txt"
        assert ok is False
        assert "Disk full" in msg


class TestDoCMSEnrollmentTransfer:
    """Test cases for actual SFTP to S3 transfer."""

    @patch('app.jobs.cms_enrollment_ingestion.should_delete_remote_for_vendor')
    @patch('app.jobs.cms_enrollment_ingestion.s3_utils')
    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_do_cms_enrollment_transfer_success(self, mock_get_client, mock_s3_utils, mock_should_delete):
        """Test successful SFTP to S3 transfer."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_file = MagicMock()
        mock_file.read.return_value = b"test data"
        mock_sftp.open.return_value = mock_file
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh
        mock_s3_utils.upload_fileobj.return_value = {"status": "success"}
        mock_should_delete.return_value = False

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = _do_cms_enrollment_transfer("file1.txt", config, "cms/enrollment/file1.txt")

        assert result["status"] == "success"
        mock_sftp.open.assert_called_once()
        mock_s3_utils.upload_fileobj.assert_called_once()
        mock_file.close.assert_called()
        mock_sftp.close.assert_called()
        mock_ssh.close.assert_called()

    @patch('app.jobs.cms_enrollment_ingestion.should_delete_remote_for_vendor')
    @patch('app.jobs.cms_enrollment_ingestion.s3_utils')
    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_do_cms_enrollment_transfer_with_deletion(self, mock_get_client, mock_s3_utils, mock_should_delete):
        """Test transfer with remote file deletion enabled."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_file = MagicMock()
        mock_sftp.open.return_value = mock_file
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh
        mock_s3_utils.upload_fileobj.return_value = {"status": "success"}
        mock_should_delete.return_value = True

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = _do_cms_enrollment_transfer("file1.txt", config, "cms/enrollment/file1.txt")

        assert result["status"] == "success"
        mock_sftp.remove.assert_called_once_with("/cms/enrollment/file1.txt")

    @patch('app.jobs.cms_enrollment_ingestion.should_delete_remote_for_vendor')
    @patch('app.jobs.cms_enrollment_ingestion.s3_utils')
    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_do_cms_enrollment_transfer_deletion_failure(self, mock_get_client, mock_s3_utils, mock_should_delete):
        """Test transfer completes even if remote deletion fails."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_file = MagicMock()
        mock_sftp.open.return_value = mock_file
        mock_sftp.remove.side_effect = Exception("Permission denied")
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh
        mock_s3_utils.upload_fileobj.return_value = {"status": "success"}
        mock_should_delete.return_value = True

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = _do_cms_enrollment_transfer("file1.txt", config, "cms/enrollment/file1.txt")

        # Transfer should still succeed even if deletion fails
        assert result["status"] == "success"

    @patch('app.jobs.cms_enrollment_ingestion.s3_utils')
    @patch('app.jobs.cms_enrollment_ingestion.get_sftp_client_for_vendor')
    def test_do_cms_enrollment_transfer_s3_upload_error(self, mock_get_client, mock_s3_utils):
        """Test transfer handles S3 upload error."""
        mock_ssh = MagicMock()
        mock_sftp = MagicMock()
        mock_file = MagicMock()
        mock_sftp.open.return_value = mock_file
        mock_ssh.open_sftp.return_value = mock_sftp
        mock_get_client.return_value = mock_ssh
        mock_s3_utils.upload_fileobj.return_value = {"error": "S3 bucket not accessible"}

        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        result = _do_cms_enrollment_transfer("file1.txt", config, "cms/enrollment/file1.txt")

        assert "error" in result
        # Remote file should NOT be deleted when upload fails
        mock_sftp.remove.assert_not_called()


class TestNormalizeTransferResult:
    """Test cases for transfer result normalization."""

    def test_normalize_transfer_result_two_tuple_success(self):
        """Test normalizing 2-tuple result (success case)."""
        entry, ok, msg = _normalize_transfer_result(("file1.txt", {"status": "success"}))

        assert entry == "file1.txt"
        assert ok is True
        assert msg is None

    def test_normalize_transfer_result_three_tuple_failure(self):
        """Test normalizing 3-tuple result (failure case)."""
        entry, ok, msg = _normalize_transfer_result(("file1.txt", False, "Connection timeout"))

        assert entry == "file1.txt"
        assert ok is False
        assert msg == "Connection timeout"

    def test_normalize_transfer_result_three_tuple_success(self):
        """Test normalizing 3-tuple result (success case)."""
        entry, ok, msg = _normalize_transfer_result(("file1.txt", True, None))

        assert entry == "file1.txt"
        assert ok is True
        assert msg is None


class TestFilterExistingFiles:
    """Test cases for filtering existing files in S3."""

    @patch('app.jobs.cms_enrollment_ingestion.s3_utils')
    def test_filter_existing_files_all_new(self, mock_s3_utils):
        """Test filtering when all files are new."""
        mock_s3_utils.object_exists.return_value = False
        mock_s3_utils.bucket_name = "test-bucket"

        files = ['file1.txt', 'file2.txt', 'file3.txt']
        filtered = _filter_existing_files(files, "cms/enrollment")

        assert len(filtered) == 3
        assert filtered == files

    @patch('app.jobs.cms_enrollment_ingestion.s3_utils')
    def test_filter_existing_files_some_exist(self, mock_s3_utils):
        """Test filtering when some files already exist."""
        mock_s3_utils.object_exists.side_effect = [False, True, False]
        mock_s3_utils.bucket_name = "test-bucket"

        files = ['file1.txt', 'file2.txt', 'file3.txt']
        filtered = _filter_existing_files(files, "cms/enrollment")

        assert len(filtered) == 2
        assert 'file1.txt' in filtered
        assert 'file3.txt' in filtered
        assert 'file2.txt' not in filtered

    @patch('app.jobs.cms_enrollment_ingestion.s3_utils')
    def test_filter_existing_files_all_exist(self, mock_s3_utils):
        """Test filtering when all files already exist."""
        mock_s3_utils.object_exists.return_value = True
        mock_s3_utils.bucket_name = "test-bucket"

        files = ['file1.txt', 'file2.txt']
        filtered = _filter_existing_files(files, "cms/enrollment")

        assert len(filtered) == 0

    @patch('app.jobs.cms_enrollment_ingestion.s3_utils')
    def test_filter_existing_files_s3_not_configured(self, mock_s3_utils):
        """Test filtering when S3 is not configured."""
        mock_s3_utils.bucket_name = None

        files = ['file1.txt', 'file2.txt']
        filtered = _filter_existing_files(files, "cms/enrollment")

        # All files should be included when S3 is not configured
        assert len(filtered) == 2
        assert filtered == files

    @patch('app.jobs.cms_enrollment_ingestion.s3_utils')
    def test_filter_existing_files_s3_error(self, mock_s3_utils):
        """Test filtering includes files on S3 check error."""
        mock_s3_utils.object_exists.side_effect = Exception("S3 timeout")
        mock_s3_utils.bucket_name = "test-bucket"

        files = ['file1.txt', 'file2.txt']
        filtered = _filter_existing_files(files, "cms/enrollment")

        # All files should be included on error to avoid skipping incorrectly
        assert len(filtered) == 2
        assert filtered == files


class TestCMSEnrollmentConfigDataclass:
    """Test cases for CMSEnrollmentConfig dataclass."""

    def test_cms_enrollment_config_inherits_from_vendor_config(self):
        """Test CMSEnrollmentConfig is a subclass of VendorConfig."""
        config = CMSEnrollmentConfig(
            name="reveleer_enrollment",
            host="reveleer.sftp.com",
            port=22,
            user="reveleer_user",
            remote_path="/cms/enrollment",
            secret_name="reveleer-sftp-cred",
            s3_prefix=CMS_ENROLLMENT_S3_PREFIX
        )

        assert isinstance(config, VendorConfig)
        assert config.name == "reveleer_enrollment"
        assert config.s3_prefix == CMS_ENROLLMENT_S3_PREFIX
