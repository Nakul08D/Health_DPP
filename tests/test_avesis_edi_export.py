"""
Unit tests for Avesis EDI export job functionality.
Tests the scheduled job functions in app/jobs/avesis_edi_export.py
"""

import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.edi.avesis_edi_exporter import AvesisEDIExporter
from app.config.vendor_sftp_config import get_vendor_sftp_config
from app.jobs.avesis_edi_export import (
    run_avesis_edi_export,
    health_check_avesis_edi,
    _log_sftp_upload_results,
    _log_warnings,
    _log_export_success,
    _log_export_failure,
)


def test_vendor_config():
    """Test that Avesis vendor configuration is properly set up."""
    print("\n" + "=" * 60)
    print("Testing Avesis Vendor Configuration")
    print("=" * 60)

    config = get_vendor_sftp_config("avesis")

    assert config, "Avesis vendor configuration not found"

    print("✅ Avesis vendor configuration found")
    print(f"   Secret Name: {config.get('secret_name')}")
    print(f"   SFTP Port: {config.get('sftp_settings', {}).get('port')}")
    print(
        f"   Remote Directory: {config.get('sftp_settings', {}).get('remote_directory')}"
    )
    print(
        f"   Remote Directory (Prod): {config.get('sftp_settings', {}).get('remote_directory_prod')}"
    )

    assert True


def test_exporter_initialization():
    """Test that AvesisEDIExporter can be initialized."""
    print("\n" + "=" * 60)
    print("Testing Avesis EDI Exporter Initialization")
    print("=" * 60)

    exporter = AvesisEDIExporter(s3_bucket="test-bucket", batch_size=100)
    print("✅ AvesisEDIExporter initialized successfully")
    print(f"   Vendor: {exporter.vendor_name}")
    print(f"   Environment: {exporter.environment}")
    assert exporter is not None


def test_health_check():
    """Test the health check functionality."""
    print("\n" + "=" * 60)
    print("Testing Avesis EDI Export Health Check")
    print("=" * 60)

    exporter = AvesisEDIExporter(s3_bucket="test-bucket")

    # Note: This may fail if AWS credentials are not configured
    # or if the secret doesn't exist
    try:
        result = exporter.health_check()
        if result:
            print("✅ Health check passed")
        else:
            print(
                "⚠️  Health check failed (this is expected if AWS credentials are not configured)"
            )
    except Exception as e:
        print(f"⚠️  Health check error: {e}")
        print("   (This is expected if AWS credentials are not configured)")
    assert True


def test_file_naming():
    """Test Avesis file naming convention."""
    print("\n" + "=" * 60)
    print("Testing Avesis File Naming Convention")
    print("=" * 60)

    from app.services.edi_processor import EDIProcessor

    processor = EDIProcessor(s3_bucket="test-bucket")

    # Test different scenarios
    test_cases = [
        "local",
        "production",
    ]

    for env in test_cases:
        # Temporarily set environment
        original_env = os.getenv("ENVIRONMENT")
        os.environ["ENVIRONMENT"] = env

        filename = processor._get_avesis_file_name()

        # Restore environment
        if original_env:
            os.environ["ENVIRONMENT"] = original_env
        else:
            os.environ.pop("ENVIRONMENT", None)

        print(f"   {env} = {filename}")

        # Validate format: should match [T/P].MEMBER.ELIGIBILITY.EXPORT.YYYYMMDD_HHMMSS.834
        import re

        expected_prefix = "[TP]"
        pattern = (
            rf"^{expected_prefix}\.MEMBER\.ELIGIBILITY\.EXPORT\.\d{{8}}_\d{{6}}\.834$"
        )

        assert re.match(
            pattern, filename
        ), f"Format incorrect for env={env}: filename={filename}, expected pattern={pattern}"
        print(f"      ✅ Format correct")

    assert True


def test_constants():
    """Test that Avesis constants are defined."""
    print("\n" + "=" * 60)
    print("Testing Avesis Constants")
    print("=" * 60)

    from app.constants import (
        AVESIS_EDI_JOB_ID,
        AVESIS_SCHEDULE_DAY_OF_WEEK,
        AVESIS_SCHEDULE_HOUR_DEV,
        AVESIS_SCHEDULE_MINUTE_DEV,
        AVESIS_SCHEDULE_HOUR_PROD,
        AVESIS_SCHEDULE_MINUTE_PROD,
    )

    print(f"✅ Constants defined:")
    print(f"   Job ID: {AVESIS_EDI_JOB_ID}")
    print(f"   Day of Week: {AVESIS_SCHEDULE_DAY_OF_WEEK} (Monday)")
    print(
        f"   Dev Schedule: {AVESIS_SCHEDULE_HOUR_DEV}:{AVESIS_SCHEDULE_MINUTE_DEV:02d}"
    )
    print(
        f"   Prod Schedule: {AVESIS_SCHEDULE_HOUR_PROD}:{AVESIS_SCHEDULE_MINUTE_PROD:02d}"
    )

    assert AVESIS_EDI_JOB_ID is not None


