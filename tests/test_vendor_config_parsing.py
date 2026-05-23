"""
Tests for vendor configuration parsing and password authentication.
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
import os
from paramiko import SSHException

from app.jobs.sftp_ingestion import (
    get_vendor_configs,
    _try_password_auth,
    VendorConfig,
)
from app.constants import SECRET_NAME


class TestVendorConfigParsing:
    """Test cases for vendor configuration parsing from environment variables."""

    @patch.dict(os.environ, {
        'VENDORS': 'vendor1,vendor2',
        'VENDOR1_SFTP_HOST': 'vendor1.sftp.com',
        'VENDOR1_SFTP_USER': 'vendor1_user',
        'VENDOR1_REMOTE_PATH': '/vendor1/path',
        'VENDOR1_SFTP_PORT': '2222',
        'VENDOR1_SECRET_NAME': 'vendor1_secret',
        'VENDOR1_BASE_PREFIX': 'vendor1-prefix',
        'VENDOR2_SFTP_HOST': 'vendor2.sftp.com',
        'VENDOR2_SFTP_USER': 'vendor2_user',
        'VENDOR2_REMOTE_PATH': '/vendor2/path',
    })
    def test_get_vendor_configs_multiple_vendors(self):
        """Test parsing multiple vendor configurations."""
        vendors = get_vendor_configs()

        # Verify vendor1
        assert 'vendor1' in vendors
        vendor1 = vendors['vendor1']
        assert vendor1.name == 'vendor1'
        assert vendor1.host == 'vendor1.sftp.com'
        assert vendor1.user == 'vendor1_user'
        assert vendor1.remote_path == '/vendor1/path'
        assert vendor1.port == 2222
        assert vendor1.secret_name == 'vendor1_secret'
        assert vendor1.s3_prefix == 'vendor1-prefix'

        # Verify vendor2 (with defaults)
        assert 'vendor2' in vendors
        vendor2 = vendors['vendor2']
        assert vendor2.name == 'vendor2'
        assert vendor2.host == 'vendor2.sftp.com'
        assert vendor2.user == 'vendor2_user'
        assert vendor2.remote_path == '/vendor2/path'
        assert vendor2.port == 22  # Default port
        assert vendor2.secret_name == SECRET_NAME  # Default secret name
        assert vendor2.s3_prefix is None  # No prefix specified

    @patch.dict(os.environ, {
        'VENDORS': 'incomplete_vendor',
        'INCOMPLETE_VENDOR_SFTP_HOST': 'incomplete.sftp.com',
        # Missing user and remote_path
    })
    def test_get_vendor_configs_incomplete_vendor(self):
        """Test that incomplete vendor configurations are skipped."""
        vendors = get_vendor_configs()

        # Incomplete vendor should not be included
        assert 'incomplete_vendor' not in vendors
        assert len(vendors) == 0

    @patch.dict(os.environ, {
        'VENDORS': 'vendor1, vendor2 , vendor3',  # With spaces
        'VENDOR1_SFTP_HOST': 'vendor1.sftp.com',
        'VENDOR1_SFTP_USER': 'vendor1_user',
        'VENDOR1_REMOTE_PATH': '/vendor1/path',
    })
    def test_get_vendor_configs_with_spaces(self):
        """Test that vendor names with spaces are handled correctly."""
        vendors = get_vendor_configs()

        # Should strip spaces from vendor names
        assert 'vendor1' in vendors
        assert 'vendor2' not in vendors  # Incomplete
        assert 'vendor3' not in vendors  # Incomplete

    @patch.dict(os.environ, {
        'VENDORS': 'vendor1',
        'VENDOR1_SFTP_HOST': 'vendor1.sftp.com',
        'VENDOR1_SFTP_USER': 'vendor1_user',
        'VENDOR1_REMOTE_PATH': '/vendor1/path/',  # With trailing slash
    })
    def test_get_vendor_configs_strips_trailing_slash(self):
        """Test that trailing slashes are removed from remote paths."""
        vendors = get_vendor_configs()

        assert 'vendor1' in vendors
        assert vendors['vendor1'].remote_path == '/vendor1/path'
        assert not vendors['vendor1'].remote_path.endswith('/')

    @patch.dict(os.environ, {}, clear=True)
    def test_get_vendor_configs_no_vendors(self):
        """Test when no vendors are configured."""
        vendors = get_vendor_configs()

        assert len(vendors) == 0
        assert isinstance(vendors, dict)

    @patch.dict(os.environ, {
        'VENDORS': '',  # Empty string
    })
    def test_get_vendor_configs_empty_vendors_string(self):
        """Test when VENDORS environment variable is empty."""
        vendors = get_vendor_configs()

        assert len(vendors) == 0
        assert isinstance(vendors, dict)


class TestPasswordAuthentication:
    """Test cases for password authentication fallback."""

    def test_try_password_auth_success_first_attempt(self):
        """Test successful password authentication on first attempt."""
        # Setup
        mock_ssh = Mock()
        mock_ssh.connect = Mock()

        # Execute
        result = _try_password_auth(
            ssh=mock_ssh,
            host="test.sftp.com",
            port=22,
            user="test_user",
            password="test_password",
            name_for_logs="test_vendor"
        )

        # Verify
        assert result is True
        mock_ssh.connect.assert_called_once()
        call_kwargs = mock_ssh.connect.call_args[1]
        assert call_kwargs['hostname'] == "test.sftp.com"
        assert call_kwargs['port'] == 22
        assert call_kwargs['username'] == "test_user"
        assert call_kwargs['password'] == "test_password"
        assert call_kwargs['look_for_keys'] is False
        assert call_kwargs['allow_agent'] is False

    def test_try_password_auth_type_error_fallback(self):
        """Test password authentication fallback when TypeError is raised."""
        # Setup
        mock_ssh = Mock()
        # First call raises TypeError, second call succeeds
        mock_ssh.connect = Mock(side_effect=[TypeError("password not supported"), None])

        # Execute
        result = _try_password_auth(
            ssh=mock_ssh,
            host="test.sftp.com",
            port=22,
            user="test_user",
            password="test_password",
            name_for_logs="test_vendor"
        )

        # Verify
        assert result is True
        assert mock_ssh.connect.call_count == 2
        # Second call should not have password parameter
        second_call_kwargs = mock_ssh.connect.call_args_list[1][1]
        assert 'password' not in second_call_kwargs
        assert second_call_kwargs['pkey'] is None

    def test_try_password_auth_ssh_exception_retry(self):
        """Test password authentication retries on SSHException."""
        # Setup
        mock_ssh = Mock()
        # First attempt fails, second attempt succeeds
        mock_ssh.connect = Mock(side_effect=[
            SSHException("Authentication failed"),
            None
        ])

        # Execute
        result = _try_password_auth(
            ssh=mock_ssh,
            host="test.sftp.com",
            port=22,
            user="test_user",
            password="test_password",
            name_for_logs="test_vendor"
        )

        # Verify
        assert result is True
        assert mock_ssh.connect.call_count == 2

    def test_try_password_auth_ssh_exception_both_attempts_fail(self):
        """Test password authentication fails after both attempts."""
        # Setup
        mock_ssh = Mock()
        # Both attempts fail
        mock_ssh.connect = Mock(side_effect=[
            SSHException("Authentication failed"),
            SSHException("Authentication failed again")
        ])

        # Execute
        result = _try_password_auth(
            ssh=mock_ssh,
            host="test.sftp.com",
            port=22,
            user="test_user",
            password="test_password",
            name_for_logs="test_vendor"
        )

        # Verify
        assert result is False
        assert mock_ssh.connect.call_count == 2

    def test_try_password_auth_unexpected_exception(self):
        """Test password authentication with unexpected exception."""
        # Setup
        mock_ssh = Mock()
        mock_ssh.connect = Mock(side_effect=RuntimeError("Unexpected error"))

        # Execute & Verify - should raise the exception
        with pytest.raises(RuntimeError):
            _try_password_auth(
                ssh=mock_ssh,
                host="test.sftp.com",
                port=22,
                user="test_user",
                password="test_password",
                name_for_logs="test_vendor"
            )

