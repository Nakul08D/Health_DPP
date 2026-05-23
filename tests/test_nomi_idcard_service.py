"""
Comprehensive test cases for Nomi ID Card Service.

This module tests the NomiIDCardService class including:
- Service initialization
- Member data fetching
- Data mapping and validation
- File generation
- SFTP and S3 uploads
- End-to-end processing
"""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, mock_open, call

import pytest

from app.services.nomi_idcard_service import NomiIDCardService, run_nomi_idcard_job
from app.utils.sftp_util import SFTPError


@pytest.fixture
def sample_config():
    """Sample layout configuration for testing."""
    return {
        "fileFormat": "pipe_delimited",
        "delimiter": "|",
        "hasHeader": True,
        "hasTrailer": False,
        "fileNameTemplate": "NOMI_IDCard_{date}",
        "field_mappings": {
            "FIRST_NAME": {
                "source": "first_name",
                "required": True,
                "max_length": 50,
                "field_type": "Alpha"
            },
            "LAST_NAME": {
                "source": "last_name",
                "required": True,
                "max_length": 50,
                "field_type": "Alpha"
            },
            "MEMBER_ID": {
                "source": "member_id",
                "required": True,
                "max_length": 50,
                "field_type": "Alpha"
            },
            "GROUP_ID": {
                "source": "group_id",
                "required": True,
                "max_length": 50,
                "field_type": "Alpha"
            },
            "EMAIL_ADDRESS": {
                "source": "email_address",
                "required": False,
                "max_length": 100,
                "field_type": "Alpha"
            }
        },
        "validation_rules": {
            "state_format": "^[A-Z]{2}$"
        }
    }


@pytest.fixture
def sample_member_data():
    """Sample member data for testing."""
    return [
        {
            "member_id": "MEM001",
            "first_name": "John",
            "last_name": "Doe",
            "group_id": "GRP001",
            "email_address": "john.doe@example.com"
        },
        {
            "member_id": "MEM002",
            "first_name": "Jane",
            "last_name": "Smith",
            "group_id": "GRP001",
            "email_address": "jane.smith@example.com"
        }
    ]


@pytest.fixture
def temp_config_file(tmp_path, sample_config):
    """Create a temporary config file for testing."""
    config_file = tmp_path / "test_nomi_idcard_layout.json"
    with open(config_file, 'w') as f:
        json.dump(sample_config, f)
    return str(config_file)


@pytest.fixture
def service(temp_config_file):
    """Create a NomiIDCardService instance for testing."""
    with patch.dict(os.environ, {
        'API_ENV': 'local',
        'COREAPI_BASE_URL': 'http://test-api.com',
        'S3_BUCKET': 'test-bucket'
    }):
        with patch('app.services.nomi_idcard_service.SecretsManagerUtils'):
            with patch('app.services.nomi_idcard_service.RestClient'):
                return NomiIDCardService(config_path=temp_config_file)


