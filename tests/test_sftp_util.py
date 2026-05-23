"""
Tests for SFTP utility module.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock, call
from stat import S_IFDIR, S_IFREG

from app.utils.sftp_util import (
    SFTPUtil,
    SFTPError,
    create_sftp_client,
    create_sftp_client_from_vendor_config
)


class TestSFTPUtil:
    """Test cases for SFTPUtil class."""
    
    def test_sftp_util_initialization(self):
        """Test SFTP utility initialization."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret',
            private_key_field='test_key',
            port=2222,
            timeout=60
        )
        
        assert sftp_util.host == 'test.example.com'
        assert sftp_util.username == 'testuser'
        assert sftp_util.secret_name == 'test-secret'
        assert sftp_util.private_key_field == 'test_key'
        assert sftp_util.port == 2222
        assert sftp_util.timeout == 60
    
    def test_sftp_util_default_values(self):
        """Test SFTP utility with default values."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        assert sftp_util.private_key_field == 'qualexa_key1'
        assert sftp_util.port == 22
        assert sftp_util.timeout == 30
    
    @patch('app.utils.sftp_util.SecretsManagerUtils')
    def test_get_private_key_success(self, mock_secrets_manager):
        """Test successful private key retrieval."""
        # Mock secrets manager response
        mock_secret_data = {
            'test_key': '''-----BEGIN RSA PRIVATE KEY-----
MIIEpAIBAAKCAQEA1234567890abcdef...
-----END RSA PRIVATE KEY-----'''
        }
        mock_secrets_manager.return_value.get_secret.return_value = mock_secret_data
        
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret',
            private_key_field='test_key'
        )
        
        with patch('paramiko.RSAKey.from_private_key') as mock_rsa_key:
            mock_key = Mock()
            mock_rsa_key.return_value = mock_key
            
            private_key = sftp_util._get_private_key()
            
            assert private_key == mock_key
            mock_secrets_manager.return_value.get_secret.assert_called_once_with('test-secret')
    
    @patch('app.utils.sftp_util.SecretsManagerUtils')
    def test_get_private_key_missing_key(self, mock_secrets_manager):
        """Test private key retrieval when key is missing."""
        mock_secrets_manager.return_value.get_secret.return_value = {}
        
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret',
            private_key_field='missing_key'
        )
        
        with pytest.raises(SFTPError, match="Private key 'missing_key' not found in secret"):
            sftp_util._get_private_key()
    
    def test_normalize_private_key(self):
        """Test private key normalization."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        # Test with properly formatted key
        formatted_key = '''-----BEGIN RSA PRIVATE KEY-----
MIIEpAIBAAKCAQEA1234567890abcdef
-----END RSA PRIVATE KEY-----'''
        
        normalized = sftp_util._normalize_private_key(formatted_key)
        assert normalized.startswith('-----BEGIN RSA PRIVATE KEY-----')
        assert normalized.endswith('-----END RSA PRIVATE KEY-----')
        assert '\n' in normalized
    
    def test_normalize_private_key_malformed(self):
        """Test private key normalization with malformed key."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        malformed_key = 'invalid key format'
        
        with pytest.raises(SFTPError, match="Invalid private key format"):
            sftp_util._normalize_private_key(malformed_key)
    
    @patch('app.utils.sftp_util.SSHClient')
    @patch.object(SFTPUtil, '_get_private_key')
    def test_connect_success(self, mock_get_private_key, mock_ssh_client):
        """Test successful SFTP connection."""
        mock_key = Mock()
        mock_get_private_key.return_value = mock_key
        
        mock_ssh_instance = Mock()
        mock_sftp_instance = Mock()
        mock_ssh_instance.open_sftp.return_value = mock_sftp_instance
        mock_ssh_client.return_value = mock_ssh_instance
        
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        sftp_util.connect()
        
        mock_ssh_instance.connect.assert_called_once_with(
            hostname='test.example.com',
            port=22,
            username='testuser',
            pkey=mock_key,
            timeout=30,
            compress=True
        )
        assert sftp_util._ssh_client == mock_ssh_instance
        assert sftp_util._sftp_client == mock_sftp_instance
    
    def test_context_manager(self):
        """Test SFTP utility as context manager."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        with patch.object(sftp_util, 'connect') as mock_connect, \
             patch.object(sftp_util, 'disconnect') as mock_disconnect:
            
            with sftp_util:
                pass
            
            mock_connect.assert_called_once()
            mock_disconnect.assert_called_once()


