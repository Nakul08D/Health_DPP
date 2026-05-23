"""
Tests for S3 utility module.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import tempfile
import os
from botocore.exceptions import ClientError

from app.utils.s3util import S3Utils


class TestS3Utils:
    """Test cases for S3Utils class."""
    
    @patch.dict(os.environ, {
        'AWS_ACCESS_KEY_ID': 'test_key',
        'AWS_SECRET_ACCESS_KEY': 'test_secret',
        'AWS_REGION': 'us-east-1'
    })
    @patch('app.utils.s3util.boto3.client')
    def test_s3utils_initialization_with_credentials(self, mock_boto3_client):
        """Test S3Utils initialization with AWS credentials."""
        mock_client = Mock()
        mock_boto3_client.return_value = mock_client
        
        s3_utils = S3Utils('test-bucket', 'us-east-1')
        
        assert s3_utils.bucket_name == 'test-bucket'
        assert s3_utils.region_name == 'us-east-1'
        assert s3_utils.s3_client == mock_client
        
        mock_boto3_client.assert_called_once_with(
            's3',
            region_name='us-east-1',
            aws_access_key_id='test_key',
            aws_secret_access_key='test_secret'
        )
    
    @patch.dict(os.environ, {}, clear=True)
    @patch('app.utils.s3util.boto3.client')
    def test_s3utils_initialization_without_credentials(self, mock_boto3_client):
        """Test S3Utils initialization without explicit AWS credentials."""
        mock_client = Mock()
        mock_boto3_client.return_value = mock_client
        
        s3_utils = S3Utils('test-bucket')
        
        mock_boto3_client.assert_called_once_with('s3', region_name=None)
    
    def test_put_object_success(self):
        """Test successful object upload."""
        mock_client = Mock()
        mock_client.put_object.return_value = None
        
        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client
        
        result = s3_utils.put_object('test-key', b'test data')
        
        assert result == {'message': 'Upload successful', 'key': 'test-key'}
        mock_client.put_object.assert_called_once_with(
            Bucket='test-bucket',
            Key='test-key',
            Body=b'test data'
        )
    
    def test_put_object_error(self):
        """Test object upload with error."""
        mock_client = Mock()
        mock_client.put_object.side_effect = ClientError(
            {'Error': {'Code': 'AccessDenied', 'Message': 'Access denied'}},
            'PutObject'
        )
        
        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client
        
        result = s3_utils.put_object('test-key', b'test data')
        
        assert 'error' in result
        assert 'Access denied' in result['error']
    
    def test_get_object_success(self):
        """Test successful object download."""
        mock_body = Mock()
        mock_body.read.return_value = b'test data'
        
        mock_client = Mock()
        mock_client.get_object.return_value = {'Body': mock_body}
        
        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client
        
        result = s3_utils.get_object('test-key')
        
        assert result == b'test data'
        mock_client.get_object.assert_called_once_with(
            Bucket='test-bucket',
            Key='test-key'
        )
    
    def test_get_object_error(self):
        """Test object download with error."""
        mock_client = Mock()
        mock_client.get_object.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchKey', 'Message': 'Key not found'}},
            'GetObject'
        )
        
        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client
        
        result = s3_utils.get_object('test-key')
        
        assert result is None
    
    def test_upload_file_success(self):
        """Test successful file upload."""
        mock_client = Mock()
        mock_client.upload_file.return_value = None
        
        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client
        
        with tempfile.NamedTemporaryFile() as temp_file:
            temp_file.write(b'test content')
            temp_file.flush()
            
            result = s3_utils.upload_file(temp_file.name, 'test-bucket', 'test-key')
            
            assert result == 's3://test-bucket/test-key'
            mock_client.upload_file.assert_called_once_with(
                temp_file.name, 'test-bucket', 'test-key'
            )
    
    def test_upload_file_not_found(self):
        """Test file upload with missing local file."""
        s3_utils = S3Utils('test-bucket')
        
        with pytest.raises(Exception, match="Local file not found"):
            s3_utils.upload_file('/nonexistent/file.txt', 'test-bucket', 'test-key')
    
    def test_upload_file_with_metadata_success(self):
        """Test successful file upload with metadata."""
        mock_client = Mock()
        mock_client.upload_file.return_value = None

        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client

        metadata = {'environment': 'test', 'version': '1.0'}

        with tempfile.NamedTemporaryFile() as temp_file:
            temp_file.write(b'test content')
            temp_file.flush()

            result = s3_utils.upload_file_with_metadata(
                temp_file.name, 'test-bucket', 'test-key', metadata
            )

            assert result == 's3://test-bucket/test-key'
            mock_client.upload_file.assert_called_once_with(
                temp_file.name, 'test-bucket', 'test-key',
                ExtraArgs={'Metadata': metadata}
            )

    def test_upload_file_with_cache_control(self):
        """Test file upload with cache control header."""
        mock_client = Mock()
        mock_client.upload_file.return_value = None

        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client

        with tempfile.NamedTemporaryFile() as temp_file:
            temp_file.write(b'test content')
            temp_file.flush()

            result = s3_utils.upload_file_with_metadata(
                temp_file.name,
                'test-bucket',
                'test-key',
                cache_control='max-age=86400, public'
            )

            assert result == 's3://test-bucket/test-key'
            mock_client.upload_file.assert_called_once_with(
                temp_file.name, 'test-bucket', 'test-key',
                ExtraArgs={'CacheControl': 'max-age=86400, public'}
            )

    def test_upload_file_with_content_disposition(self):
        """Test file upload with content disposition header."""
        mock_client = Mock()
        mock_client.upload_file.return_value = None

        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client

        with tempfile.NamedTemporaryFile() as temp_file:
            temp_file.write(b'test content')
            temp_file.flush()

            result = s3_utils.upload_file_with_metadata(
                temp_file.name,
                'test-bucket',
                'test-key',
                content_disposition='inline'
            )

            assert result == 's3://test-bucket/test-key'
            mock_client.upload_file.assert_called_once_with(
                temp_file.name, 'test-bucket', 'test-key',
                ExtraArgs={'ContentDisposition': 'inline'}
            )

    def test_upload_file_with_all_parameters(self):
        """Test file upload with metadata, cache control, and content disposition."""
        mock_client = Mock()
        mock_client.upload_file.return_value = None

        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client

        metadata = {'environment': 'production', 'document_type': 'pdf'}

        with tempfile.NamedTemporaryFile() as temp_file:
            temp_file.write(b'test content')
            temp_file.flush()

            result = s3_utils.upload_file_with_metadata(
                temp_file.name,
                'test-bucket',
                'test-key',
                metadata=metadata,
                cache_control='max-age=86400, public',
                content_disposition='inline'
            )

            assert result == 's3://test-bucket/test-key'
            mock_client.upload_file.assert_called_once_with(
                temp_file.name, 'test-bucket', 'test-key',
                ExtraArgs={
                    'Metadata': metadata,
                    'CacheControl': 'max-age=86400, public',
                    'ContentDisposition': 'inline'
                }
            )
    
    def test_upload_fileobj_success(self):
        """Test successful file object upload."""
        mock_client = Mock()
        mock_client.upload_fileobj.return_value = None
        
        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client
        
        mock_fileobj = Mock()
        
        result = s3_utils.upload_fileobj('test-key', mock_fileobj)
        
        assert result == {'message': 'Upload successful', 'key': 'test-key'}
        mock_client.upload_fileobj.assert_called_once_with(
            Fileobj=mock_fileobj,
            Bucket='test-bucket',
            Key='test-key'
        )
    
    @patch.dict(os.environ, {
        'AWS_ACCESS_KEY_ID': 'test_key',
        'AWS_SECRET_ACCESS_KEY': 'test_secret',
        'AWS_SESSION_TOKEN': 'test_token',
        'AWS_REGION': 'us-east-1'
    })
    @patch('app.utils.s3util.boto3.client')
    def test_s3utils_initialization_with_session_token(self, mock_boto3_client):
        """Test S3Utils initialization with session token."""
        mock_client = Mock()
        mock_boto3_client.return_value = mock_client
        
        s3_utils = S3Utils('test-bucket', 'us-east-1')
        
        mock_boto3_client.assert_called_once_with(
            's3',
            region_name='us-east-1',
            aws_access_key_id='test_key',
            aws_secret_access_key='test_secret',
            aws_session_token='test_token'
        )

    def test_upload_fileobj_with_config(self):
        """Test file object upload with configuration."""
        mock_client = Mock()
        mock_client.upload_fileobj.return_value = None
        
        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client
        
        mock_fileobj = Mock()
        mock_config = Mock()
        
        result = s3_utils.upload_fileobj('test-key', mock_fileobj, config=mock_config)
        
        assert result == {'message': 'Upload successful', 'key': 'test-key'}
        mock_client.upload_fileobj.assert_called_once_with(
            Fileobj=mock_fileobj,
            Bucket='test-bucket',
            Key='test-key',
            Config=mock_config
        )

    def test_upload_fileobj_error(self):
        """Test file object upload with error."""
        mock_client = Mock()
        mock_client.upload_fileobj.side_effect = ClientError(
            {'Error': {'Code': 'AccessDenied', 'Message': 'Access denied'}},
            'UploadFileobj'
        )
        
        s3_utils = S3Utils('test-bucket')
        s3_utils.s3_client = mock_client
        
        mock_fileobj = Mock()
        
        result = s3_utils.upload_fileobj('test-key', mock_fileobj)
        
        assert 'error' in result
        assert 'Access denied' in result['error']
