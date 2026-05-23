"""
Comprehensive test cases for NOMI Payment Service.

This module tests the NomiPaymentService class including:
- Service initialization
- Payment data fetching with pagination
- Environment-specific file upload routing
- SFTP and S3 upload functionality
- End-to-end processing
"""

import os
import tempfile
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, call

import pytest

from app.services.nomi_payment_service import NomiPaymentService
from app.utils.sftp_util import SFTPError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def service():
    """Create a NomiPaymentService instance with mocked dependencies."""
    with patch.dict(os.environ, {
        'API_ENV': 'local',
        'COREAPI_BASE_URL': 'http://test-api.com',
        'S3_BUCKET': 'test-bucket',
    }):
        with patch('app.services.nomi_payment_service.SecretsManagerUtils'):
            with patch('app.services.nomi_payment_service.RestClient'):
                with patch('app.services.nomi_payment_service.NomiPaymentGenerator'):
                    return NomiPaymentService()


@pytest.fixture
def mock_vendor_config():
    """Mock vendor SFTP configuration for nomi-idcard."""
    return {
        'secret_name': 'qualexa/sftp/nomi-card-id/config',
        'secret_keys': {
            'host': 'host',
            'username': 'username',
            'private_key': 'privateKey',
            'password': '',
        },
        'sftp_settings': {
            'payments': {
                'remote_directory': '/testing/qualexa_test/inbound/payments',
                'remote_directory_prod': '/qualexa/inbound/payments',
            }
        },
    }


@pytest.fixture
def sample_payment_data():
    """Minimal set of payment records used across tests."""
    return [
        {'RECORD_TYPE': 'PAY', 'KEY': 'PAY001', 'PAYEE_NAME': 'Test Provider'},
        {
            'RECORD_TYPE': 'CLP',
            'KEY': 'CLP001',
            'CLAIM_ID': 'CLM001',
            'TOTAL_BILLED_AMOUNT': '15000',
            'TOTAL_ALLOWED_AMOUNT': '12000',
            'TOTAL_PAYMENT_AMOUNT': '10000',
        },
        {'RECORD_TYPE': 'SVC', 'KEY': 'SVC001', 'CLAIM_ID': 'CLM001'},
    ]


@pytest.fixture
def single_page_api_response(sample_payment_data):
    """API response representing a single page of results."""
    return {
        'data': sample_payment_data,
        'pagination': {'total': 3, 'total_pages': 1, 'limit': 1000},
    }


# ---------------------------------------------------------------------------
# TestNomiPaymentServiceInitialization
# ---------------------------------------------------------------------------