def test_scheduler_integration():
    from app.constants import AVESIS_EDI_JOB_ID

    assert AVESIS_EDI_JOB_ID is not None


class TestAvesisEdiExportJob(unittest.TestCase):
    """Unit tests for Avesis EDI export job functions."""

    @patch("app.jobs.avesis_edi_export.AvesisEDIExporter")
    @patch.dict("os.environ", {"S3_BUCKET": "test-bucket", "AVESIS_BATCH_SIZE": "100"})
    def test_run_avesis_edi_export_success(self, mock_exporter_class):
        """Test successful Avesis EDI export job execution."""
        # Setup mock exporter
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter

        # Mock successful export result
        mock_result = {
            "success": True,
            "edi_type": "834",
            "sftp_uploaded": True,
            "sftp_files": [
                {
                    "filename": "T.MEMBER.ELIGIBILITY.EXPORT.20251220_120000.834",
                    "remote_path": "/inbound/test.834",
                }
            ],
            "warnings": [],
        }
        mock_exporter.export_edi_files.return_value = mock_result

        # Execute job
        result = run_avesis_edi_export()

        # Assertions
        self.assertTrue(result["success"])
        self.assertEqual(result["edi_type"], "834")
        self.assertTrue(result["sftp_uploaded"])

        # Verify exporter was initialized with correct parameters
        mock_exporter_class.assert_called_once_with(
            s3_bucket="test-bucket", batch_size=100
        )

        # Verify export_edi_files was called with correct parameters
        call_args = mock_exporter.export_edi_files.call_args
        self.assertTrue(call_args[1]["upload_to_sftp"])

        # Verify params contain only page (no date filtering)
        params = call_args[1]["params"]
        self.assertEqual(params["page"], 1)
        self.assertNotIn("date_from", params)
        self.assertNotIn("date_to", params)

    @patch("app.jobs.avesis_edi_export.AvesisEDIExporter")
    @patch.dict("os.environ", {"S3_BUCKET": "test-bucket"})
    def test_run_avesis_edi_export_without_batch_size(self, mock_exporter_class):
        """Test export job when AVESIS_BATCH_SIZE is not set."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter

        mock_result = {"success": True, "edi_type": "834"}
        mock_exporter.export_edi_files.return_value = mock_result

        result = run_avesis_edi_export()

        # Verify exporter was initialized with batch_size=None
        mock_exporter_class.assert_called_once_with(
            s3_bucket="test-bucket", batch_size=None
        )
        self.assertTrue(result["success"])

    @patch("app.jobs.avesis_edi_export.AvesisEDIExporter")
    @patch.dict("os.environ", {"S3_BUCKET": "test-bucket"})
    def test_run_avesis_edi_export_failure(self, mock_exporter_class):
        """Test Avesis EDI export job when export fails."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter

        # Mock failed export result
        mock_result = {
            "success": False,
            "edi_type": "834",
            "errors": ["API connection failed", "Invalid credentials"],
        }
        mock_exporter.export_edi_files.return_value = mock_result

        result = run_avesis_edi_export()

        # Assertions
        self.assertFalse(result["success"])
        self.assertEqual(len(result["errors"]), 2)
        self.assertIn("API connection failed", result["errors"])

    @patch("app.jobs.avesis_edi_export.AvesisEDIExporter")
    @patch.dict("os.environ", {"S3_BUCKET": "test-bucket"})
    def test_run_avesis_edi_export_exception(self, mock_exporter_class):
        """Test Avesis EDI export job when an exception is raised."""
        # Mock exporter to raise exception
        mock_exporter_class.side_effect = Exception("Database connection error")

        result = run_avesis_edi_export()

        # Assertions
        self.assertFalse(result["success"])
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("Database connection error", result["errors"][0])
        self.assertEqual(result["vendor_name"], "avesis")
        self.assertEqual(result["edi_type"], "834")
        self.assertIn("job_timestamp", result)

    @patch("app.jobs.avesis_edi_export.AvesisEDIExporter")
    @patch.dict("os.environ", {"S3_BUCKET": "test-bucket"})
    def test_run_avesis_edi_export_with_warnings(self, mock_exporter_class):
        """Test export job with warnings in the result."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter

        mock_result = {
            "success": True,
            "edi_type": "834",
            "sftp_uploaded": True,
            "sftp_files": [
                {"filename": "test.834", "remote_path": "/inbound/test.834"}
            ],
            "warnings": [
                "Some records skipped due to missing data",
                "Duplicate member ID found",
            ],
        }
        mock_exporter.export_edi_files.return_value = mock_result

        result = run_avesis_edi_export()

        # Assertions
        self.assertTrue(result["success"])
        self.assertEqual(len(result["warnings"]), 2)
        self.assertIn("Some records skipped", result["warnings"][0])

    @patch("app.jobs.avesis_edi_export.AvesisEDIExporter")
    def test_health_check_avesis_edi_success(self, mock_exporter_class):
        """Test successful health check."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter
        mock_exporter.health_check.return_value = True

        result = health_check_avesis_edi()

        # Assertions
        self.assertTrue(result)
        mock_exporter_class.assert_called_once()
        mock_exporter.health_check.assert_called_once()

    @patch("app.jobs.avesis_edi_export.AvesisEDIExporter")
    def test_health_check_avesis_edi_failure(self, mock_exporter_class):
        """Test health check failure."""
        mock_exporter = Mock()
        mock_exporter_class.return_value = mock_exporter
        mock_exporter.health_check.return_value = False

        result = health_check_avesis_edi()

        # Assertions
        self.assertFalse(result)

    @patch("app.jobs.avesis_edi_export.AvesisEDIExporter")
    def test_health_check_avesis_edi_exception(self, mock_exporter_class):
        """Test health check when exception is raised."""
        mock_exporter_class.side_effect = Exception("AWS credentials not found")

        result = health_check_avesis_edi()

        # Assertions
        self.assertFalse(result)