class TestNomiIDCardServiceInitialization:
    """Test cases for service initialization."""

    def test_service_initialization_with_config_path(self, temp_config_file):
        """Test service initialization with custom config path."""
        with patch.dict(os.environ, {'API_ENV': 'local', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.nomi_idcard_service.SecretsManagerUtils'):
                with patch('app.services.nomi_idcard_service.RestClient'):
                    service = NomiIDCardService(config_path=temp_config_file)

                    assert service.config_path == temp_config_file
                    assert service.layout_config is not None
                    assert service.api_env == 'local'
                    assert service.s3_bucket == os.getenv('S3_BUCKET')

    def test_service_initialization_without_config_path(self):
        """Test service initialization with default config path."""
        with patch.dict(os.environ, {'API_ENV': 'production', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.nomi_idcard_service.SecretsManagerUtils'):
                with patch('app.services.nomi_idcard_service.RestClient'):
                    with patch('builtins.open', mock_open(read_data='{"field_mappings": {}}')):
                        service = NomiIDCardService()

                        assert service.config_path is not None
                        assert 'nomi_idcard_layout.json' in service.config_path
                        assert service.api_env == 'production'

    def test_load_layout_config_file_not_found(self):
        """Test error handling when config file is not found."""
        with patch.dict(os.environ, {'API_ENV': 'local', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.nomi_idcard_service.SecretsManagerUtils'):
                with patch('app.services.nomi_idcard_service.RestClient'):
                    with pytest.raises(FileNotFoundError):
                        NomiIDCardService(config_path='/nonexistent/path/config.json')


    def test_load_layout_config_invalid_json(self, tmp_path):
        """Test error handling when config file contains invalid JSON."""
        invalid_config_file = tmp_path / "invalid_config.json"
        with open(invalid_config_file, 'w') as f:
            f.write("{ invalid json }")

        with patch.dict(os.environ, {'API_ENV': 'local', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.nomi_idcard_service.SecretsManagerUtils'):
                with patch('app.services.nomi_idcard_service.RestClient'):
                    with pytest.raises(json.JSONDecodeError):
                        NomiIDCardService(config_path=str(invalid_config_file))


class TestMemberDataFetching:
    """Test cases for fetching member data from API."""

    def test_fetch_member_data_success(self, service, sample_member_data):
        """Test successful member data fetching."""
        mock_response = {
            'records': sample_member_data,
            'total_count': 2
        }
        service.rest_client.fetch_data = Mock(return_value=mock_response)

        result = service.fetch_member_data(group_id='GRP001')

        assert len(result) == 2
        assert result[0]['member_id'] == 'MEM001'
        assert result[1]['member_id'] == 'MEM002'
        service.rest_client.fetch_data.assert_called_once()

    def test_fetch_member_data_with_params(self, service):
        """Test fetching member data with additional parameters."""
        mock_response = {'records': [], 'total_count': 0}
        service.rest_client.fetch_data = Mock(return_value=mock_response)

        custom_params = {'status': 'active'}
        result = service.fetch_member_data(group_id='GRP001', params=custom_params)

        call_args = service.rest_client.fetch_data.call_args
        assert call_args[0][0] == '/nomi-id-card'
        assert 'group_id' in call_args[1]['params']
        assert call_args[1]['params']['group_id'] == 'GRP001'

    def test_fetch_member_data_no_group_id(self, service, sample_member_data):
        """Test fetching member data without group_id filter."""
        mock_response = {'records': sample_member_data, 'total_count': 2}
        service.rest_client.fetch_data = Mock(return_value=mock_response)

        result = service.fetch_member_data()

        assert len(result) == 2
        call_args = service.rest_client.fetch_data.call_args
        assert 'group_id' not in call_args[1]['params'] or call_args[1]['params'].get('group_id') is None

    def test_fetch_member_data_empty_response(self, service):
        """Test handling of empty member data response."""
        mock_response = {'records': [], 'total_count': 0}
        service.rest_client.fetch_data = Mock(return_value=mock_response)

        result = service.fetch_member_data(group_id='GRP001')

        assert result == []

    def test_fetch_member_data_unexpected_format(self, service):
        """Test handling of unexpected API response format."""
        service.rest_client.fetch_data = Mock(return_value="unexpected string response")

        result = service.fetch_member_data(group_id='GRP001')

        assert result == []

    def test_fetch_member_data_api_exception(self, service):
        """Test handling of API exceptions during fetch."""
        service.rest_client.fetch_data = Mock(side_effect=Exception("API Error"))

        result = service.fetch_member_data(group_id='GRP001')

        assert result == []

    def test_fetch_member_data_removes_pagination_params(self, service):
        """Test that pagination parameters are removed from params."""
        mock_response = {'records': [], 'total_count': 0}
        service.rest_client.fetch_data = Mock(return_value=mock_response)

        params_with_pagination = {'page': 1, 'limit': 100, 'status': 'active'}
        service.fetch_member_data(params=params_with_pagination)

        call_args = service.rest_client.fetch_data.call_args
        assert 'page' not in call_args[1]['params']
        assert 'limit' not in call_args[1]['params']
        assert 'status' in call_args[1]['params']


class TestDataMapping:
    """Test cases for data mapping functionality."""

    def test_map_member_data_complete(self, service):
        """Test mapping complete member data."""
        member = {
            'member_id': 'MEM001',
            'first_name': 'John',
            'last_name': 'Doe',
            'group_id': 'GRP001',
            'email_address': 'john@example.com'
        }

        result = service._map_member_data(member)

        assert result['MEMBER_ID'] == 'MEM001'
        assert result['FIRST_NAME'] == 'John'
        assert result['LAST_NAME'] == 'Doe'
        assert result['GROUP_ID'] == 'GRP001'
        assert result['EMAIL_ADDRESS'] == 'john@example.com'

    def test_map_member_data_missing_optional_fields(self, service):
        """Test mapping member data with missing optional fields."""
        member = {
            'member_id': 'MEM001',
            'first_name': 'John',
            'last_name': 'Doe',
            'group_id': 'GRP001'
        }

        result = service._map_member_data(member)

        assert result['MEMBER_ID'] == 'MEM001'
        assert result['EMAIL_ADDRESS'] == ''

    def test_map_member_data_strips_whitespace(self, service):
        """Test that mapping strips whitespace from values."""
        member = {
            'member_id': '  MEM001  ',
            'first_name': '  John  ',
            'last_name': '  Doe  ',
            'group_id': 'GRP001'
        }

        result = service._map_member_data(member)

        assert result['MEMBER_ID'] == 'MEM001'
        assert result['FIRST_NAME'] == 'John'
        assert result['LAST_NAME'] == 'Doe'

    def test_map_member_data_empty_values(self, service):
        """Test mapping member data with empty values."""
        member = {
            'member_id': '',
            'first_name': '',
            'last_name': '',
            'group_id': ''
        }

        result = service._map_member_data(member)

        assert result['MEMBER_ID'] == ''
        assert result['FIRST_NAME'] == ''



class TestFieldValidation:
    """Test cases for field validation."""

    def test_validate_required_fields_all_present(self, service):
        """Test validation when all required fields are present."""
        member_data = {
            'MEMBER_ID': 'MEM001',
            'FIRST_NAME': 'John',
            'LAST_NAME': 'Doe',
            'GROUP_ID': 'GRP001'
        }

        result = service._validate_required_fields(member_data, 'MEM001')

        assert result is True

    def test_validate_required_fields_missing_field(self, service):
        """Test validation when required field is missing."""
        member_data = {
            'MEMBER_ID': 'MEM001',
            'FIRST_NAME': 'John',
            'LAST_NAME': '',  # Missing required field
            'GROUP_ID': 'GRP001'
        }

        result = service._validate_required_fields(member_data, 'MEM001')

        assert result is False

    def test_validate_required_fields_whitespace_only(self, service):
        """Test validation when required field contains only whitespace."""
        member_data = {
            'MEMBER_ID': 'MEM001',
            'FIRST_NAME': '   ',  # Whitespace only
            'LAST_NAME': 'Doe',
            'GROUP_ID': 'GRP001'
        }

        result = service._validate_required_fields(member_data, 'MEM001')

        assert result is False

    def test_validate_required_fields_optional_missing(self, service):
        """Test validation when optional field is missing."""
        member_data = {
            'MEMBER_ID': 'MEM001',
            'FIRST_NAME': 'John',
            'LAST_NAME': 'Doe',
            'GROUP_ID': 'GRP001',
            'EMAIL_ADDRESS': ''  # Optional field can be empty
        }

        result = service._validate_required_fields(member_data, 'MEM001')

        assert result is True


class TestFilenameGeneration:
    """Test cases for filename generation."""

    def test_generate_filename_with_date(self, service):
        """Test filename generation with date."""
        date_str = '20240115'

        filename = service._generate_filename(date_str)

        assert filename == 'NOMI_IDCard_20240115.txt'

    def test_generate_filename_different_dates(self, service):
        """Test filename generation with different dates."""
        test_dates = ['20240101', '20241231', '20230615']

        for date_str in test_dates:
            filename = service._generate_filename(date_str)
            assert date_str in filename
            assert filename.endswith('.txt')


class TestFileGeneration:
    """Test cases for file generation."""

    def test_generate_file_success(self, service, sample_member_data, tmp_path):
        """Test successful file generation."""
        output_path = str(tmp_path / "test_output.txt")

        result = service.generate_file(sample_member_data, output_path)

        assert result == output_path
        assert os.path.exists(output_path)

        # Verify file content
        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()
            assert 'FIRST_NAME' in content  # Header
            assert 'John' in content  # Data
            assert 'Jane' in content  # Data

    def test_generate_file_with_header(self, service, sample_member_data, tmp_path):
        """Test file generation includes header."""
        output_path = str(tmp_path / "test_output.txt")

        service.generate_file(sample_member_data, output_path)

        with open(output_path, 'r', encoding='utf-8') as f:
            first_line = f.readline().strip()
            assert 'FIRST_NAME' in first_line
            assert 'LAST_NAME' in first_line
            assert 'MEMBER_ID' in first_line

    def test_generate_file_pipe_delimiter(self, service, sample_member_data, tmp_path):
        """Test file generation uses pipe delimiter."""
        output_path = str(tmp_path / "test_output.txt")

        service.generate_file(sample_member_data, output_path)

        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()
            assert '|' in content

    def test_generate_file_empty_data(self, service, tmp_path):
        """Test file generation with empty member data."""
        output_path = str(tmp_path / "test_output.txt")

        result = service.generate_file([], output_path)

        assert result == output_path
        assert os.path.exists(output_path)

        # Should only have header
        with open(output_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            assert len(lines) == 1  # Only header

    def test_generate_file_skips_invalid_members(self, service, tmp_path):
        """Test file generation skips members with missing required fields."""
        invalid_member_data = [
            {
                'member_id': 'MEM001',
                'first_name': 'John',
                'last_name': 'Doe',
                'group_id': 'GRP001'
            },
            {
                'member_id': 'MEM002',
                'first_name': '',  # Missing required field
                'last_name': 'Smith',
                'group_id': 'GRP001'
            }
        ]
        output_path = str(tmp_path / "test_output.txt")

        result = service.generate_file(invalid_member_data, output_path)

        assert result == output_path
        with open(output_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            assert len(lines) == 2  # Header + 1 valid member

    def test_generate_file_handles_none_values(self, service, tmp_path):
        """Test file generation handles None values correctly."""
        member_data = [
            {
                'member_id': 'MEM001',
                'first_name': 'John',
                'last_name': 'Doe',
                'group_id': 'GRP001',
                'email_address': None
            }
        ]
        output_path = str(tmp_path / "test_output.txt")

        result = service.generate_file(member_data, output_path)

        assert result == output_path



class TestHelperMethods:
    """Test cases for refactored helper methods."""

    def test_prepare_file_generation(self, service, tmp_path):
        """Test _prepare_file_generation creates directory and generates filename."""
        output_dir = str(tmp_path / "test_output")

        filename, local_file_path = service._prepare_file_generation(output_dir)

        assert os.path.exists(output_dir)
        assert filename.startswith('NOMI_IDCard_')
        assert filename.endswith('.txt')
        assert output_dir in local_file_path
        assert filename in local_file_path

    def test_fetch_and_validate_members_with_data(self, service, sample_member_data):
        """Test _fetch_and_validate_members returns data when members exist."""
        service.rest_client.fetch_data = Mock(return_value={'records': sample_member_data, 'total_count': 2})

        result = service._fetch_and_validate_members('GRP001', {})

        assert result is not None
        assert len(result) == 2

    def test_fetch_and_validate_members_no_data(self, service):
        """Test _fetch_and_validate_members returns None when no members exist."""
        service.rest_client.fetch_data = Mock(return_value={'records': [], 'total_count': 0})

        result = service._fetch_and_validate_members('GRP001', {})

        assert result is None

    def test_generate_and_validate_file_success(self, service, sample_member_data, tmp_path):
        """Test _generate_and_validate_file returns True on success."""
        output_path = str(tmp_path / "test.txt")

        result = service._generate_and_validate_file(sample_member_data, output_path)

        assert result is True
        assert os.path.exists(output_path)

    def test_generate_and_validate_file_failure(self, service, sample_member_data, tmp_path):
        """Test _generate_and_validate_file returns False on failure."""
        # Use invalid path to cause failure
        output_path = "/invalid/path/test.txt"

        result = service._generate_and_validate_file(sample_member_data, output_path)

        assert result is False

    def test_log_upload_result_success(self, service):
        """Test _log_upload_result logs success message."""
        with patch('app.services.nomi_idcard_service.logger') as mock_logger:
            service._log_upload_result('S3', True)
            mock_logger.info.assert_called_once()
            assert 'S3' in str(mock_logger.info.call_args)
            assert 'successful' in str(mock_logger.info.call_args)

    def test_log_upload_result_failure(self, service):
        """Test _log_upload_result logs failure message."""
        with patch('app.services.nomi_idcard_service.logger') as mock_logger:
            service._log_upload_result('SFTP', False)
            mock_logger.warning.assert_called_once()
            assert 'SFTP' in str(mock_logger.warning.call_args)
            assert 'failed' in str(mock_logger.warning.call_args)

    def test_cleanup_local_file_success(self, service, tmp_path):
        """Test _cleanup_local_file removes file successfully."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        service._cleanup_local_file(str(test_file))

        assert not os.path.exists(test_file)

    def test_cleanup_local_file_not_exists(self, service):
        """Test _cleanup_local_file handles non-existent file."""
        # Should not raise exception
        service._cleanup_local_file("/nonexistent/file.txt")

    def test_handle_file_delivery_local_environment(self, service, tmp_path):
        """Test _handle_file_delivery in local environment."""
        service.api_env = 'local'
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        with patch('app.services.nomi_idcard_service.logger') as mock_logger:
            service._handle_file_delivery(str(test_file), "test.txt")
            mock_logger.info.assert_called()
            assert 'Local environment' in str(mock_logger.info.call_args)

    def test_handle_file_delivery_non_local_environment(self, service, tmp_path):
        """Test _handle_file_delivery in non-local environment."""
        service.api_env = 'production'
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        with patch.object(service, '_handle_file_uploads') as mock_uploads:
            service._handle_file_delivery(str(test_file), "test.txt")
            mock_uploads.assert_called_once_with(str(test_file), "test.txt")


class TestS3Upload:
    """Test cases for S3 upload functionality."""

    def test_upload_to_s3_success(self, service, tmp_path):
        """Test successful S3 upload."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        with patch('app.services.nomi_idcard_service.S3Utils') as mock_s3:
            mock_s3_instance = Mock()
            mock_s3_instance.upload_file_with_metadata.return_value = "s3://bucket/key"
            mock_s3.return_value = mock_s3_instance

            result = service._upload_to_s3(str(test_file), "test.txt")

            assert result is True
            mock_s3_instance.upload_file_with_metadata.assert_called_once()

    def test_upload_to_s3_no_bucket(self, service, tmp_path):
        """Test S3 upload when bucket is not configured."""
        service.s3_bucket = None
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        result = service._upload_to_s3(str(test_file), "test.txt")

        assert result is False

    def test_upload_to_s3_exception(self, service, tmp_path):
        """Test S3 upload handles exceptions."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        with patch('app.services.nomi_idcard_service.S3Utils') as mock_s3:
            mock_s3.side_effect = Exception("S3 Error")

            result = service._upload_to_s3(str(test_file), "test.txt")

            assert result is False


class TestSFTPUpload:
    """Test cases for SFTP upload functionality."""

    def test_upload_to_sftp_success(self, service, tmp_path):
        """Test successful SFTP upload."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        mock_sftp_client = Mock()
        service.sftp_client = mock_sftp_client

        with patch('app.services.nomi_idcard_service.get_vendor_sftp_config') as mock_config:
            mock_config.return_value = {
                'sftp_settings': {
                    'remote_directory': '/test/dir',
                    'remote_directory_prod': '/prod/dir'
                }
            }

            result = service.upload_to_sftp(str(test_file), "test.txt")

            assert result is True
            mock_sftp_client.upload_file.assert_called_once()

    def test_upload_to_sftp_initializes_client(self, service, tmp_path):
        """Test SFTP upload initializes client if not present."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")
        service.sftp_client = None

        mock_sftp = Mock()

        with patch.object(service, '_initialize_sftp_client') as mock_init:
            # Set the sftp_client after initialization is called
            def set_sftp_client():
                service.sftp_client = mock_sftp
            mock_init.side_effect = set_sftp_client

            with patch('app.services.nomi_idcard_service.get_vendor_sftp_config') as mock_config:
                mock_config.return_value = {
                    'sftp_settings': {
                        'remote_directory': '/test/dir'
                    }
                }

                service.upload_to_sftp(str(test_file), "test.txt")

                mock_init.assert_called_once()


    def test_upload_to_sftp_exception(self, service, tmp_path):
        """Test SFTP upload handles exceptions."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        with patch('app.services.nomi_idcard_service.get_vendor_sftp_config') as mock_config:
            mock_config.side_effect = SFTPError("SFTP Error")

            result = service.upload_to_sftp(str(test_file), "test.txt")

            assert result is False


class TestProcessIDCardFile:
    """Test cases for the main process_idcard_file method."""

    def test_process_idcard_file_success_local(self, service, sample_member_data, tmp_path):
        """Test successful ID card file processing in local environment."""
        service.api_env = 'local'
        output_dir = str(tmp_path)

        service.rest_client.fetch_data = Mock(return_value={
            'records': sample_member_data,
            'total_count': 2
        })

        result = service.process_idcard_file(
            group_id='GRP001',
            api_params=None,
            output_dir=output_dir
        )

        assert result is True
        # Verify file was created
        files = list(Path(output_dir).glob("*.txt"))
        assert len(files) == 1

    def test_process_idcard_file_success_production(self, service, sample_member_data, tmp_path):
        """Test successful ID card file processing in production environment."""
        service.api_env = 'production'
        output_dir = str(tmp_path)

        service.rest_client.fetch_data = Mock(return_value={
            'records': sample_member_data,
            'total_count': 2
        })

        with patch.object(service, '_upload_to_s3', return_value=True):
            with patch.object(service, 'upload_to_sftp', return_value=True):
                result = service.process_idcard_file(
                    group_id='GRP001',
                    api_params=None,
                    output_dir=output_dir
                )

        assert result is True

    def test_process_idcard_file_no_members(self, service, tmp_path):
        """Test processing when no members are found."""
        output_dir = str(tmp_path)

        service.rest_client.fetch_data = Mock(return_value={
            'records': [],
            'total_count': 0
        })

        result = service.process_idcard_file(
            group_id='GRP001',
            output_dir=output_dir
        )

        assert result is True
        # No file should be created
        files = list(Path(output_dir).glob("*.txt"))
        assert len(files) == 0

    def test_process_idcard_file_generation_failure(self, service, sample_member_data, tmp_path):
        """Test processing when file generation fails."""
        service.rest_client.fetch_data = Mock(return_value={
            'records': sample_member_data,
            'total_count': 2
        })

        with patch.object(service, 'generate_file', return_value=None):
            result = service.process_idcard_file(
                group_id='GRP001',
                output_dir=str(tmp_path)
            )

        assert result is False

    def test_process_idcard_file_with_api_params(self, service, sample_member_data, tmp_path):
        """Test processing with custom API parameters."""
        service.api_env = 'local'
        output_dir = str(tmp_path)

        service.rest_client.fetch_data = Mock(return_value={
            'records': sample_member_data,
            'total_count': 2
        })

        custom_params = {'status': 'active', 'date_from': '2024-01-01'}
        result = service.process_idcard_file(
            group_id='GRP001',
            api_params=custom_params,
            output_dir=output_dir
        )

        assert result is True

    def test_process_idcard_file_exception_handling(self, service, tmp_path):
        """Test exception handling in process_idcard_file.

        Note: fetch_member_data catches exceptions and returns empty list,
        which is treated as 'no members found' and returns True.
        To test actual exception handling, we need to mock a method that
        doesn't catch exceptions.
        """
        # Mock _prepare_file_generation to raise an exception
        with patch.object(service, '_prepare_file_generation', side_effect=Exception("File Error")):
            result = service.process_idcard_file(
                group_id='GRP001',
                output_dir=str(tmp_path)
            )

            assert result is False

    def test_process_idcard_file_uploads_and_cleanup(self, service, sample_member_data, tmp_path):
        """Test that file is uploaded and cleaned up in non-local environment."""
        service.api_env = 'production'
        output_dir = str(tmp_path)

        service.rest_client.fetch_data = Mock(return_value={
            'records': sample_member_data,
            'total_count': 2
        })

        with patch.object(service, '_upload_to_s3', return_value=True) as mock_s3:
            with patch.object(service, 'upload_to_sftp', return_value=True) as mock_sftp:
                result = service.process_idcard_file(
                    group_id='GRP001',
                    output_dir=output_dir
                )

        assert result is True
        mock_s3.assert_called_once()
        mock_sftp.assert_called_once()

        # File should be cleaned up after successful upload
        files = list(Path(output_dir).glob("*.txt"))
        assert len(files) == 0

    def test_process_idcard_file_partial_upload_success(self, service, sample_member_data, tmp_path):
        """Test processing when only one upload succeeds."""
        service.api_env = 'production'
        output_dir = str(tmp_path)

        service.rest_client.fetch_data = Mock(return_value={
            'records': sample_member_data,
            'total_count': 2
        })

        with patch.object(service, '_upload_to_s3', return_value=True):
            with patch.object(service, 'upload_to_sftp', return_value=False):
                result = service.process_idcard_file(
                    group_id='GRP001',
                    output_dir=output_dir
                )

        assert result is True
        # File should still be cleaned up if at least one upload succeeded
        files = list(Path(output_dir).glob("*.txt"))
        assert len(files) == 0


class TestRunNomiIDCardJob:
    """Test cases for the run_nomi_idcard_job function."""

    def test_run_nomi_idcard_job_success(self, temp_config_file):
        """Test successful execution of run_nomi_idcard_job."""
        with patch.dict(os.environ, {
            'API_ENV': 'local',
            'COREAPI_BASE_URL': 'http://test.com',
            'S3_BUCKET': 'test-bucket'
        }):
            with patch('app.services.nomi_idcard_service.SecretsManagerUtils'):
                with patch('app.services.nomi_idcard_service.RestClient'):
                    with patch('app.services.nomi_idcard_service.NomiIDCardService') as mock_service_class:
                        mock_service = Mock()
                        mock_service.process_idcard_file.return_value = True
                        mock_service_class.return_value = mock_service

                        result = run_nomi_idcard_job(group_id='GRP001')

                        assert result is True
                        mock_service.process_idcard_file.assert_called_once()

    def test_run_nomi_idcard_job_no_group_id(self, temp_config_file):
        """Test run_nomi_idcard_job without group_id."""
        with patch.dict(os.environ, {
            'API_ENV': 'local',
            'COREAPI_BASE_URL': 'http://test.com'
        }):
            with patch('app.services.nomi_idcard_service.SecretsManagerUtils'):
                with patch('app.services.nomi_idcard_service.RestClient'):
                    with patch('app.services.nomi_idcard_service.NomiIDCardService') as mock_service_class:
                        mock_service = Mock()
                        mock_service.process_idcard_file.return_value = True
                        mock_service_class.return_value = mock_service

                        result = run_nomi_idcard_job()

                        assert result is True
                        call_args = mock_service.process_idcard_file.call_args
                        assert call_args.kwargs['group_id'] is None


class TestIntegration:
    """Integration tests for NomiIDCardService."""

    def test_module_imports(self):
        """Test that all required imports work correctly."""
        try:
            from app.services.nomi_idcard_service import (
                NomiIDCardService,
                run_nomi_idcard_job
            )
            assert callable(NomiIDCardService)
            assert callable(run_nomi_idcard_job)
        except ImportError as e:
            pytest.fail(f"Import error: {e}")

    def test_end_to_end_local_environment(self, service, sample_member_data, tmp_path):
        """Test end-to-end processing in local environment."""
        service.api_env = 'local'
        output_dir = str(tmp_path)

        service.rest_client.fetch_data = Mock(return_value={
            'records': sample_member_data,
            'total_count': 2
        })

        result = service.process_idcard_file(
            group_id='GRP001',
            output_dir=output_dir
        )

        assert result is True

        # Verify file was created with correct content
        files = list(Path(output_dir).glob("*.txt"))
        assert len(files) == 1

        with open(files[0], 'r', encoding='utf-8') as f:
            content = f.read()
            assert 'FIRST_NAME' in content
            assert 'John' in content
            assert 'Jane' in content
            assert '|' in content


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=app.services.nomi_idcard_service', '--cov-report=term-missing'])

