"""
Tests for secrets manager utilities module.
"""

import pytest
from unittest.mock import Mock, patch
import json
from botocore.exceptions import ClientError

from app.utils.secrets_manager_utils import SecretsManagerUtils


class TestSecretsManagerUtils:
    """Test cases for SecretsManagerUtils class."""
    
    @patch.dict('os.environ', {
        'AWS_ACCESS_KEY_ID': 'test_key',
        'AWS_SECRET_ACCESS_KEY': 'test_secret',
        'AWS_REGION': 'us-east-1'
    })
    @patch('app.utils.secrets_manager_utils.boto3.client')
    def test_initialization_with_credentials(self, mock_boto3_client):
        """Test initialization with AWS credentials."""
        mock_client = Mock()
        mock_boto3_client.return_value = mock_client
        
        secrets_manager = SecretsManagerUtils('us-west-2')
        
        assert secrets_manager.region_name == 'us-west-2'
        mock_boto3_client.assert_called_once_with(
            'secretsmanager',
            region_name='us-west-2',
            aws_access_key_id='test_key',
            aws_secret_access_key='test_secret'
        )
    
    @patch.dict('os.environ', {}, clear=True)
    @patch('app.utils.secrets_manager_utils.boto3.client')
    def test_initialization_without_credentials(self, mock_boto3_client):
        """Test initialization without explicit credentials."""
        mock_client = Mock()
        mock_boto3_client.return_value = mock_client
        
        secrets_manager = SecretsManagerUtils()
        
        mock_boto3_client.assert_called_once_with('secretsmanager', region_name=None)
    
    def test_get_secret_success_string(self):
        """Test successful secret retrieval with SecretString."""
        mock_client = Mock()
        mock_secret_data = {'username': 'testuser', 'password': 'testpass'}
        mock_client.get_secret_value.return_value = {
            'SecretString': json.dumps(mock_secret_data)
        }
        
        secrets_manager = SecretsManagerUtils()
        secrets_manager.secrets_client = mock_client
        
        result = secrets_manager.get_secret('test-secret')
        
        assert result == mock_secret_data
        mock_client.get_secret_value.assert_called_once_with(SecretId='test-secret')
    
    def test_get_secret_success_binary(self):
        """Test successful secret retrieval with SecretBinary."""
        mock_client = Mock()
        mock_secret_data = {'api_key': 'binary_key_data'}
        mock_binary_data = Mock()
        mock_binary_data.decode.return_value = json.dumps(mock_secret_data)
        
        mock_client.get_secret_value.return_value = {
            'SecretBinary': mock_binary_data
        }
        
        secrets_manager = SecretsManagerUtils()
        secrets_manager.secrets_client = mock_client
        
        result = secrets_manager.get_secret('test-secret')
        
        assert result == mock_secret_data
    
    def test_get_secret_client_error(self):
        """Test secret retrieval with ClientError."""
        mock_client = Mock()
        mock_client.get_secret_value.side_effect = ClientError(
            {'Error': {'Code': 'ResourceNotFoundException', 'Message': 'Secret not found'}},
            'GetSecretValue'
        )
        
        secrets_manager = SecretsManagerUtils()
        secrets_manager.secrets_client = mock_client
        
        result = secrets_manager.get_secret('non-existent-secret')
        
        assert 'error' in result
        assert 'Secret not found' in result['error']