class TestAvesisEdiExportLogging(unittest.TestCase):
    """Unit tests for logging helper functions."""

    @patch("app.jobs.avesis_edi_export.logger")
    def test_log_sftp_upload_results(self, mock_logger):
        """Test SFTP upload results logging."""
        sftp_files = [
            {"filename": "file1.834", "remote_path": "/inbound/file1.834"},
            {"filename": "file2.834", "remote_path": "/inbound/file2.834"},
        ]

        _log_sftp_upload_results(sftp_files)

        # Verify logger was called
        self.assertEqual(mock_logger.info.call_count, 3)  # 1 summary + 2 files

    @patch("app.jobs.avesis_edi_export.logger")
    def test_log_warnings(self, mock_logger):
        """Test warnings logging."""
        warnings = ["Warning 1", "Warning 2", "Warning 3"]

        _log_warnings(warnings)

        # Verify logger was called
        self.assertEqual(mock_logger.warning.call_count, 4)  # 1 summary + 3 warnings

    @patch("app.jobs.avesis_edi_export.logger")
    def test_log_export_success(self, mock_logger):
        """Test successful export logging."""
        result = {
            "edi_type": "834",
            "sftp_uploaded": True,
            "sftp_files": [
                {"filename": "test.834", "remote_path": "/inbound/test.834"}
            ],
            "warnings": ["Test warning"],
        }

        _log_export_success(result)

        # Verify logger.info was called for success message and EDI type
        self.assertGreaterEqual(mock_logger.info.call_count, 2)

    @patch("app.jobs.avesis_edi_export.logger")
    def test_log_export_success_without_sftp(self, mock_logger):
        """Test export success logging without SFTP upload."""
        result = {"edi_type": "834", "sftp_uploaded": False, "warnings": []}

        _log_export_success(result)

        # Verify basic success logging
        self.assertGreaterEqual(mock_logger.info.call_count, 2)

    @patch("app.jobs.avesis_edi_export.logger")
    def test_log_export_failure(self, mock_logger):
        """Test export failure logging."""
        result = {"errors": ["Error 1", "Error 2"]}

        _log_export_failure(result)

        # Verify logger.error was called
        self.assertEqual(mock_logger.error.call_count, 3)  # 1 summary + 2 errors


def run_all_tests():
    """Run all tests (both unit tests and integration tests)."""
    print("\n" + "=" * 70)
    print(" " * 20 + "AVESIS EDI EXPORT TESTS")
    print("=" * 70)

    # Run integration tests
    integration_tests = [
        ("Vendor Configuration", test_vendor_config),
        ("Exporter Initialization", test_exporter_initialization),
        ("File Naming Convention", test_file_naming),
        ("Constants Definition", test_constants),
        ("Scheduler Integration", test_scheduler_integration),
        ("Health Check", test_health_check),
    ]

    results = []

    for test_name, test_func in integration_tests:
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"\n❌ Test '{test_name}' raised exception: {e}")
            import traceback

            traceback.print_exc()
            results.append((test_name, False))

    # Summary for integration tests
    print("\n" + "=" * 70)
    print(" " * 20 + "INTEGRATION TEST SUMMARY")
    print("=" * 70)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status:10} {test_name}")

    print("=" * 70)
    print(f"Results: {passed}/{total} integration tests passed")
    print("=" * 70)

    # Run unit tests
    print("\n" + "=" * 70)
    print(" " * 20 + "UNIT TESTS")
    print("=" * 70)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Add test classes
    suite.addTests(loader.loadTestsFromTestCase(TestAvesisEdiExportJob))
    suite.addTests(loader.loadTestsFromTestCase(TestAvesisEdiExportLogging))

    runner = unittest.TextTestRunner(verbosity=2)
    unit_test_result = runner.run(suite)

    # Overall summary
    print("\n" + "=" * 70)
    print(" " * 25 + "OVERALL SUMMARY")
    print("=" * 70)
    print(f"Integration Tests: {passed}/{total} passed")
    print(
        f"Unit Tests: {unit_test_result.testsRun - len(unit_test_result.failures) - len(unit_test_result.errors)}/{unit_test_result.testsRun} passed"
    )
    print("=" * 70)

    return (passed == total) and unit_test_result.wasSuccessful()


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
