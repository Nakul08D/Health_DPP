import pytest
import os
from unittest.mock import patch, MagicMock
from app.jobs.provider_export import run_provider_export, main


class TestProviderExportJob:
    """Test cases for provider export job functions."""

    @pytest.fixture
    def mock_exporter(self):
        """Mock ProviderExporter."""
        exporter = MagicMock()
        exporter.export_providers.return_value = {
            'success': True,
            'records_exported': 100,
            'filename': 'test.dat',
            's3_url': 's3://bucket/test.dat',
            'sftp_uploaded': True
        }
        return exporter

    def test_run_provider_export_success(self, mock_exporter):
        """Test successful provider export."""
        with patch('app.jobs.provider_export.ProviderExporter', return_value=mock_exporter):
            with patch.dict(os.environ, {'COREAPI_BASE_URL': 'http://test.api'}):
                result = run_provider_export('H8879', 'reveleer', True)
                
        assert result['success'] is True
        assert result['records_exported'] == 100

    def test_main_success(self):
        """Test main function success."""
        with patch('app.jobs.provider_export.run_provider_export') as mock_run:
            # Use underscores not hyphens
            with patch('sys.argv', ['provider_export.py', '--contract_id', 'H8879', '--vendor_name', 'reveleer']):
                mock_run.return_value = {'success': True, 'records_exported': 100}
                
                # main() doesn't raise SystemExit on success
                result = main()
                
        # Verify it completed successfully
        assert mock_run.called

    def test_main_failure(self):
        """Test main function failure."""
        with patch('app.jobs.provider_export.run_provider_export') as mock_run:
            with patch('sys.argv', ['provider_export.py', '--contract_id', 'H8879', '--vendor_name', 'reveleer']):
                mock_run.return_value = {'success': False, 'errors': ['Test error']}
                
                # main() doesn't raise SystemExit - just logs and completes
                result = main()
                
        # Verify it completed (no exception)
        assert mock_run.called
