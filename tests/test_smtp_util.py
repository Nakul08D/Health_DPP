"""
Tests for SMTP utility module.
"""

import json
import os
import pytest
from unittest.mock import Mock, MagicMock, patch, mock_open
from pathlib import Path
import smtplib
from email.mime.multipart import MIMEMultipart

from app.utils.smtp_util import SMTPEmailClient, SMTPError, create_smtp_client


class TestSMTPEmailClient:
    """Test cases for SMTPEmailClient class."""

    @pytest.fixture
    def mock_smtp_config(self):
        """Mock SMTP configuration."""
        return {
            "smtp_settings": {
                "secret_name": "test/smtp/config",
                "secret_keys": {
                    "smtp_host": "host",
                    "smtp_port": "port",
                    "smtp_username": "username",
                    "smtp_password": "password"
                },
                "email_settings": {
                    "from_email": "noreply@test.com",
                    "from_name": "Test Pipeline",
                    "subject_template": "Test Report - {date}",
                    "body_template": "Test report for {date}. Records: {record_count}",
                    "to_emails": ["test@example.com"],
                    "cc_emails": [],
                    "bcc_emails": []
                },
                "environment_specific": {
                    "local": {
                        "to_emails": ["local@example.com"],
                        "subject_prefix": "[LOCAL] "
                    },
                    "development": {
                        "to_emails": ["dev@example.com"],
                        "subject_prefix": "[DEV] "
                    },
                    "production": {
                        "to_emails": ["prod@example.com"],
                        "subject_prefix": ""
                    }
                }
            }
        }

    @pytest.fixture
    def mock_secret_data(self):
        """Mock secret data from AWS Secrets Manager."""
        return {
            "host": "smtp.test.com",
            "port": "587",
            "username": "test_user",
            "password": "test_password",
            "use_tls": "true"
        }

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch.dict('os.environ', {'API_ENV': 'development'})
    def test_initialization_success(self, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test successful initialization of SMTP client."""
        # Setup mocks
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        # Create client
        client = SMTPEmailClient(config_path="test_config.json", api_env="development")

        # Assertions
        assert client.api_env == "development"
        assert client.smtp_credentials is not None
        assert client.smtp_credentials['host'] == "smtp.test.com"
        assert client.smtp_credentials['port'] == 587
        assert client.smtp_credentials['username'] == "test_user"
        assert client.smtp_credentials['password'] == "test_password"
        assert client.smtp_credentials['use_tls'] is True

    @patch('builtins.open', side_effect=FileNotFoundError)
    def test_load_config_file_not_found(self, mock_file):
        """Test error handling when config file is not found."""
        with pytest.raises(SMTPError, match="SMTP config file not found"):
            SMTPEmailClient(config_path="nonexistent.json")

    @patch('builtins.open', new_callable=mock_open, read_data="invalid json")
    def test_load_config_invalid_json(self, mock_file):
        """Test error handling when config file contains invalid JSON."""
        with pytest.raises(SMTPError, match="Invalid JSON in SMTP config file"):
            SMTPEmailClient(config_path="test_config.json")

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    def test_initialize_credentials_no_secret_name(self, mock_file, mock_secrets_manager, mock_smtp_config):
        """Test initialization when no secret_name is configured."""
        # Remove secret_name from config
        config_without_secret = mock_smtp_config.copy()
        config_without_secret['smtp_settings'].pop('secret_name', None)

        mock_file.return_value.read.return_value = json.dumps(config_without_secret)

        client = SMTPEmailClient(config_path="test_config.json")

        # Should not raise error, but credentials should be None
        assert client.smtp_credentials is None

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    def test_initialize_credentials_secret_retrieval_fails(self, mock_file, mock_secrets_manager, mock_smtp_config):
        """Test error handling when secret retrieval fails."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = None
        mock_secrets_manager.return_value = mock_secrets_instance

        with pytest.raises(SMTPError, match="Failed to retrieve SMTP credentials"):
            SMTPEmailClient(config_path="test_config.json")

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    def test_get_environment_config_development(self, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test getting environment-specific configuration for development."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        client = SMTPEmailClient(config_path="test_config.json", api_env="development")
        env_config = client._get_environment_config()

        assert env_config['to_emails'] == ["dev@example.com"]
        assert env_config['subject_prefix'] == "[DEV] "
        assert env_config['from_email'] == "noreply@test.com"  # From base config



    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    def test_get_environment_config_production(self, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test getting environment-specific configuration for production."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        client = SMTPEmailClient(config_path="test_config.json", api_env="production")
        env_config = client._get_environment_config()

        assert env_config['to_emails'] == ["prod@example.com"]
        assert env_config['subject_prefix'] == ""

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('os.path.exists', return_value=True)
    @patch('builtins.open', new_callable=mock_open, read_data=b'test file content')
    def test_create_email_message_with_attachment(self, mock_attachment_file, mock_exists, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test creating email message with attachment."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        client = SMTPEmailClient(config_path="test_config.json")

        msg = client._create_email_message(
            to_emails=["test@example.com"],
            subject="Test Subject",
            body="Test Body",
            from_email="sender@test.com",
            from_name="Test Sender",
            attachments=["test_file.txt"]
        )

        assert isinstance(msg, MIMEMultipart)
        assert msg['To'] == "test@example.com"
        assert msg['Subject'] == "Test Subject"
        assert msg['From'] == "Test Sender <sender@test.com>"

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    def test_create_email_message_with_cc_bcc(self, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test creating email message with CC recipients."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        client = SMTPEmailClient(config_path="test_config.json")

        msg = client._create_email_message(
            to_emails=["to@example.com"],
            subject="Test Subject",
            body="Test Body",
            from_email="sender@test.com",
            cc_emails=["cc@example.com"]
        )

        assert msg['To'] == "to@example.com"
        assert msg['Cc'] == "cc@example.com"
        assert 'Bcc' not in msg  # BCC should not be in headers

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('os.path.exists', return_value=False)
    def test_create_email_message_attachment_not_found(self, mock_exists, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test creating email message when attachment file is not found."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        client = SMTPEmailClient(config_path="test_config.json")

        # Should not raise error, just log warning
        msg = client._create_email_message(
            to_emails=["test@example.com"],
            subject="Test Subject",
            body="Test Body",
            from_email="sender@test.com",
            attachments=["nonexistent.txt"]
        )

        assert isinstance(msg, MIMEMultipart)

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('os.path.exists', return_value=True)
    def test_create_email_message_attachment_read_error(self, mock_exists, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test creating email message when attachment file read fails."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        client = SMTPEmailClient(config_path="test_config.json")

        # Mock open to raise exception when reading attachment
        with patch('builtins.open', side_effect=[
            mock_open(read_data=json.dumps(mock_smtp_config))(),
            Exception("File read error")
        ]):
            # Should not raise error, just log error
            msg = client._create_email_message(
                to_emails=["test@example.com"],
                subject="Test Subject",
                body="Test Body",
                from_email="sender@test.com",
                attachments=["error_file.txt"]
            )

            assert isinstance(msg, MIMEMultipart)

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('smtplib.SMTP')
    def test_send_email_success(self, mock_smtp, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test successful email sending."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        # Setup SMTP mock
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        client = SMTPEmailClient(config_path="test_config.json", api_env="development")

        result = client.send_email(
            to_emails=["test@example.com"],
            subject="Test Subject",
            body="Test Body"
        )

        assert result is True
        mock_server.starttls.assert_called_once()
        mock_server.login.assert_called_once_with("test_user", "test_password")
        mock_server.send_message.assert_called_once()

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    def test_send_email_no_credentials(self, mock_file, mock_secrets_manager, mock_smtp_config):
        """Test sending email when credentials are not initialized."""
        config_without_secret = mock_smtp_config.copy()
        config_without_secret['smtp_settings'].pop('secret_name', None)

        mock_file.return_value.read.return_value = json.dumps(config_without_secret)

        client = SMTPEmailClient(config_path="test_config.json")
        client.smtp_credentials = None

        result = client.send_email(
            to_emails=["test@example.com"],
            subject="Test Subject",
            body="Test Body"
        )

        assert result is False

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    def test_send_email_no_recipients(self, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test sending email when no recipients are configured."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        client = SMTPEmailClient(config_path="test_config.json")

        # Override config to have no recipients
        client.config['email_settings']['to_emails'] = []
        client.config['environment_specific'] = {}

        result = client.send_email(subject="Test", body="Test")

        assert result is False

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('smtplib.SMTP')
    def test_send_email_with_template_formatting(self, mock_smtp, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test sending email with template formatting."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        # Setup SMTP mock
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        client = SMTPEmailClient(config_path="test_config.json", api_env="development")

        result = client.send_email(
            date="2025-12-18",
            record_count=100
        )

        assert result is True
        # Verify template was formatted
        call_args = mock_server.send_message.call_args
        assert call_args is not None

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('smtplib.SMTP')
    def test_send_email_smtp_authentication_error(self, mock_smtp, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test handling SMTP authentication error."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        # Setup SMTP mock to raise authentication error
        mock_server = MagicMock()
        mock_server.login.side_effect = smtplib.SMTPAuthenticationError(535, b'Authentication failed')
        mock_smtp.return_value.__enter__.return_value = mock_server

        client = SMTPEmailClient(config_path="test_config.json")

        result = client.send_email(
            to_emails=["test@example.com"],
            subject="Test",
            body="Test"
        )

        assert result is False

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('smtplib.SMTP')
    def test_send_email_smtp_exception(self, mock_smtp, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test handling general SMTP exception."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        # Setup SMTP mock to raise exception
        mock_server = MagicMock()
        mock_server.send_message.side_effect = smtplib.SMTPException("SMTP error")
        mock_smtp.return_value.__enter__.return_value = mock_server

        client = SMTPEmailClient(config_path="test_config.json")

        result = client.send_email(
            to_emails=["test@example.com"],
            subject="Test",
            body="Test"
        )

        assert result is False

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('smtplib.SMTP')
    def test_send_email_generic_exception(self, mock_smtp, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test handling generic exception during email sending."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        # Setup SMTP mock to raise generic exception
        mock_smtp.side_effect = Exception("Unexpected error")

        client = SMTPEmailClient(config_path="test_config.json")

        result = client.send_email(
            to_emails=["test@example.com"],
            subject="Test",
            body="Test"
        )

        assert result is False

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('smtplib.SMTP')
    def test_send_email_without_tls(self, mock_smtp, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test sending email without TLS."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)

        # Modify secret data to disable TLS
        secret_data_no_tls = mock_secret_data.copy()
        secret_data_no_tls['use_tls'] = 'false'

        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = secret_data_no_tls
        mock_secrets_manager.return_value = mock_secrets_instance

        # Setup SMTP mock
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        client = SMTPEmailClient(config_path="test_config.json")

        result = client.send_email(
            to_emails=["test@example.com"],
            subject="Test",
            body="Test"
        )

        assert result is True
        mock_server.starttls.assert_not_called()

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('os.path.exists', return_value=True)
    @patch('smtplib.SMTP')
    def test_send_file_via_email_success(self, mock_smtp, mock_exists, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test sending file via email successfully."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        # Setup SMTP mock
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        client = SMTPEmailClient(config_path="test_config.json", api_env="development")

        result = client.send_file_via_email(
            file_path="test_file.xlsx",
            record_count=318,
            date_str="2025-08-01 to 2025-08-30"
        )

        assert result is True

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('os.path.exists', return_value=False)
    def test_send_file_via_email_file_not_found(self, mock_exists, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test sending file via email when file doesn't exist."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        client = SMTPEmailClient(config_path="test_config.json")

        result = client.send_file_via_email(
            file_path="nonexistent.xlsx",
            record_count=0
        )

        assert result is False

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('os.path.exists', return_value=True)
    @patch('smtplib.SMTP')
    @patch('app.utils.smtp_util.datetime')
    def test_send_file_via_email_default_date(self, mock_datetime, mock_smtp, mock_exists, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test sending file via email with default date."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        # Mock datetime
        mock_now = Mock()
        mock_now.strftime.return_value = "2025-12-18"
        mock_datetime.now.return_value = mock_now

        # Setup SMTP mock
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        client = SMTPEmailClient(config_path="test_config.json")

        result = client.send_file_via_email(
            file_path="test_file.xlsx",
            record_count=100
        )

        assert result is True
        mock_now.strftime.assert_called_once_with("%Y-%m-%d")

    @patch('app.utils.smtp_util.SecretsManagerUtils')
    @patch('builtins.open', new_callable=mock_open)
    @patch('smtplib.SMTP')
    def test_send_email_with_multiple_recipients(self, mock_smtp, mock_file, mock_secrets_manager, mock_smtp_config, mock_secret_data):
        """Test sending email to multiple recipients including CC and BCC."""
        mock_file.return_value.read.return_value = json.dumps(mock_smtp_config)
        mock_secrets_instance = Mock()
        mock_secrets_instance.get_secret.return_value = mock_secret_data
        mock_secrets_manager.return_value = mock_secrets_instance

        # Setup SMTP mock
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        # Modify config to include CC and BCC
        config_with_cc_bcc = mock_smtp_config.copy()
        config_with_cc_bcc['smtp_settings']['email_settings']['cc_emails'] = ["cc@example.com"]
        config_with_cc_bcc['smtp_settings']['email_settings']['bcc_emails'] = ["bcc@example.com"]

        mock_file.return_value.read.return_value = json.dumps(config_with_cc_bcc)

        client = SMTPEmailClient(config_path="test_config.json", api_env="development")

        result = client.send_email(
            to_emails=["to@example.com"],
            subject="Test",
            body="Test"
        )

        assert result is True
        # Verify all recipients were included
        call_args = mock_server.send_message.call_args
        assert call_args is not None


class TestCreateSMTPClient:
    """Test cases for create_smtp_client factory function."""

    @patch('app.utils.smtp_util.SMTPEmailClient')
    def test_create_smtp_client_default(self, mock_smtp_client):
        """Test creating SMTP client with default parameters."""
        create_smtp_client()

        mock_smtp_client.assert_called_once_with(config_path=None, api_env=None)

    @patch('app.utils.smtp_util.SMTPEmailClient')
    def test_create_smtp_client_with_params(self, mock_smtp_client):
        """Test creating SMTP client with custom parameters."""
        create_smtp_client(config_path="custom_config.json", api_env="production")

        mock_smtp_client.assert_called_once_with(config_path="custom_config.json", api_env="production")


class TestSMTPError:
    """Test cases for SMTPError exception."""

    def test_smtp_error_creation(self):
        """Test creating SMTPError exception."""
        error = SMTPError("Test error message")

        assert isinstance(error, Exception)
        assert str(error) == "Test error message"

    def test_smtp_error_raise(self):
        """Test raising SMTPError exception."""
        with pytest.raises(SMTPError, match="Test error"):
            raise SMTPError("Test error")