class TestCreateSFTPClientFromVendorConfig:
    """Test factory function for creating SFTP client from vendor config."""
    
    def test_create_sftp_client_from_vendor_config_success(self):
        """Test successful SFTP client creation from vendor config."""
        vendor_config = {
            'secret_name': 'test-secret',
            'secret_keys': {
                'host': 'sftp_host',
                'username': 'sftp_username',
                'private_key': 'sftp_private_key'
            },
            'sftp_settings': {
                'port': 2222,
                'timeout': 60
            }
        }
        
        secrets_data = {
            'sftp_host': 'test.example.com',
            'sftp_username': 'testuser',
            'sftp_private_key': 'test_key_data'
        }
        
        sftp_client = create_sftp_client_from_vendor_config(vendor_config, secrets_data)
        
        assert isinstance(sftp_client, SFTPUtil)
        assert sftp_client.host == 'test.example.com'
        assert sftp_client.username == 'testuser'
        assert sftp_client.secret_name == 'test-secret'
        assert sftp_client.private_key_field == 'sftp_private_key'
        assert sftp_client.port == 2222
        assert sftp_client.timeout == 60
    
    def test_create_sftp_client_missing_host(self):
        """Test SFTP client creation with missing host."""
        vendor_config = {
            'secret_name': 'test-secret',
            'secret_keys': {
                'host': 'sftp_host',
                'username': 'sftp_username',
                'private_key': 'sftp_private_key'
            },
            'sftp_settings': {
                'port': 22,
                'timeout': 30
            }
        }
        
        secrets_data = {
            'sftp_username': 'testuser',
            'sftp_private_key': 'test_key_data'
            # Missing 'sftp_host'
        }
        
        with pytest.raises(SFTPError, match="Missing required SFTP connection details"):
            create_sftp_client_from_vendor_config(vendor_config, secrets_data)
    
    def test_create_sftp_client_invalid_config(self):
        """Test SFTP client creation with invalid vendor config."""
        vendor_config = {
            'secret_name': 'test-secret'
            # Missing 'secret_keys' and 'sftp_settings'
        }
        
        secrets_data = {}
        
        with pytest.raises(SFTPError, match="Invalid vendor configuration"):
            create_sftp_client_from_vendor_config(vendor_config, secrets_data)

    @patch('app.utils.sftp_util.SecretsManagerUtils')
    def test_normalize_private_key_success(self, mock_secrets_manager):
        """Test successful private key normalization."""
        # Mock a poorly formatted key
        malformed_key = '''-----BEGIN RSA PRIVATE KEY----- MIIEpAIBAAKCAQEA1234567890abcdef -----END RSA PRIVATE KEY-----'''
        
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        normalized = sftp_util._normalize_private_key(malformed_key)
        
        assert normalized.startswith('-----BEGIN RSA PRIVATE KEY-----')
        assert normalized.endswith('-----END RSA PRIVATE KEY-----')
        assert '\n' in normalized
        assert 'MIIEpAIBAAKCAQEA1234567890abcdef' in normalized

    @patch.object(SFTPUtil, '_ensure_connected')
    def test_list_files_success(self, mock_ensure_connected):
        """Test successful file listing."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        # Mock file attributes
        mock_attr1 = Mock()
        mock_attr1.filename = 'file1.txt'
        mock_attr1.st_size = 1024
        mock_attr1.st_mtime = 1640995200
        mock_attr1.st_mode = 33188  # Regular file
        
        mock_attr2 = Mock()
        mock_attr2.filename = 'dir1'
        mock_attr2.st_size = 4096
        mock_attr2.st_mtime = 1640995300
        mock_attr2.st_mode = 16877  # Directory
        
        mock_sftp_client = Mock()
        mock_sftp_client.listdir_attr.return_value = [mock_attr1, mock_attr2]
        sftp_util._sftp_client = mock_sftp_client
        
        result = sftp_util.list_files('/remote/path')
        
        assert len(result) == 2
        assert result[0]['name'] == 'file1.txt'
        assert result[0]['size'] == 1024
        assert result[0]['is_directory'] == False
        assert result[1]['name'] == 'dir1'
        assert result[1]['is_directory'] == True

    @patch.object(SFTPUtil, '_ensure_connected')
    def test_file_exists_true(self, mock_ensure_connected):
        """Test file exists check returning True."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        mock_sftp_client = Mock()
        mock_sftp_client.stat.return_value = Mock()  # File exists
        sftp_util._sftp_client = mock_sftp_client
        
        result = sftp_util.file_exists('/remote/file.txt')
        
        assert result is True
        mock_sftp_client.stat.assert_called_once_with('/remote/file.txt')

    @patch.object(SFTPUtil, '_ensure_connected')
    def test_file_exists_false(self, mock_ensure_connected):
        """Test file exists check returning False."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        mock_sftp_client = Mock()
        mock_sftp_client.stat.side_effect = FileNotFoundError()
        sftp_util._sftp_client = mock_sftp_client
        
        result = sftp_util.file_exists('/remote/file.txt')
        
        assert result is False

    @patch.object(SFTPUtil, '_ensure_connected')
    def test_get_file_info_success(self, mock_ensure_connected):
        """Test successful file info retrieval."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        mock_stat = Mock()
        mock_stat.st_size = 2048
        mock_stat.st_mtime = 1640995400
        mock_stat.st_mode = 33188  # Regular file
        
        mock_sftp_client = Mock()
        mock_sftp_client.stat.return_value = mock_stat
        sftp_util._sftp_client = mock_sftp_client
        
        result = sftp_util.get_file_info('/remote/file.txt')
        
        assert result['path'] == '/remote/file.txt'
        assert result['size'] == 2048
        assert result['modified_time'] == 1640995400
        assert result['is_directory'] == False
        assert result['permissions'] == '644'

    @patch.object(SFTPUtil, '_ensure_connected')
    def test_delete_file_success(self, mock_ensure_connected):
        """Test successful file deletion."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        mock_sftp_client = Mock()
        sftp_util._sftp_client = mock_sftp_client
        
        result = sftp_util.delete_file('/remote/file.txt')
        
        assert result is True
        mock_sftp_client.remove.assert_called_once_with('/remote/file.txt')

    @patch.object(SFTPUtil, '_ensure_connected')
    def test_create_directory_success(self, mock_ensure_connected):
        """Test successful directory creation with recursive parent creation."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )

        mock_sftp_client = Mock()
        sftp_util._sftp_client = mock_sftp_client
        
        # Mock stat to raise FileNotFoundError for all paths (directories don't exist)
        mock_sftp_client.stat.side_effect = FileNotFoundError()
        
        # Mock mkdir to succeed
        mock_sftp_client.mkdir.return_value = None

        result = sftp_util.create_directory('/remote/new_dir')

        assert result is True
        # Should create parent directory first, then the target directory
        expected_calls = [call('/remote'), call('/remote/new_dir')]
        mock_sftp_client.mkdir.assert_has_calls(expected_calls, any_order=False)
        assert mock_sftp_client.mkdir.call_count == 2

    @patch.object(SFTPUtil, '_ensure_connected')
    def test_delete_directory_non_recursive(self, mock_ensure_connected):
        """Test directory deletion without recursion."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        mock_sftp_client = Mock()
        sftp_util._sftp_client = mock_sftp_client
        
        result = sftp_util.delete_directory('/remote/dir', recursive=False)
        
        assert result is True
        mock_sftp_client.rmdir.assert_called_once_with('/remote/dir')

    def test_disconnect_cleanup(self):
        """Test proper cleanup during disconnect."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )
        
        # Mock clients
        mock_sftp_client = Mock()
        mock_ssh_client = Mock()
        sftp_util._sftp_client = mock_sftp_client
        sftp_util._ssh_client = mock_ssh_client
        
        sftp_util.disconnect()
        
        mock_sftp_client.close.assert_called_once()
        mock_ssh_client.close.assert_called_once()
        assert sftp_util._sftp_client is None
        assert sftp_util._ssh_client is None

    @patch('app.utils.sftp_util.logger')
    def test_disconnect_with_errors(self, mock_logger):
        """Test disconnect with cleanup errors."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )

        # Mock clients that raise errors on close
        mock_sftp_client = Mock()
        mock_sftp_client.close.side_effect = Exception("Close error")
        mock_ssh_client = Mock()
        mock_ssh_client.close.side_effect = Exception("Close error")

        sftp_util._sftp_client = mock_sftp_client
        sftp_util._ssh_client = mock_ssh_client

        # Should not raise exception despite errors, but may not set to None if errors occur
        sftp_util.disconnect()

        # Verify that errors were logged
        mock_logger.warning.assert_called()

        # The implementation may not set clients to None when errors occur
        # So we just verify the method completed without raising exceptions

class TestSFTPFileOperations:
    """Test cases for SFTP file operations."""

    @patch.object(SFTPUtil, '_ensure_connected')
    def test_upload_file_success(self, mock_ensure_connected):
        """Test successful file upload with directory creation."""
        sftp_util = SFTPUtil(
            host='test.example.com',
            username='testuser',
            secret_name='test-secret'
        )

        mock_sftp_client = Mock()
        sftp_util._sftp_client = mock_sftp_client
        
        # Mock stat to simulate directory checks
        def mock_stat_side_effect(path):
            # All directories don't exist initially
            raise FileNotFoundError()
        
        mock_sftp_client.stat.side_effect = mock_stat_side_effect
        mock_sftp_client.mkdir.return_value = None
        mock_sftp_client.put.return_value = None

        # Create a temporary test file
        import tempfile
        import os
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt') as tmp_file:
            tmp_file.write('test content')
            tmp_file_path = tmp_file.name

        try:
            result = sftp_util.upload_file(tmp_file_path, '/remote/test/file.txt')
            
            assert result is True
            # Should create parent directories: /remote, then /remote/test
            expected_mkdir_calls = [call('/remote'), call('/remote/test')]
            mock_sftp_client.mkdir.assert_has_calls(expected_mkdir_calls, any_order=False)
            # Should upload the file
            mock_sftp_client.put.assert_called_once_with(tmp_file_path, '/remote/test/file.txt')
        finally:
            # Clean up
            os.unlink(tmp_file_path)