class TestNomiPaymentServiceInitialization:
    """Test cases for service initialization."""

    def test_init_default_config_path(self):
        """Service sets the default layout config path when none is provided."""
        with patch.dict(os.environ, {'API_ENV': 'local', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.nomi_payment_service.SecretsManagerUtils'):
                with patch('app.services.nomi_payment_service.RestClient'):
                    with patch('app.services.nomi_payment_service.NomiPaymentGenerator'):
                        svc = NomiPaymentService()
                        assert 'nomi_payment_layout.json' in svc.config_path

    def test_init_custom_config_path(self):
        """Service respects a caller-supplied config path."""
        with patch.dict(os.environ, {'API_ENV': 'local', 'COREAPI_BASE_URL': 'http://test.com'}):
            with patch('app.services.nomi_payment_service.SecretsManagerUtils'):
                with patch('app.services.nomi_payment_service.RestClient'):
                    with patch('app.services.nomi_payment_service.NomiPaymentGenerator'):
                        svc = NomiPaymentService(config_path='custom/path.json')
                        assert svc.config_path == 'custom/path.json'

    def test_init_reads_api_env(self, service):
        """api_env is populated from the API_ENV environment variable."""
        assert service.api_env == 'local'

    def test_init_reads_s3_bucket(self, service):
        """s3_bucket is populated from the S3_BUCKET environment variable."""
        assert service.s3_bucket == 'test-bucket'

    def test_init_sftp_client_is_none(self, service):
        """sftp_client starts as None before first SFTP operation."""
        assert service.sftp_client is None

    def test_init_production_env(self):
        """Default api_env falls back to 'production' when env var is absent."""
        env = {k: v for k, v in os.environ.items() if k != 'API_ENV'}
        with patch.dict(os.environ, env, clear=True):
            with patch('app.services.nomi_payment_service.SecretsManagerUtils'):
                with patch('app.services.nomi_payment_service.RestClient'):
                    with patch('app.services.nomi_payment_service.NomiPaymentGenerator'):
                        svc = NomiPaymentService()
                        assert svc.api_env == 'production'




# ---------------------------------------------------------------------------
# TestInitializeFetchParams
# ---------------------------------------------------------------------------

class TestInitializeFetchParams:
    """Test cases for _initialize_fetch_params."""

    def test_returns_default_limit_when_params_none(self, service):
        result = service._initialize_fetch_params(None)
        assert result['limit'] == 1000

    def test_preserves_existing_limit(self, service):
        result = service._initialize_fetch_params({'limit': 500})
        assert result['limit'] == 500

    def test_preserves_extra_params(self, service):
        result = service._initialize_fetch_params({'group_id': 'GRP001'})
        assert result['group_id'] == 'GRP001'
        assert result['limit'] == 1000


# ---------------------------------------------------------------------------
# TestIsLastPage
# ---------------------------------------------------------------------------

class TestIsLastPage:
    """Test cases for _is_last_page."""

    def test_current_page_equals_total_pages(self, service):
        assert service._is_last_page(3, 3, ['r'] * 10, 1000) is True

    def test_current_page_exceeds_total_pages(self, service):
        assert service._is_last_page(5, 3, ['r'] * 10, 1000) is True

    def test_records_less_than_limit_is_last(self, service):
        assert service._is_last_page(1, 5, ['r'] * 50, 1000) is True

    def test_full_page_not_last(self, service):
        assert service._is_last_page(1, 5, ['r'] * 1000, 1000) is False


# ---------------------------------------------------------------------------
# TestFetchSinglePage
# ---------------------------------------------------------------------------

class TestFetchSinglePage:
    """Test cases for _fetch_single_page."""

    def test_returns_dict_on_success(self, service, single_page_api_response):
        service.rest_client.fetch_data = Mock(return_value=single_page_api_response)
        result = service._fetch_single_page({'limit': 1000}, 1)
        assert isinstance(result, dict)
        assert 'data' in result

    def test_sets_page_param(self, service, single_page_api_response):
        service.rest_client.fetch_data = Mock(return_value=single_page_api_response)
        params = {'limit': 1000}
        service._fetch_single_page(params, 7)
        assert params['page'] == 7

    def test_returns_none_for_non_dict_response(self, service):
        service.rest_client.fetch_data = Mock(return_value="unexpected string")
        result = service._fetch_single_page({'limit': 1000}, 1)
        assert result is None

    def test_returns_none_for_list_response(self, service):
        service.rest_client.fetch_data = Mock(return_value=[{'a': 1}])
        result = service._fetch_single_page({'limit': 1000}, 1)
        assert result is None


# ---------------------------------------------------------------------------
# TestFetchPaymentData
# ---------------------------------------------------------------------------

class TestFetchPaymentData:
    """Test cases for fetch_payment_data (pagination logic)."""

    def test_fetch_single_page_success(self, service, single_page_api_response, sample_payment_data):
        service.rest_client.fetch_data = Mock(return_value=single_page_api_response)
        result = service.fetch_payment_data('2026-03-20')
        assert len(result) == len(sample_payment_data)

    def test_fetch_multiple_pages(self, service, sample_payment_data):
        page1 = {
            'data': sample_payment_data,
            'pagination': {'total': 6, 'total_pages': 2, 'limit': 3},
        }
        page2 = {
            'data': sample_payment_data,
            'pagination': {'total': 6, 'total_pages': 2, 'limit': 3},
        }
        service.rest_client.fetch_data = Mock(side_effect=[page1, page2])
        result = service.fetch_payment_data('2026-03-20')
        assert len(result) == len(sample_payment_data) * 2

    def test_empty_response_returns_empty_list(self, service):
        service.rest_client.fetch_data = Mock(
            return_value={'data': [], 'pagination': {'total': 0, 'total_pages': 0, 'limit': 1000}}
        )
        result = service.fetch_payment_data('2026-03-20')
        assert result == []

    def test_none_response_breaks_loop(self, service):
        service.rest_client.fetch_data = Mock(return_value="bad")
        result = service.fetch_payment_data('2026-03-20')
        assert result == []

    def test_api_exception_returns_empty_list(self, service):
        service.rest_client.fetch_data = Mock(side_effect=Exception("API error"))
        result = service.fetch_payment_data('2026-03-20')
        assert result == []

    def test_paid_date_param_forwarded_when_provided(self, service, single_page_api_response):
        service.rest_client.fetch_data = Mock(return_value=single_page_api_response)
        service.fetch_payment_data('2026-03-20')
        call_args = service.rest_client.fetch_data.call_args
        params = call_args[1]['params']
        assert params['paid_date'] == '2026-03-20'

    def test_paid_date_omitted_when_none(self, service, single_page_api_response):
        service.rest_client.fetch_data = Mock(return_value=single_page_api_response)
        service.fetch_payment_data()
        call_args = service.rest_client.fetch_data.call_args
        params = call_args[1]['params']
        assert 'paid_date' not in params

    def test_additional_params_forwarded(self, service, single_page_api_response):
        service.rest_client.fetch_data = Mock(return_value=single_page_api_response)
        service.fetch_payment_data('2026-03-20', params={'group_id': 'G1'})
        call_args = service.rest_client.fetch_data.call_args
        assert call_args[1]['params']['group_id'] == 'G1'



# ---------------------------------------------------------------------------
# TestGenerateFilePath
# ---------------------------------------------------------------------------

class TestGenerateFilePath:
    """Test cases for _generate_file_path."""

    def test_creates_output_directory(self, service, tmp_path):
        new_dir = str(tmp_path / "sub" / "dir")
        service.generator.generate_filename = Mock(return_value='TPA0001_20260101_120000_001.txt')
        service._generate_file_path(new_dir)
        assert Path(new_dir).exists()

    def test_returns_tuple_of_path_and_filename(self, service, tmp_path):
        fname = 'TPA0001_20260101_120000_001.txt'
        service.generator.generate_filename = Mock(return_value=fname)
        file_path, filename = service._generate_file_path(str(tmp_path))
        assert filename == fname
        assert fname in file_path


# ---------------------------------------------------------------------------
# TestInitializeSftpClient
# ---------------------------------------------------------------------------

class TestInitializeSftpClient:
    """Test cases for _initialize_sftp_client."""

    def test_success(self, service, mock_vendor_config):
        mock_sftp = Mock()
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            with patch('app.services.nomi_payment_service.create_sftp_client_from_vendor_config',
                       return_value=mock_sftp):
                service.secrets_manager.get_secret = Mock(return_value={'host': 'h', 'username': 'u'})
                service._initialize_sftp_client()
                assert service.sftp_client is mock_sftp
                mock_sftp.connect.assert_called_once()

    def test_raises_when_no_vendor_config(self, service):
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config', return_value=None):
            with pytest.raises(Exception):
                service._initialize_sftp_client()

    def test_raises_when_no_secrets(self, service, mock_vendor_config):
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            service.secrets_manager.get_secret = Mock(return_value=None)
            with pytest.raises(Exception):
                service._initialize_sftp_client()

    def test_raises_on_create_client_error(self, service, mock_vendor_config):
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            with patch('app.services.nomi_payment_service.create_sftp_client_from_vendor_config',
                       side_effect=SFTPError("Connection failed")):
                service.secrets_manager.get_secret = Mock(return_value={'host': 'h'})
                with pytest.raises(Exception):
                    service._initialize_sftp_client()


# ---------------------------------------------------------------------------
# TestUploadToS3
# ---------------------------------------------------------------------------

class TestUploadToS3:
    """Test cases for _upload_to_s3."""

    def test_success(self, service, tmp_path):
        test_file = tmp_path / "payment.txt"
        test_file.write_text("test")
        with patch('app.services.nomi_payment_service.S3Utils') as mock_s3_cls:
            mock_s3 = Mock()
            mock_s3.upload_file_with_metadata.return_value = 's3://bucket/key'
            mock_s3_cls.return_value = mock_s3
            result = service._upload_to_s3(str(test_file), 'payment.txt')
            assert result is True
            mock_s3.upload_file_with_metadata.assert_called_once()

    def test_no_bucket_returns_false(self, service, tmp_path):
        service.s3_bucket = None
        result = service._upload_to_s3(str(tmp_path / "f.txt"), "f.txt")
        assert result is False

    def test_exception_returns_false(self, service, tmp_path):
        with patch('app.services.nomi_payment_service.S3Utils', side_effect=Exception("S3 fail")):
            result = service._upload_to_s3(str(tmp_path / "f.txt"), "f.txt")
            assert result is False

    def test_s3_key_uses_nomi_payment_prefix(self, service, tmp_path):
        test_file = tmp_path / "payment.txt"
        test_file.write_text("test")
        with patch('app.services.nomi_payment_service.S3Utils') as mock_s3_cls:
            mock_s3 = Mock()
            mock_s3.upload_file_with_metadata.return_value = 'ok'
            mock_s3_cls.return_value = mock_s3
            service._upload_to_s3(str(test_file), 'payment.txt')
            call_kwargs = mock_s3.upload_file_with_metadata.call_args[1]
            assert call_kwargs['s3_key'].startswith('nomi/payment/')


# ---------------------------------------------------------------------------
# TestCleanupLocalFile
# ---------------------------------------------------------------------------

class TestCleanupLocalFile:
    """Test cases for _cleanup_local_file."""

    def test_removes_existing_file(self, service, tmp_path):
        f = tmp_path / "to_remove.txt"
        f.write_text("content")
        service._cleanup_local_file(str(f))
        assert not f.exists()

    def test_handles_nonexistent_file_gracefully(self, service):
        # Should not raise
        service._cleanup_local_file("/nonexistent/path/file.txt")


# ---------------------------------------------------------------------------
# TestGetSftpRemoteDirectory
# ---------------------------------------------------------------------------

class TestGetSftpRemoteDirectory:
    """Test cases for _get_sftp_remote_directory."""

    def test_dev_env_uses_test_directory(self, service, mock_vendor_config):
        service.api_env = 'development'
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            remote = service._get_sftp_remote_directory()
            assert 'testing' in remote

    def test_local_env_uses_test_directory(self, service, mock_vendor_config):
        service.api_env = 'local'
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            remote = service._get_sftp_remote_directory()
            assert 'testing' in remote

    def test_qa_env_uses_test_directory(self, service, mock_vendor_config):
        service.api_env = 'qa'
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            remote = service._get_sftp_remote_directory()
            assert 'testing' in remote

    def test_production_uses_prod_directory(self, service, mock_vendor_config):
        service.api_env = 'production'
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            remote = service._get_sftp_remote_directory()
            assert 'qualexa/inbound/payments' in remote

    def test_remote_directory_ends_with_slash(self, service, mock_vendor_config):
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            remote = service._get_sftp_remote_directory()
            assert remote.endswith('/')


# ---------------------------------------------------------------------------
# TestUploadToSftp
# ---------------------------------------------------------------------------

class TestUploadToSftp:
    """Test cases for upload_to_sftp."""

    def test_success_with_existing_client(self, service, mock_vendor_config, tmp_path):
        mock_sftp = Mock()
        service.sftp_client = mock_sftp
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            result = service.upload_to_sftp(str(tmp_path / "f.txt"), "f.txt")
            assert result is True
            mock_sftp.upload_file.assert_called_once()

    def test_initializes_client_when_none(self, service, mock_vendor_config, tmp_path):
        service.sftp_client = None
        mock_sftp = Mock()

        def set_client():
            service.sftp_client = mock_sftp

        with patch.object(service, '_initialize_sftp_client', side_effect=set_client):
            with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                       return_value=mock_vendor_config):
                service.upload_to_sftp(str(tmp_path / "f.txt"), "f.txt")
                assert service.sftp_client is mock_sftp

    def test_exception_returns_false(self, service, tmp_path):
        service.sftp_client = None
        with patch.object(service, '_initialize_sftp_client',
                          side_effect=SFTPError("conn error")):
            result = service.upload_to_sftp(str(tmp_path / "f.txt"), "f.txt")
            assert result is False

    def test_remote_path_constructed_correctly(self, service, mock_vendor_config, tmp_path):
        mock_sftp = Mock()
        service.sftp_client = mock_sftp
        with patch('app.services.nomi_payment_service.get_vendor_sftp_config',
                   return_value=mock_vendor_config):
            service.upload_to_sftp(str(tmp_path / "payment.txt"), "payment.txt")
            upload_call = mock_sftp.upload_file.call_args
            remote_path = upload_call[0][1]
            assert remote_path.endswith("payment.txt")


# ---------------------------------------------------------------------------
# TestHandleLocalEnvironment
# ---------------------------------------------------------------------------

class TestHandleLocalEnvironment:
    """Test cases for _handle_local_environment — S3 and SFTP skipped, file kept locally."""

    def test_always_returns_true(self, service, tmp_path):
        result = service._handle_local_environment(str(tmp_path / "f.txt"))
        assert result is True

    def test_does_not_call_s3_upload(self, service, tmp_path):
        with patch.object(service, '_upload_to_s3') as mock_s3:
            service._handle_local_environment(str(tmp_path / "f.txt"))
            mock_s3.assert_not_called()

    def test_does_not_call_sftp_upload(self, service, tmp_path):
        with patch.object(service, 'upload_to_sftp') as mock_sftp:
            service._handle_local_environment(str(tmp_path / "f.txt"))
            mock_sftp.assert_not_called()

    def test_local_file_retained(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        service._handle_local_environment(str(f))
        assert f.exists()


# ---------------------------------------------------------------------------
# TestHandleDevelopmentEnvironment
# ---------------------------------------------------------------------------

class TestHandleDevelopmentEnvironment:
    """Test cases for _handle_development_environment."""

    def test_both_uploads_succeed_returns_true(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        with patch.object(service, '_upload_to_s3', return_value=True):
            with patch.object(service, 'upload_to_sftp', return_value=True):
                result = service._handle_development_environment(str(f), "payment.txt")
                assert result is True

    def test_s3_fails_returns_false(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        with patch.object(service, '_upload_to_s3', return_value=False):
            with patch.object(service, 'upload_to_sftp', return_value=True):
                result = service._handle_development_environment(str(f), "payment.txt")
                assert result is False

    def test_sftp_fails_returns_false(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        with patch.object(service, '_upload_to_s3', return_value=True):
            with patch.object(service, 'upload_to_sftp', return_value=False):
                result = service._handle_development_environment(str(f), "payment.txt")
                assert result is False

    def test_cleans_up_file_when_both_succeed(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        with patch.object(service, '_upload_to_s3', return_value=True):
            with patch.object(service, 'upload_to_sftp', return_value=True):
                service._handle_development_environment(str(f), "payment.txt")
                assert not f.exists()

    def test_file_retained_when_upload_fails(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        with patch.object(service, '_upload_to_s3', return_value=False):
            with patch.object(service, 'upload_to_sftp', return_value=True):
                service._handle_development_environment(str(f), "payment.txt")
                assert f.exists()


# ---------------------------------------------------------------------------
# TestHandleProductionEnvironment
# ---------------------------------------------------------------------------

class TestHandleProductionEnvironment:
    """Test cases for _handle_production_environment."""

    def test_both_uploads_succeed_returns_true(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        with patch.object(service, '_upload_to_s3', return_value=True):
            with patch.object(service, 'upload_to_sftp', return_value=True):
                result = service._handle_production_environment(str(f), "payment.txt")
                assert result is True

    def test_s3_fails_returns_false(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        with patch.object(service, '_upload_to_s3', return_value=False):
            with patch.object(service, 'upload_to_sftp', return_value=True):
                result = service._handle_production_environment(str(f), "payment.txt")
                assert result is False

    def test_sftp_fails_returns_false(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        with patch.object(service, '_upload_to_s3', return_value=True):
            with patch.object(service, 'upload_to_sftp', return_value=False):
                result = service._handle_production_environment(str(f), "payment.txt")
                assert result is False

    def test_cleans_up_file_when_both_succeed(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        with patch.object(service, '_upload_to_s3', return_value=True):
            with patch.object(service, 'upload_to_sftp', return_value=True):
                service._handle_production_environment(str(f), "payment.txt")
                assert not f.exists()

    def test_disconnects_sftp_client(self, service, tmp_path):
        f = tmp_path / "payment.txt"
        f.write_text("data")
        mock_sftp = Mock()
        service.sftp_client = mock_sftp
        with patch.object(service, '_upload_to_s3', return_value=True):
            with patch.object(service, 'upload_to_sftp', return_value=True):
                service._handle_production_environment(str(f), "payment.txt")
                mock_sftp.disconnect.assert_called_once()
                assert service.sftp_client is None


# ---------------------------------------------------------------------------
# TestHandleFileUploadByEnvironment
# ---------------------------------------------------------------------------

class TestHandleFileUploadByEnvironment:
    """Test cases for _handle_file_upload_by_environment routing."""

    def test_routes_local_to_local_handler(self, service, tmp_path):
        service.api_env = 'local'
        with patch.object(service, '_handle_local_environment', return_value=True) as mock_local:
            service._handle_file_upload_by_environment(str(tmp_path / "f.txt"), "f.txt")
            mock_local.assert_called_once()

    def test_routes_development_to_dev_handler(self, service, tmp_path):
        service.api_env = 'development'
        with patch.object(service, '_handle_development_environment', return_value=True) as mock_dev:
            service._handle_file_upload_by_environment(str(tmp_path / "f.txt"), "f.txt")
            mock_dev.assert_called_once()

    def test_routes_qa_to_dev_handler(self, service, tmp_path):
        service.api_env = 'qa'
        with patch.object(service, '_handle_development_environment', return_value=True) as mock_dev:
            service._handle_file_upload_by_environment(str(tmp_path / "f.txt"), "f.txt")
            mock_dev.assert_called_once()

    def test_routes_production_to_prod_handler(self, service, tmp_path):
        service.api_env = 'production'
        with patch.object(service, '_handle_production_environment', return_value=True) as mock_prod:
            service._handle_file_upload_by_environment(str(tmp_path / "f.txt"), "f.txt")
            mock_prod.assert_called_once()

    def test_routes_staging_to_prod_handler(self, service, tmp_path):
        service.api_env = 'staging'
        with patch.object(service, '_handle_production_environment', return_value=True) as mock_prod:
            service._handle_file_upload_by_environment(str(tmp_path / "f.txt"), "f.txt")
            mock_prod.assert_called_once()


# ---------------------------------------------------------------------------
# TestProcessPaymentFile
# ---------------------------------------------------------------------------

class TestProcessPaymentFile:
    """Test cases for the main process_payment_file method."""

    def _mock_generator_success(self, service, filename):
        service.generator.generate_filename = Mock(return_value=filename)
        service.generator.generate_file = Mock(return_value={
            'success': True,
            'filename': filename,
            'total_records': 5,
        })

    def test_success_local_environment(self, service, sample_payment_data, tmp_path):
        fname = 'TPA0001_20260101_120000_001.txt'
        self._mock_generator_success(service, fname)
        service.rest_client.fetch_data = Mock(return_value={
            'data': sample_payment_data,
            'pagination': {'total': 3, 'total_pages': 1, 'limit': 1000},
        })
        with patch.object(service, '_handle_file_upload_by_environment', return_value=True):
            result = service.process_payment_file('2026-03-20', output_dir=str(tmp_path))
            assert result is True

    def test_success_without_paid_date(self, service, sample_payment_data, tmp_path):
        fname = 'TPA0001_20260101_120000_001.txt'
        self._mock_generator_success(service, fname)
        service.rest_client.fetch_data = Mock(return_value={
            'data': sample_payment_data,
            'pagination': {'total': 3, 'total_pages': 1, 'limit': 1000},
        })
        with patch.object(service, '_handle_file_upload_by_environment', return_value=True):
            result = service.process_payment_file(output_dir=str(tmp_path))
            assert result is True

    def test_no_payment_data_returns_false(self, service, tmp_path):
        fname = 'TPA0001_20260101_120000_001.txt'
        self._mock_generator_success(service, fname)
        service.rest_client.fetch_data = Mock(
            return_value={'data': [], 'pagination': {'total': 0, 'total_pages': 0, 'limit': 1000}}
        )
        result = service.process_payment_file('2026-03-20', output_dir=str(tmp_path))
        assert result is False

    def test_file_generation_failure_returns_false(self, service, sample_payment_data, tmp_path):
        service.generator.generate_filename = Mock(return_value='f.txt')
        service.generator.generate_file = Mock(return_value={'success': False, 'error': 'disk full'})
        service.rest_client.fetch_data = Mock(return_value={
            'data': sample_payment_data,
            'pagination': {'total': 3, 'total_pages': 1, 'limit': 1000},
        })
        result = service.process_payment_file('2026-03-20', output_dir=str(tmp_path))
        assert result is False

    def test_exception_returns_false(self, service, tmp_path):
        service.generator.generate_filename = Mock(side_effect=Exception("unexpected error"))
        result = service.process_payment_file('2026-03-20', output_dir=str(tmp_path))
        assert result is False

    def test_production_uploads_to_s3_and_sftp(self, service, sample_payment_data, tmp_path):
        service.api_env = 'production'
        fname = 'TPA0001_20260101_120000_001.txt'
        self._mock_generator_success(service, fname)
        service.rest_client.fetch_data = Mock(return_value={
            'data': sample_payment_data,
            'pagination': {'total': 3, 'total_pages': 1, 'limit': 1000},
        })
        with patch.object(service, '_upload_to_s3', return_value=True) as mock_s3:
            with patch.object(service, 'upload_to_sftp', return_value=True) as mock_sftp:
                result = service.process_payment_file('2026-03-20', output_dir=str(tmp_path))
                assert result is True
                mock_s3.assert_called_once()
                mock_sftp.assert_called_once()

    def test_development_uploads_to_s3_and_sftp(self, service, sample_payment_data, tmp_path):
        service.api_env = 'development'
        fname = 'TPA0001_20260101_120000_001.txt'
        self._mock_generator_success(service, fname)
        service.rest_client.fetch_data = Mock(return_value={
            'data': sample_payment_data,
            'pagination': {'total': 3, 'total_pages': 1, 'limit': 1000},
        })
        with patch.object(service, '_upload_to_s3', return_value=True) as mock_s3:
            with patch.object(service, 'upload_to_sftp', return_value=True) as mock_sftp:
                result = service.process_payment_file('2026-03-20', output_dir=str(tmp_path))
                assert result is True
                mock_s3.assert_called_once()
                mock_sftp.assert_called_once()


# ---------------------------------------------------------------------------
# TestIntegration
# ---------------------------------------------------------------------------

class TestIntegration:
    """Integration-style tests for NomiPaymentService."""

    def test_module_imports(self):
        """Verify the service can be imported without error."""
        from app.services.nomi_payment_service import NomiPaymentService
        assert callable(NomiPaymentService)

    def test_service_instantiation_with_real_layout(self):
        """Verify the service can be instantiated using the real layout JSON file."""
        with patch.dict(os.environ, {
            'API_ENV': 'local',
            'COREAPI_BASE_URL': 'http://test-api.com',
        }):
            with patch('app.services.nomi_payment_service.SecretsManagerUtils'):
                with patch('app.services.nomi_payment_service.RestClient'):
                    svc = NomiPaymentService()
                    assert svc is not None
                    assert svc.generator is not None


if __name__ == '__main__':
    import pytest as _pytest
    _pytest.main([__file__, '-v',
                  '--cov=app.services.nomi_payment_service',
                  '--cov-report=term-missing'])
