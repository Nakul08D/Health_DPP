"""
Tests for SQS Job Dispatcher Service
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from app.services.sqs_job_dispatcher import SQSJobDispatcher


class TestSQSJobDispatcher:
    """Test cases for SQSJobDispatcher class."""

    def setup_method(self):
        """Set up test fixtures."""
        # Create dispatcher with proper mocking during tests
        self.dispatcher = SQSJobDispatcher()

    def test_init(self):
        """Test dispatcher initialization."""
        assert len(self.dispatcher.job_registry) > 0
        assert "sftp_ingestion" in self.dispatcher.job_registry
        assert "papa_eligibility_export" in self.dispatcher.job_registry
        assert "edi_processing" in self.dispatcher.job_registry
        assert "sunfire_export" in self.dispatcher.job_registry
        assert "cas_daily_ingestion" in self.dispatcher.job_registry
        assert "cas_to_cervey_eligibility_export" in self.dispatcher.job_registry

    def test_get_available_job_types(self):
        """Test getting available job types."""
        job_types = self.dispatcher.get_available_job_types()

        expected_types = [
            "sftp_ingestion",
            "sftp_vendor_ingestion",
            "connecture_hourly_ingestion",
            "reveleer820_ingestion",
            "cas_daily_ingestion",
            "cas_eligibility_sftp_ingestion",
            "reveleerlishist_ingestion",
            "reveleermcmd_ingestion",
            "reveleermspcobma_sftp_ingestion",
            "cms_enrollment_ingestion",
            "reveleer_834_ingestion",
            "ras_rxhcc_ingestion",
            "beq_ingestion",
            "papa_837_ingestion",
            "medwatch_sftp_s3",
            "cervey_paidclaims_ingestion",
            "mea_reveleer_export",
            "provider_export",
            "sunfire_export",
            "medxoom_export",
            "avesis_edi_export",
            "cigna_834_edi_export",
            "scripius_edi_export",
            "hri_834_export",
            "papa_eligibility_export",
            "cervey_eligibility_export",
            "cervey_accumulator_export",
            "cervey_rx_claim_export",
            "capitalrx_eligibility_export",
            "akos_eligibility_export",
            "nations_benefit_eligibility_export",
            "amps_eligibility_export",
            "medwatch_eligibility_export",
            "sds_eligibility_export",
            "cas_to_cervey_eligibility_export",
            "diagnosis_procedure_claim_export",
            "cigna_claims_export",
            "nomi_idcard_export",
            "nomi_payment_export",
            "medxoom_accumulator_export",
            "medxoom_eligibility_export",
            "cms_directory_pdf_daily_generation",
            "edi_processing",
            "b2bi_validation_result",
        ]

        for job_type in expected_types:
            assert job_type in job_types

    def test_dispatch_job_unknown_type(self):
        """Test dispatching unknown job type."""
        message_body = {"job_type": "unknown_job"}

        result = self.dispatcher.dispatch_job(message_body)

        assert result["success"] is False
        assert result["job_type"] == "unknown_job"
        assert len(result["errors"]) > 0
        assert "Unknown job type: unknown_job" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_ingestion")
    def test_dispatch_job_exception_handling(self, mock_run_ingestion):
        """Test dispatch job handles exceptions."""
        # Mock the handler to raise an exception
        mock_run_ingestion.side_effect = Exception("Test error")

        message_body = {"job_type": "sftp_ingestion"}

        result = self.dispatcher.dispatch_job(message_body)

        assert result["success"] is False
        assert len(result["errors"]) > 0
        # The error message comes from the handler, not the dispatcher
        assert "Test error" in result["errors"][0]
        assert result["end_time"] is not None

    @patch("app.services.sqs_job_dispatcher.run_ingestion")
    def test_dispatch_job_base_exception_handling(self, mock_run_ingestion):
        """Test dispatch job handles unexpected Exception (e.g., RuntimeError) safely."""
        mock_run_ingestion.side_effect = RuntimeError("synthetic exit")

        message_body = {"job_type": "sftp_ingestion"}

        result = self.dispatcher.dispatch_job(message_body)

        assert result["success"] is False
        assert len(result["errors"]) > 0
        assert "synthetic exit" in result["errors"][0]
        assert result["end_time"] is not None

    @patch("app.services.sqs_job_dispatcher.run_cms_directory_pdf_generation")
    def test_handle_cms_directory_pdf_generation_ignores_host_cli_args(self, mock_run):
        """SQS-dispatched CMS directory job should not parse host process CLI args."""
        mock_run.return_value = 0

        result = self.dispatcher._handle_cms_directory_pdf_generation({})

        assert result["success"] is True
        assert result["job_type"] == "cms_directory_pdf_daily_generation"
        mock_run.assert_called_once_with(cli_args=[])

    @patch("app.services.sqs_job_dispatcher.run_ingestion")
    def test_handle_sftp_ingestion_success(self, mock_run_ingestion):
        """Test SFTP ingestion handler success."""
        mock_run_ingestion.return_value = {"success": True, "files_processed": 5}

        result = self.dispatcher._handle_sftp_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "sftp_ingestion"
        assert result["files_processed"] == 5
        mock_run_ingestion.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_ingestion")
    def test_handle_sftp_ingestion_failure(self, mock_run_ingestion):
        """Test SFTP ingestion handler failure."""
        mock_run_ingestion.side_effect = Exception("Ingestion failed")

        result = self.dispatcher._handle_sftp_ingestion({})

        assert result["success"] is False
        assert "Ingestion failed" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_ingestion_for_vendor")
    def test_handle_sftp_vendor_ingestion_success(self, mock_run_vendor):
        """Test vendor SFTP ingestion handler success."""
        mock_run_vendor.return_value = {"success": True, "vendor": "test_vendor"}
        message_body = {"parameters": {"vendor_name": "test_vendor"}}

        result = self.dispatcher._handle_sftp_vendor_ingestion(message_body)

        assert result["success"] is True
        assert result["job_type"] == "sftp_vendor_ingestion"
        mock_run_vendor.assert_called_once_with("test_vendor")

    @patch("app.services.sqs_job_dispatcher.run_ingestion_for_vendor")
    def test_handle_sftp_vendor_ingestion_missing_vendor(self, mock_run_vendor):
        """Test vendor SFTP ingestion without vendor name."""
        message_body = {"parameters": {}}

        result = self.dispatcher._handle_sftp_vendor_ingestion(message_body)

        assert result["success"] is False
        assert "vendor_name required" in result["errors"][0]
        mock_run_vendor.assert_not_called()

    @patch("app.services.sqs_job_dispatcher.run_connecture_hourly_ingestion")
    def test_handle_connecture_hourly_ingestion(self, mock_run_connecture):
        """Test Connecture hourly ingestion handler."""
        mock_run_connecture.return_value = True

        result = self.dispatcher._handle_connecture_hourly_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "connecture_hourly_ingestion"
        mock_run_connecture.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_reveleerlishist_ingestion")
    def test_handle_reveleerlishist_ingestion(self, mock_run_reveleer):
        """Test Reveleerlishist ingestion handler."""
        mock_run_reveleer.return_value = {"success": True, "records": 100}

        result = self.dispatcher._handle_reveleerlishist_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "reveleerlishist_ingestion"
        assert result["records"] == 100
        mock_run_reveleer.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_reveleer_820_ingestion")
    def test_handle_reveleer820_ingestion(self, mock_run_reveleer820):
        """Test Reveleer 820 ingestion handler."""
        mock_run_reveleer820.return_value = {"success": True, "records": 25}

        result = self.dispatcher._handle_reveleer820_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "reveleer820_ingestion"
        assert result["records"] == 25
        mock_run_reveleer820.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_reveleer_mspcobma_ingestion")
    def test_handle_reveleer_mspcobma_ingestion(self, mock_run_mspcobma):
        """Test Reveleer MSPCOBMA ingestion handler."""
        mock_run_mspcobma.return_value = {"success": True, "records": 10}

        result = self.dispatcher._handle_reveleer_mspcobma_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "reveleermspcobma_sftp_ingestion"
        assert result["records"] == 10
        mock_run_mspcobma.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_cms_enrollment_daily_ingestion")
    def test_handle_cms_enrollment_ingestion(self, mock_run_cms_enrollment):
        """Test CMS enrollment daily ingestion handler."""
        mock_run_cms_enrollment.return_value = {
            "statusCode": 200,
            "body": {"success": True, "files_processed": 3, "total_size": 1024000},
        }

        result = self.dispatcher._handle_cms_enrollment_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "cms_enrollment_ingestion"
        mock_run_cms_enrollment.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_mea_reveleer_export")
    def test_handle_mea_reveleer_export(self, mock_run_mea):
        """Test MEA Reveleer export handler."""
        mock_run_mea.return_value = {"success": True, "exported_records": 50}

        result = self.dispatcher._handle_mea_reveleer_export({})

        assert result["success"] is True
        assert result["job_type"] == "mea_reveleer_export"
        assert result["exported_records"] == 50
        mock_run_mea.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_avesis_edi_export")
    def test_handle_avesis_edi_export(self, mock_run_avesis):
        """Test Avesis EDI export handler with successful export."""
        mock_run_avesis.return_value = {
            "success": True,
            "vendor_name": "avesis",
            "edi_type": "834",
            "files_generated": ["T.MEMBER.ELIGIBILITY.EXPORT.20251220_120000.834"],
            "sftp_uploaded": True,
            "sftp_files": [
                {
                    "filename": "T.MEMBER.ELIGIBILITY.EXPORT.20251220_120000.834",
                    "remote_path": "/inbound/T.MEMBER.ELIGIBILITY.EXPORT.20251220_120000.834",
                }
            ],
            "warnings": [],
        }

        result = self.dispatcher._handle_avesis_edi_export({})

        assert result["success"] is True
        assert result["job_type"] == "avesis_edi_export"
        assert result["vendor_name"] == "avesis"
        assert result["edi_type"] == "834"
        assert len(result["files_generated"]) == 1
        assert result["sftp_uploaded"] is True
        assert len(result["sftp_files"]) == 1
        mock_run_avesis.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_avesis_edi_export")
    def test_handle_avesis_edi_export_with_warnings(self, mock_run_avesis):
        """Test Avesis EDI export handler with warnings."""
        mock_run_avesis.return_value = {
            "success": True,
            "vendor_name": "avesis",
            "edi_type": "834",
            "files_generated": ["test.834"],
            "sftp_uploaded": True,
            "warnings": ["Some records skipped", "Duplicate member ID found"],
        }

        result = self.dispatcher._handle_avesis_edi_export({})

        assert result["success"] is True
        assert result["job_type"] == "avesis_edi_export"
        assert len(result["warnings"]) == 2
        assert "Some records skipped" in result["warnings"]
        mock_run_avesis.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_avesis_edi_export")
    def test_handle_avesis_edi_export_failure(self, mock_run_avesis):
        """Test Avesis EDI export handler with export failure."""
        mock_run_avesis.return_value = {
            "success": False,
            "vendor_name": "avesis",
            "edi_type": "834",
            "errors": ["API connection failed", "Invalid credentials"],
        }

        result = self.dispatcher._handle_avesis_edi_export({})

        assert result["success"] is False
        assert result["job_type"] == "avesis_edi_export"
        assert len(result["errors"]) == 2
        assert "API connection failed" in result["errors"]
        mock_run_avesis.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_avesis_edi_export")
    def test_handle_avesis_edi_export_exception(self, mock_run_avesis):
        """Test Avesis EDI export handler when exception is raised."""
        mock_run_avesis.side_effect = Exception("Database connection error")

        result = self.dispatcher._handle_avesis_edi_export({})

        assert result["success"] is False
        assert "errors" in result
        assert "Database connection error" in result["errors"][0]
        mock_run_avesis.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_papa_eligibility_export")
    def test_handle_papa_eligibility_export_int_return(self, mock_run_papa):
        """Test Papa eligibility export with integer return (exit code)."""
        mock_run_papa.return_value = 0  # Success exit code
        message_body = {"parameters": {"group_id": "TEST123"}}

        result = self.dispatcher._handle_papa_eligibility_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "papa_eligibility_export"
        assert result["group_id"] == "TEST123"
        assert result["exit_code"] == 0
        mock_run_papa.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_papa_eligibility_export")
    def test_handle_papa_eligibility_export_int_failure(self, mock_run_papa):
        """Test Papa eligibility export with failure exit code."""
        mock_run_papa.return_value = 1  # Failure exit code

        result = self.dispatcher._handle_papa_eligibility_export({})

        assert result["success"] is False
        assert result["exit_code"] == 1

    @patch("app.services.sqs_job_dispatcher.run_papa_eligibility_export")
    def test_handle_papa_eligibility_export_bool_return(self, mock_run_papa):
        """Test Papa eligibility export with boolean return."""
        mock_run_papa.return_value = True

        result = self.dispatcher._handle_papa_eligibility_export({})
        assert result["job_type"] == "papa_eligibility_export"

    @patch("app.services.sqs_job_dispatcher.run_papa_eligibility_export")
    def test_handle_papa_eligibility_export_dict_return(self, mock_run_papa):
        """Test Papa eligibility export with dict return."""
        mock_run_papa.return_value = {"success": True, "records_processed": 100}

        result = self.dispatcher._handle_papa_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "papa_eligibility_export"
        assert result["records_processed"] == 100

    @patch("app.services.sqs_job_dispatcher.run_papa_eligibility_export")
    def test_handle_papa_eligibility_export_unexpected_return(self, mock_run_papa):
        """Test Papa eligibility export with unexpected return type."""
        mock_run_papa.return_value = "unexpected"

        result = self.dispatcher._handle_papa_eligibility_export({})

        assert result["success"] is False
        assert "Unexpected return type" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_cervey_eligibility_export")
    def test_handle_cervey_eligibility_export_success_int(self, mock_run_cervey):
        """Test Cervey eligibility export with integer return (success)."""
        mock_run_cervey.return_value = 0  # Success exit code

        message_body = {}

        result = self.dispatcher._handle_cervey_eligibility_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "cervey_eligibility_export"
        assert result["exit_code"] == 0
        mock_run_cervey.assert_called_once_with()

    @patch("app.services.sqs_job_dispatcher.run_cervey_eligibility_export")
    def test_handle_cervey_eligibility_export_failure_int(self, mock_run_cervey):
        """Test Cervey eligibility export with integer return (failure)."""
        mock_run_cervey.return_value = 1  # Failure exit code

        result = self.dispatcher._handle_cervey_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "cervey_eligibility_export"
        assert result["exit_code"] == 1

    @patch("app.services.sqs_job_dispatcher.run_cervey_eligibility_export")
    def test_handle_cervey_eligibility_export_no_dates(self, mock_run_cervey):
        """Test Cervey eligibility export with no date parameters (default behavior)."""
        mock_run_cervey.return_value = 0

        result = self.dispatcher._handle_cervey_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "cervey_eligibility_export"
        assert result["exit_code"] == 0
        mock_run_cervey.assert_called_once_with()

    @patch("app.services.sqs_job_dispatcher.run_cervey_eligibility_export")
    def test_handle_cervey_eligibility_export_bool_return(self, mock_run_cervey):
        """Test Cervey eligibility export with boolean return."""
        mock_run_cervey.return_value = True

        result = self.dispatcher._handle_cervey_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "cervey_eligibility_export"

    @patch("app.services.sqs_job_dispatcher.run_cervey_eligibility_export")
    def test_handle_cervey_eligibility_export_dict_return(self, mock_run_cervey):
        """Test Cervey eligibility export with dict return."""
        mock_run_cervey.return_value = {"success": True, "records_processed": 150}

        result = self.dispatcher._handle_cervey_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "cervey_eligibility_export"
        assert result["records_processed"] == 150

    @patch("app.services.sqs_job_dispatcher.run_cervey_eligibility_export")
    def test_handle_cervey_eligibility_export_unexpected_return(self, mock_run_cervey):
        """Test Cervey eligibility export with unexpected return type."""
        mock_run_cervey.return_value = "unexpected"

        result = self.dispatcher._handle_cervey_eligibility_export({})

        assert result["success"] is False
        assert "Unexpected return type" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_cervey_eligibility_export")
    def test_handle_cervey_eligibility_export_exception(self, mock_run_cervey):
        """Test Cervey eligibility export with exception."""
        mock_run_cervey.side_effect = Exception("Test error")

        result = self.dispatcher._handle_cervey_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "cervey_eligibility_export"
        assert "Test error" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_capitalrx_eligibility_job")
    def test_handle_capitalrx_eligibility_export(self, mock_run_capitalrx):
        """Test CapitalRX eligibility export handler."""
        mock_run_capitalrx.return_value = {"success": True, "members_exported": 200}

        result = self.dispatcher._handle_capitalrx_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "capitalrx_eligibility_export"
        assert result["members_exported"] == 200
        mock_run_capitalrx.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_akos_eligibility_export")
    def test_handle_akos_eligibility_export_success(self, mock_run_akos):
        """Test AKOS eligibility export with success (exit code 0)."""
        mock_run_akos.return_value = 0  # Success exit code

        message_body = {}

        result = self.dispatcher._handle_akos_eligibility_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "akos_eligibility_export"
        assert result["exit_code"] == 0
        mock_run_akos.assert_called_once_with()

    @patch("app.services.sqs_job_dispatcher.run_akos_eligibility_export")
    def test_handle_akos_eligibility_export_failure(self, mock_run_akos):
        """Test AKOS eligibility export with failure (exit code 1)."""
        mock_run_akos.return_value = 1  # Failure exit code

        result = self.dispatcher._handle_akos_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "akos_eligibility_export"
        assert result["exit_code"] == 1

    @patch("app.services.sqs_job_dispatcher.run_akos_eligibility_export")
    def test_handle_akos_eligibility_export_exception(self, mock_run_akos):
        """Test AKOS eligibility export with exception."""
        mock_run_akos.side_effect = Exception("Test error")

        result = self.dispatcher._handle_akos_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "akos_eligibility_export"
        assert "Test error" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.NationsBenefitEligibilityService")
    def test_handle_nations_benefit_eligibility_export_success(
        self, mock_service_class
    ):
        """Test Nations Benefit eligibility export success."""
        mock_service = Mock()
        mock_service_class.return_value = mock_service
        mock_service.process_eligibility_file.return_value = True

        message_body = {
            "parameters": {
                "group_id": "TEST123",
                "api_params": {"limit": 100},
                "output_dir": "/tmp/output",
            }
        }

        result = self.dispatcher._handle_nations_benefit_eligibility_export(
            message_body
        )

        assert result["success"] is True
        assert result["job_type"] == "nations_benefit_eligibility_export"
        assert result["group_id"] == "TEST123"
        mock_service.process_eligibility_file.assert_called_once_with(
            group_id="TEST123", api_params={"limit": 100}, output_dir="/tmp/output"
        )

    @patch("app.services.sqs_job_dispatcher.NationsBenefitEligibilityService")
    def test_handle_nations_benefit_eligibility_export_default_params(
        self, mock_service_class
    ):
        """Test Nations Benefit eligibility export with default parameters."""
        mock_service = Mock()
        mock_service_class.return_value = mock_service
        mock_service.process_eligibility_file.return_value = True

        result = self.dispatcher._handle_nations_benefit_eligibility_export({})

        mock_service.process_eligibility_file.assert_called_once_with(
            group_id="HMH8879",
            api_params=None,
            output_dir="app/output/nations_benefit_eligibility",
        )

    @patch("app.services.sqs_job_dispatcher.EDIProcessor")
    def test_handle_edi_processing_success(self, mock_processor_class):
        """Test EDI processing handler success."""
        mock_processor = Mock()
        mock_processor_class.return_value = mock_processor
        mock_processor.generate_and_upload.return_value = [
            {"filename": "file1.edi"},
            {"filename": "file2.edi"},
        ]

        message_body = {
            "parameters": {
                "vendor": "test_vendor",
                "edi_type": "837",
                "s3_bucket": "test-bucket",
                "max_workers": 10,
                "batch_size": 5000,
                "single_transaction_set": True,
                "api_params": {"status": "active"},
                "limit": 1000,
                "date_from": "2023-01-01",
            }
        }

        result = self.dispatcher._handle_edi_processing(message_body)

        assert result["success"] is True
        assert result["job_type"] == "edi_processing"
        assert result["vendor"] == "test_vendor"
        assert result["edi_type"] == "837"
        assert result["files_generated"] == 2
        assert result["generated_files"] == ["file1.edi", "file2.edi"]
        assert result["api_params"]["status"] == "active"
        assert result["api_params"]["limit"] == 1000
        assert result["api_params"]["date_from"] == "2023-01-01"

        mock_processor_class.assert_called_once_with(
            s3_bucket="test-bucket",
            max_workers=10,
            batch_size=5000,
            single_transaction_set=True,
        )

    @patch("app.services.sqs_job_dispatcher.EDIProcessor")
    def test_handle_edi_processing_missing_required_params(self, mock_processor_class):
        """Test EDI processing without required parameters."""
        message_body = {"parameters": {"vendor": "test_vendor"}}  # Missing edi_type

        result = self.dispatcher._handle_edi_processing(message_body)

        assert result["success"] is False
        assert "vendor and edi_type are required" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.EDIProcessor")
    @patch.dict("os.environ", {"S3_BUCKET": "default-bucket"})
    def test_handle_edi_processing_default_params(self, mock_processor_class):
        """Test EDI processing with default parameters."""
        mock_processor = Mock()
        mock_processor_class.return_value = mock_processor
        mock_processor.generate_and_upload.return_value = []

        message_body = {"parameters": {"vendor": "test_vendor", "edi_type": "837"}}

        result = self.dispatcher._handle_edi_processing(message_body)

        mock_processor_class.assert_called_once_with(
            s3_bucket="default-bucket",
            max_workers=5,
            batch_size=3000,
            single_transaction_set=False,
        )

    def test_standardize_result_dict(self):
        """Test result standardization with dict input."""
        result = {"success": True, "files_processed": 5}

        standardized = self.dispatcher._standardize_result(result, "test_job")

        assert standardized["success"] is True
        assert standardized["job_type"] == "test_job"
        assert standardized["files_processed"] == 5

    def test_standardize_result_bool_true(self):
        """Test result standardization with boolean True."""
        standardized = self.dispatcher._standardize_result(True, "test_job")

        assert standardized["success"] is True
        assert standardized["job_type"] == "test_job"

    def test_standardize_result_bool_false(self):
        """Test result standardization with boolean False."""
        standardized = self.dispatcher._standardize_result(False, "test_job")

        assert standardized["success"] is False
        assert standardized["job_type"] == "test_job"

    def test_standardize_result_unexpected_type(self):
        """Test result standardization with unexpected type."""
        standardized = self.dispatcher._standardize_result("unexpected", "test_job")

        assert standardized["success"] is False
        assert standardized["job_type"] == "test_job"
        assert "Unexpected result type" in standardized["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_ingestion")
    def test_dispatch_job_complete_flow(self, mock_run_ingestion):
        """Test complete job dispatch flow."""
        # Mock the actual job function
        mock_run_ingestion.return_value = {"success": True, "files_processed": 3}

        message_body = {
            "job_type": "sftp_ingestion",
            "job_id": "test_123",
            "parameters": {},
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "test_123"
        assert result["job_type"] == "sftp_ingestion"
        assert result["success"] is True
        assert result["files_processed"] == 3
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

    @patch("app.services.sqs_job_dispatcher.run_ingestion")
    def test_dispatch_job_generated_id(self, mock_run_ingestion):
        """Test job dispatch with generated job ID."""
        mock_run_ingestion.return_value = {"success": True}

        message_body = {"job_type": "sftp_ingestion"}

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"].startswith("sftp_ingestion_")
        assert len(result["job_id"]) > len("sftp_ingestion_")

    @patch("app.services.sqs_job_dispatcher.run_medwatch_sftp_s3_service")
    def test_handle_medwatch_sftp_s3_success(self, mock_run_medwatch):
        """Test MedWatch SFTP-S3 handler success."""
        mock_run_medwatch.return_value = {
            "success": True,
            "statusCode": 200,
            "files_transferred": 3,
            "files_failed": 0,
            "total_bytes_transferred": 1048576,
            "elapsed_time": 45.2,
            "message": "Transfer completed successfully",
        }

        message_body = {"parameters": {"max_workers": 5}}

        result = self.dispatcher._handle_medwatch_sftp_s3(message_body)

        assert result["success"] is True
        assert result["job_type"] == "medwatch_sftp_s3"
        assert result["statusCode"] == 200
        assert result["files_transferred"] == 3
        assert result["files_failed"] == 0
        assert result["total_bytes_transferred"] == 1048576
        assert result["elapsed_time"] == 45.2
        assert result["max_workers"] == 5
        assert result["message"] == "Transfer completed successfully"
        mock_run_medwatch.assert_called_once_with(max_workers=5)

    @patch("app.services.sqs_job_dispatcher.run_medwatch_sftp_s3_service")
    def test_handle_medwatch_sftp_s3_default_params(self, mock_run_medwatch):
        """Test MedWatch SFTP-S3 handler with default parameters."""
        mock_run_medwatch.return_value = {
            "success": True,
            "statusCode": 200,
            "files_transferred": 2,
            "files_failed": 0,
        }

        result = self.dispatcher._handle_medwatch_sftp_s3({})

        assert result["success"] is True
        assert result["job_type"] == "medwatch_sftp_s3"
        assert result["max_workers"] is None
        mock_run_medwatch.assert_called_once_with(max_workers=None)

    @patch("app.services.sqs_job_dispatcher.run_medwatch_sftp_s3_service")
    def test_handle_medwatch_sftp_s3_failure(self, mock_run_medwatch):
        """Test MedWatch SFTP-S3 handler failure."""
        mock_run_medwatch.return_value = {
            "success": False,
            "statusCode": 500,
            "files_transferred": 0,
            "files_failed": 2,
            "message": "SFTP connection failed",
        }

        result = self.dispatcher._handle_medwatch_sftp_s3({})

        assert result["success"] is False
        assert result["job_type"] == "medwatch_sftp_s3"
        assert result["statusCode"] == 500
        assert result["files_transferred"] == 0
        assert result["files_failed"] == 2
        assert result["message"] == "SFTP connection failed"

    @patch("app.services.sqs_job_dispatcher.run_medwatch_sftp_s3_service")
    def test_handle_medwatch_sftp_s3_partial_success(self, mock_run_medwatch):
        """Test MedWatch SFTP-S3 handler with partial success."""
        mock_run_medwatch.return_value = {
            "success": False,  # Overall failure due to some failed transfers
            "statusCode": 206,  # Partial content
            "files_transferred": 2,
            "files_failed": 1,
            "total_bytes_transferred": 524288,
            "elapsed_time": 30.5,
            "successes": ["file1.csv", "file2.csv"],
            "failures": [("file3.csv", "Connection timeout")],
        }

        result = self.dispatcher._handle_medwatch_sftp_s3({})

        assert result["success"] is False
        assert result["job_type"] == "medwatch_sftp_s3"
        assert result["statusCode"] == 206
        assert result["files_transferred"] == 2
        assert result["files_failed"] == 1
        assert result["successes"] == ["file1.csv", "file2.csv"]
        assert result["failures"] == [("file3.csv", "Connection timeout")]

    @patch("app.services.sqs_job_dispatcher.run_medwatch_sftp_s3_service")
    def test_handle_medwatch_sftp_s3_unexpected_return(self, mock_run_medwatch):
        """Test MedWatch SFTP-S3 handler with unexpected return type."""
        mock_run_medwatch.return_value = "unexpected_string"

        result = self.dispatcher._handle_medwatch_sftp_s3({})

        assert result["success"] is False
        assert result["job_type"] == "medwatch_sftp_s3"
        assert "Unexpected return type" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_medwatch_sftp_s3_service")
    def test_handle_medwatch_sftp_s3_exception(self, mock_run_medwatch):
        """Test MedWatch SFTP-S3 handler with exception."""
        mock_run_medwatch.side_effect = Exception("SFTP service error")

        result = self.dispatcher._handle_medwatch_sftp_s3({})

        assert result["success"] is False
        assert result["job_type"] == "medwatch_sftp_s3"
        assert "SFTP service error" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_medwatch_sftp_s3_service")
    def test_handle_medwatch_sftp_s3_with_custom_workers(self, mock_run_medwatch):
        """Test MedWatch SFTP-S3 handler with custom worker count."""
        mock_run_medwatch.return_value = {
            "success": True,
            "statusCode": 200,
            "files_transferred": 5,
        }

        message_body = {"parameters": {"max_workers": 8}}

        result = self.dispatcher._handle_medwatch_sftp_s3(message_body)

        assert result["success"] is True
        assert result["max_workers"] == 8
        mock_run_medwatch.assert_called_once_with(max_workers=8)

    @patch("app.services.sqs_job_dispatcher.run_sds_eligibility_job")
    def test_handle_sds_eligibility_export_success(self, mock_run_sds):
        """Test SDS eligibility export handler success."""
        mock_run_sds.return_value = {
            "success": True,
            "message": "SDS eligibility file generated and uploaded successfully",
            "job_type": "sds_eligibility",
        }

        message_body = {"parameters": {}}

        result = self.dispatcher._handle_sds_eligibility_export(message_body)

        assert result["success"] is True
        assert (
            result["message"]
            == "SDS eligibility file generated and uploaded successfully"
        )
        mock_run_sds.assert_called_once_with(api_params=None)

    @patch("app.services.sqs_job_dispatcher.run_sds_eligibility_job")
    def test_handle_sds_eligibility_export_with_api_params(self, mock_run_sds):
        """Test SDS eligibility export handler with API parameters."""
        mock_run_sds.return_value = {
            "success": True,
            "message": "SDS eligibility file generated and uploaded successfully",
            "job_type": "sds_eligibility",
        }

        api_params = {"page": 1, "limit": 500}
        message_body = {"parameters": {"api_params": api_params}}

        result = self.dispatcher._handle_sds_eligibility_export(message_body)

        assert result["success"] is True
        mock_run_sds.assert_called_once_with(api_params=api_params)

    @patch("app.services.sqs_job_dispatcher.run_sds_eligibility_job")
    def test_handle_sds_eligibility_export_failure(self, mock_run_sds):
        """Test SDS eligibility export handler failure."""
        mock_run_sds.return_value = {
            "success": False,
            "message": "SDS eligibility file generation failed",
            "job_type": "sds_eligibility",
        }

        result = self.dispatcher._handle_sds_eligibility_export({})

        assert result["success"] is False
        assert result["message"] == "SDS eligibility file generation failed"

    @patch("app.services.sqs_job_dispatcher.run_sds_eligibility_job")
    def test_handle_sds_eligibility_export_exception(self, mock_run_sds):
        """Test SDS eligibility export handler with exception."""
        mock_run_sds.side_effect = Exception("SDS service error")

        result = self.dispatcher._handle_sds_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "sds_eligibility_export"
        assert "SDS service error" in result["errors"][0]

    # CAS to Cervey Eligibility Export Tests
    @patch("app.services.sqs_job_dispatcher.run_cas_to_cervey_eligibility_job")
    def test_handle_cas_to_cervey_eligibility_export_success(self, mock_run_cas_cervey):
        """Test CAS to Cervey eligibility export handler success."""
        mock_run_cas_cervey.return_value = {
            "success": True,
            "message": "CAS to Cervey eligibility file generated and uploaded successfully",
            "job_type": "cas_to_cervey_eligibility",
        }

        message_body = {"parameters": {}}

        result = self.dispatcher._handle_cas_to_cervey_eligibility_export(message_body)

        assert result["success"] is True
        assert (
            result["message"]
            == "CAS to Cervey eligibility file generated and uploaded successfully"
        )
        mock_run_cas_cervey.assert_called_once_with(api_params=None)

    @patch("app.services.sqs_job_dispatcher.run_cas_to_cervey_eligibility_job")
    def test_handle_cas_to_cervey_eligibility_export_with_api_params(
        self, mock_run_cas_cervey
    ):
        """Test CAS to Cervey eligibility export handler with API parameters."""
        mock_run_cas_cervey.return_value = {
            "success": True,
            "message": "CAS to Cervey eligibility file generated and uploaded successfully",
            "job_type": "cas_to_cervey_eligibility",
        }

        api_params = {"page": 1, "limit": 500}
        message_body = {"parameters": {"api_params": api_params}}

        result = self.dispatcher._handle_cas_to_cervey_eligibility_export(message_body)

        assert result["success"] is True
        mock_run_cas_cervey.assert_called_once_with(api_params=api_params)

    @patch("app.services.sqs_job_dispatcher.run_cas_to_cervey_eligibility_job")
    def test_handle_cas_to_cervey_eligibility_export_without_api_params(
        self, mock_run_cas_cervey
    ):
        """Test CAS to Cervey eligibility export without API parameters (fetch all records)."""
        mock_run_cas_cervey.return_value = {
            "success": True,
            "message": "CAS to Cervey eligibility file generated and uploaded successfully",
            "job_type": "cas_to_cervey_eligibility",
            "records_processed": 1500,
        }

        message_body = {"parameters": {}}

        result = self.dispatcher._handle_cas_to_cervey_eligibility_export(message_body)

        assert result["success"] is True
        assert result["records_processed"] == 1500
        mock_run_cas_cervey.assert_called_once_with(api_params=None)

    @patch("app.services.sqs_job_dispatcher.run_cas_to_cervey_eligibility_job")
    def test_handle_cas_to_cervey_eligibility_export_failure(self, mock_run_cas_cervey):
        """Test CAS to Cervey eligibility export handler failure."""
        mock_run_cas_cervey.return_value = {
            "success": False,
            "message": "CAS to Cervey eligibility file generation failed",
            "job_type": "cas_to_cervey_eligibility",
        }

        result = self.dispatcher._handle_cas_to_cervey_eligibility_export({})

        assert result["success"] is False
        assert result["message"] == "CAS to Cervey eligibility file generation failed"

    @patch("app.services.sqs_job_dispatcher.run_cas_to_cervey_eligibility_job")
    def test_handle_cas_to_cervey_eligibility_export_exception(
        self, mock_run_cas_cervey
    ):
        """Test CAS to Cervey eligibility export handler with exception."""
        mock_run_cas_cervey.side_effect = Exception("CAS to Cervey service error")

        result = self.dispatcher._handle_cas_to_cervey_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "cas_to_cervey_eligibility_export"
        assert "CAS to Cervey service error" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_cas_to_cervey_eligibility_job")
    def test_dispatch_cas_to_cervey_eligibility_export_complete_flow(
        self, mock_run_cas_cervey
    ):
        """Test complete CAS to Cervey eligibility export job dispatch flow."""
        mock_run_cas_cervey.return_value = {
            "success": True,
            "message": "CAS to Cervey eligibility file generated and uploaded successfully",
            "job_type": "cas_to_cervey_eligibility",
            "records_processed": 2000,
            "file_path": "app/output/cas_to_cervey_eligibility/CAS_Cervey_Eligibility_20250217.xlsx",
        }

        message_body = {
            "job_type": "cas_to_cervey_eligibility_export",
            "job_id": "cas_cervey_test_123",
            "parameters": {"api_params": {"limit": 1000}},
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "cas_cervey_test_123"
        # Note: job_type comes from the job result, not the message_body
        assert result["job_type"] == "cas_to_cervey_eligibility"
        assert result["success"] is True
        assert (
            result["message"]
            == "CAS to Cervey eligibility file generated and uploaded successfully"
        )
        assert result["records_processed"] == 2000
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

        mock_run_cas_cervey.assert_called_once_with(api_params={"limit": 1000})

    @patch("app.services.sqs_job_dispatcher.run_cas_to_cervey_eligibility_job")
    def test_dispatch_cas_to_cervey_eligibility_export_with_failure(
        self, mock_run_cas_cervey
    ):
        """Test CAS to Cervey eligibility export dispatch flow with failure."""
        mock_run_cas_cervey.return_value = {
            "success": False,
            "message": "Failed to upload file to SFTP",
            "job_type": "cas_to_cervey_eligibility",
        }

        message_body = {
            "job_type": "cas_to_cervey_eligibility_export",
            "job_id": "cas_cervey_fail_123",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "cas_cervey_fail_123"
        # Note: job_type comes from the job result, not the message_body
        assert result["job_type"] == "cas_to_cervey_eligibility"
        assert result["success"] is False
        assert result["message"] == "Failed to upload file to SFTP"
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_cas_cervey.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_cas_to_cervey_eligibility_job")
    def test_dispatch_cas_to_cervey_eligibility_export_with_exception(
        self, mock_run_cas_cervey
    ):
        """Test CAS to Cervey eligibility export dispatch flow when exception is raised."""
        mock_run_cas_cervey.side_effect = Exception("API connection error")

        message_body = {
            "job_type": "cas_to_cervey_eligibility_export",
            "job_id": "cas_cervey_error_123",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "cas_cervey_error_123"
        assert result["job_type"] == "cas_to_cervey_eligibility_export"
        assert result["success"] is False
        assert len(result["errors"]) > 0
        assert "API connection error" in result["errors"][0]
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_cas_cervey.assert_called_once()

    # CAS Daily Ingestion Tests
    @patch("app.services.sqs_job_dispatcher.run_cas_daily_ingestion")
    def test_handle_cas_daily_ingestion_success(self, mock_run_cas):
        """Test CAS daily ingestion handler success."""
        mock_run_cas.return_value = {"success": True, "files_processed": 10}

        result = self.dispatcher._handle_cas_daily_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "cas_daily_ingestion"
        assert result["files_processed"] == 10
        mock_run_cas.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_cas_daily_ingestion")
    def test_handle_cas_daily_ingestion_failure(self, mock_run_cas):
        """Test CAS daily ingestion handler failure."""
        mock_run_cas.side_effect = Exception("CAS ingestion failed")

        result = self.dispatcher._handle_cas_daily_ingestion({})

        assert result["success"] is False
        assert "CAS ingestion failed" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_cas_daily_ingestion")
    def test_dispatch_cas_daily_ingestion_complete_flow(self, mock_run_cas):
        """Test complete CAS daily ingestion job dispatch flow."""
        mock_run_cas.return_value = {
            "success": True,
            "files_processed": 15,
            "files_uploaded": 15,
            "vendor": "CAS",
        }

        message_body = {
            "job_type": "cas_daily_ingestion",
            "job_id": "cas_ingestion_test_123",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "cas_ingestion_test_123"
        assert result["job_type"] == "cas_daily_ingestion"
        assert result["success"] is True
        assert result["files_processed"] == 15
        assert result["files_uploaded"] == 15
        assert result["vendor"] == "CAS"
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

        mock_run_cas.assert_called_once()

    # Test all job handlers exist in registry
    def test_all_job_handlers_exist(self):
        """Test that all job types have corresponding handlers."""
        job_types = self.dispatcher.get_available_job_types()

        for job_type in job_types:
            assert job_type in self.dispatcher.job_registry
            handler = self.dispatcher.job_registry[job_type]
            assert callable(handler)

    # Integration-style test for job registry building
    def test_build_job_registry(self):
        """Test job registry building."""
        registry = self.dispatcher._build_job_registry()

        # Verify all expected job types are present
        expected_jobs = [
            "sftp_ingestion",
            "sftp_vendor_ingestion",
            "connecture_hourly_ingestion",
            "reveleer820_ingestion",
            "cas_daily_ingestion",
            "cas_eligibility_sftp_ingestion",
            "reveleerlishist_ingestion",
            "reveleermcmd_ingestion",
            "cms_enrollment_ingestion",
            "reveleer_834_ingestion",
            "ras_rxhcc_ingestion",
            "beq_ingestion",
            "papa_837_ingestion",
            "medwatch_sftp_s3",
            "cervey_paidclaims_ingestion",
            "mea_reveleer_export",
            "provider_export",
            "sunfire_export",
            "medxoom_export",
            "avesis_edi_export",
            "cigna_834_edi_export",
            "scripius_edi_export",
            "hri_834_export",
            "papa_eligibility_export",
            "cervey_eligibility_export",
            "cervey_accumulator_export",
            "cervey_rx_claim_export",
            "capitalrx_eligibility_export",
            "akos_eligibility_export",
            "nations_benefit_eligibility_export",
            "amps_eligibility_export",
            "medwatch_eligibility_export",
            "sds_eligibility_export",
            "cas_to_cervey_eligibility_export",
            "diagnosis_procedure_claim_export",
            "cigna_claims_export",
            "nomi_idcard_export",
            "nomi_payment_export",
            "medxoom_accumulator_export",
            "medxoom_eligibility_export",
            "cms_directory_pdf_daily_generation",
            "edi_processing",
            "b2bi_validation_result",
        ]

        for job_type in expected_jobs:
            assert job_type in registry
            assert callable(registry[job_type])

    @patch("app.services.sqs_job_dispatcher.run_medwatch_sftp_s3_service")
    def test_dispatch_medwatch_sftp_s3_complete_flow(self, mock_run_medwatch):
        """Test complete MedWatch SFTP-S3 job dispatch flow."""
        mock_run_medwatch.return_value = {
            "success": True,
            "statusCode": 200,
            "files_transferred": 4,
            "files_failed": 0,
            "total_bytes_transferred": 2097152,
            "elapsed_time": 60.3,
        }

        message_body = {
            "job_type": "medwatch_sftp_s3",
            "job_id": "medwatch_test_123",
            "parameters": {"max_workers": 6},
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "medwatch_test_123"
        assert result["job_type"] == "medwatch_sftp_s3"
        assert result["success"] is True
        assert result["statusCode"] == 200
        assert result["files_transferred"] == 4
        assert result["files_failed"] == 0
        assert result["total_bytes_transferred"] == 2097152
        assert result["elapsed_time"] == 60.3
        assert result["max_workers"] == 6
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

        mock_run_medwatch.assert_called_once_with(max_workers=6)

    # Diagnosis Procedure Claim Export Tests
    @patch("app.services.sqs_job_dispatcher.run_diagnosis_procedure_claim_job")
    def test_handle_diagnosis_procedure_claim_export_success_bool(self, mock_run_job):
        """Test Diagnosis Procedure Claim export with boolean return (success)."""
        mock_run_job.return_value = True

        message_body = {
            "parameters": {
                "date_from": "2025-12-01",
                "date_to": "2025-12-07",
                "group_id": "HMH8879",
            }
        }

        result = self.dispatcher._handle_diagnosis_procedure_claim_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "diagnosis_procedure_claim_export"
        assert result["group_id"] == "HMH8879"
        assert result["date_from"] == "2025-12-01"
        assert result["date_to"] == "2025-12-07"
        mock_run_job.assert_called_once_with(
            date_from="2025-12-01", date_to="2025-12-07", group_id="HMH8879"
        )

    @patch("app.services.sqs_job_dispatcher.run_diagnosis_procedure_claim_job")
    def test_handle_diagnosis_procedure_claim_export_failure_bool(self, mock_run_job):
        """Test Diagnosis Procedure Claim export with boolean return (failure)."""
        mock_run_job.return_value = False

        result = self.dispatcher._handle_diagnosis_procedure_claim_export({})

        assert result["success"] is False
        assert result["job_type"] == "diagnosis_procedure_claim_export"

    @patch("app.services.sqs_job_dispatcher.run_diagnosis_procedure_claim_job")
    def test_handle_diagnosis_procedure_claim_export_no_dates(self, mock_run_job):
        """Test Diagnosis Procedure Claim export with no date parameters."""
        mock_run_job.return_value = True

        result = self.dispatcher._handle_diagnosis_procedure_claim_export({})

        assert result["success"] is True
        assert result["job_type"] == "diagnosis_procedure_claim_export"
        assert result["group_id"] == "HMH8879"  # Default group_id
        assert result["date_from"] is None
        assert result["date_to"] is None
        mock_run_job.assert_called_once_with(
            date_from=None, date_to=None, group_id="HMH8879"
        )

    @patch("app.services.sqs_job_dispatcher.run_diagnosis_procedure_claim_job")
    def test_handle_diagnosis_procedure_claim_export_custom_group_id(
        self, mock_run_job
    ):
        """Test Diagnosis Procedure Claim export with custom group ID."""
        mock_run_job.return_value = True

        message_body = {"parameters": {"group_id": "CUSTOM123"}}

        result = self.dispatcher._handle_diagnosis_procedure_claim_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "diagnosis_procedure_claim_export"
        assert result["group_id"] == "CUSTOM123"
        mock_run_job.assert_called_once_with(
            date_from=None, date_to=None, group_id="CUSTOM123"
        )

    @patch("app.services.sqs_job_dispatcher.run_diagnosis_procedure_claim_job")
    def test_handle_diagnosis_procedure_claim_export_dict_return(self, mock_run_job):
        """Test Diagnosis Procedure Claim export with dict return."""
        mock_run_job.return_value = {
            "success": True,
            "records_processed": 318,
            "filename": "20251218DiagnosisandProcedureReport.xlsx",
        }

        result = self.dispatcher._handle_diagnosis_procedure_claim_export({})

        assert result["success"] is True
        assert result["job_type"] == "diagnosis_procedure_claim_export"
        assert result["records_processed"] == 318
        assert result["filename"] == "20251218DiagnosisandProcedureReport.xlsx"

    @patch("app.services.sqs_job_dispatcher.run_diagnosis_procedure_claim_job")
    def test_handle_diagnosis_procedure_claim_export_unexpected_return(
        self, mock_run_job
    ):
        """Test Diagnosis Procedure Claim export with unexpected return type."""
        mock_run_job.return_value = "unexpected"

        result = self.dispatcher._handle_diagnosis_procedure_claim_export({})

        assert result["success"] is False
        assert "Unexpected return type" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_diagnosis_procedure_claim_job")
    def test_handle_diagnosis_procedure_claim_export_exception(self, mock_run_job):
        """Test Diagnosis Procedure Claim export with exception."""
        mock_run_job.side_effect = Exception("Test error")

        result = self.dispatcher._handle_diagnosis_procedure_claim_export({})

        assert result["success"] is False
        assert result["job_type"] == "diagnosis_procedure_claim_export"
        assert "Test error" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_diagnosis_procedure_claim_job")
    def test_dispatch_diagnosis_procedure_claim_export_complete_flow(
        self, mock_run_job
    ):
        """Test complete Diagnosis Procedure Claim job dispatch flow."""
        mock_run_job.return_value = True

        message_body = {
            "job_type": "diagnosis_procedure_claim_export",
            "job_id": "diagnosis_test_123",
            "parameters": {
                "date_from": "2025-12-01",
                "date_to": "2025-12-07",
                "group_id": "HMH8879",
            },
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "diagnosis_test_123"
        assert result["job_type"] == "diagnosis_procedure_claim_export"
        assert result["success"] is True
        assert result["group_id"] == "HMH8879"
        assert result["date_from"] == "2025-12-01"
        assert result["date_to"] == "2025-12-07"
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

        mock_run_job.assert_called_once_with(
            date_from="2025-12-01", date_to="2025-12-07", group_id="HMH8879"
        )

    @patch("app.services.sqs_job_dispatcher.run_avesis_edi_export")
    def test_dispatch_avesis_edi_export_complete_flow(self, mock_run_avesis):
        """Test complete Avesis EDI export job dispatch flow."""
        mock_run_avesis.return_value = {
            "success": True,
            "vendor_name": "avesis",
            "edi_type": "834",
            "files_generated": ["T.MEMBER.ELIGIBILITY.EXPORT.20251220_120000.834"],
            "sftp_uploaded": True,
            "sftp_files": [
                {
                    "filename": "T.MEMBER.ELIGIBILITY.EXPORT.20251220_120000.834",
                    "remote_path": "/inbound/T.MEMBER.ELIGIBILITY.EXPORT.20251220_120000.834",
                }
            ],
            "warnings": [],
        }

        message_body = {
            "job_type": "avesis_edi_export",
            "job_id": "avesis_export_test_123",
            "description": "Trigger Avesis EDI export job",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "avesis_export_test_123"
        assert result["job_type"] == "avesis_edi_export"
        assert result["success"] is True
        assert result["vendor_name"] == "avesis"
        assert result["edi_type"] == "834"
        assert len(result["files_generated"]) == 1
        assert result["sftp_uploaded"] is True
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

        mock_run_avesis.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_avesis_edi_export")
    def test_dispatch_avesis_edi_export_with_failure(self, mock_run_avesis):
        """Test Avesis EDI export dispatch flow with failure."""
        mock_run_avesis.return_value = {
            "success": False,
            "vendor_name": "avesis",
            "edi_type": "834",
            "errors": ["SFTP connection failed", "Invalid credentials"],
        }

        message_body = {
            "job_type": "avesis_edi_export",
            "job_id": "avesis_export_fail_123",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "avesis_export_fail_123"
        assert result["job_type"] == "avesis_edi_export"
        assert result["success"] is False
        assert len(result["errors"]) == 2
        assert "SFTP connection failed" in result["errors"]
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_avesis.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_avesis_edi_export")
    def test_dispatch_avesis_edi_export_with_exception(self, mock_run_avesis):
        """Test Avesis EDI export dispatch flow when exception is raised."""
        mock_run_avesis.side_effect = Exception("Database connection error")

        message_body = {
            "job_type": "avesis_edi_export",
            "job_id": "avesis_export_error_123",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "avesis_export_error_123"
        assert result["job_type"] == "avesis_edi_export"
        assert result["success"] is False
        assert len(result["errors"]) > 0
        assert "Database connection error" in result["errors"][0]
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_avesis.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_cigna_claims_export")
    def test_dispatch_cigna_claims_export_complete_flow(self, mock_run_job):
        """Test complete Cigna Claims export job dispatch flow."""
        mock_run_job.return_value = 0  # Unix-style exit code: 0 = success

        message_body = {
            "job_type": "cigna_claims_export",
            "job_id": "cigna_claims_test_123",
            "parameters": {
                "paid_date_from": "2025-01-01",
                "paid_date_to": "2025-01-31",
                "group_id": "QUALXGGG",
            },
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "cigna_claims_test_123"
        assert result["job_type"] == "cigna_claims_export"
        assert result["success"] is True
        assert result["exit_code"] == 0
        assert result["group_id"] == "QUALXGGG"
        assert result["paid_date_from"] == "2025-01-01"
        assert result["paid_date_to"] == "2025-01-31"
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

        mock_run_job.assert_called_once_with(
            paid_date_from="2025-01-01", paid_date_to="2025-01-31", group_id="QUALXGGG"
        )

    @patch("app.services.sqs_job_dispatcher.run_cigna_claims_export")
    def test_dispatch_cigna_claims_export_with_defaults(self, mock_run_job):
        """Test Cigna Claims export with default parameters (prior month)."""
        mock_run_job.return_value = 0

        message_body = {
            "job_type": "cigna_claims_export",
            "job_id": "cigna_claims_default_123",
            "parameters": {},
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "cigna_claims_default_123"
        assert result["job_type"] == "cigna_claims_export"
        assert result["success"] is True
        assert result["exit_code"] == 0
        assert result["group_id"] is None
        assert result["paid_date_from"] is None
        assert result["paid_date_to"] is None
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_job.assert_called_once_with(
            paid_date_from=None, paid_date_to=None, group_id=None
        )

    @patch("app.services.sqs_job_dispatcher.run_cigna_claims_export")
    def test_dispatch_cigna_claims_export_with_failure(self, mock_run_job):
        """Test Cigna Claims export dispatch flow with failure."""
        mock_run_job.return_value = 1  # Unix-style exit code: 1 = failure

        message_body = {
            "job_type": "cigna_claims_export",
            "job_id": "cigna_claims_fail_123",
            "parameters": {
                "paid_date_from": "2025-01-01",
                "paid_date_to": "2025-01-31",
            },
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "cigna_claims_fail_123"
        assert result["job_type"] == "cigna_claims_export"
        assert result["success"] is False
        assert result["exit_code"] == 1
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_job.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_cigna_claims_export")
    def test_dispatch_cigna_claims_export_with_exception(self, mock_run_job):
        """Test Cigna Claims export dispatch flow when exception is raised."""
        mock_run_job.side_effect = Exception("API connection error")

        message_body = {
            "job_type": "cigna_claims_export",
            "job_id": "cigna_claims_error_123",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "cigna_claims_error_123"
        assert result["job_type"] == "cigna_claims_export"
        assert result["success"] is False
        assert len(result["errors"]) > 0
        assert "API connection error" in result["errors"][0]
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_job.assert_called_once()

    # Sunfire Export Tests
    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_handle_sunfire_export_success(self, mock_run_sunfire):
        """Test Sunfire export handler success."""
        mock_run_sunfire.return_value = {
            "success": True,
            "provider_records": 150,
            "provider_filename": "Healthy Mississippi Inc_Provider_01152024.txt",
            "contract_id": "H8879",
        }

        message_body = {"parameters": {"contract_id": "H8879"}}

        result = self.dispatcher._handle_sunfire_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "sunfire_export"
        assert result["provider_records"] == 150
        assert (
            result["provider_filename"]
            == "Healthy Mississippi Inc_Provider_01152024.txt"
        )
        mock_run_sunfire.assert_called_once_with(
            contract_id="H8879", date_from=None, date_to=None
        )

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_handle_sunfire_export_with_dates(self, mock_run_sunfire):
        """Test Sunfire export handler with date filtering."""
        mock_run_sunfire.return_value = {"success": True, "provider_records": 75}

        message_body = {
            "parameters": {
                "contract_id": "H8879",
                "date_from": "2024-01-01",
                "date_to": "2024-12-31",
            }
        }

        result = self.dispatcher._handle_sunfire_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "sunfire_export"
        mock_run_sunfire.assert_called_once_with(
            contract_id="H8879", date_from="2024-01-01", date_to="2024-12-31"
        )

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_handle_sunfire_export_with_job_params(self, mock_run_sunfire):
        """Test Sunfire export handler with job_params."""
        mock_run_sunfire.return_value = {"success": True}

        message_body = {
            "job_params": {"contract_id": "H8879", "date_from": "2024-06-01"}
        }

        result = self.dispatcher._handle_sunfire_export(message_body)

        assert result["success"] is True
        mock_run_sunfire.assert_called_once_with(
            contract_id="H8879", date_from="2024-06-01", date_to=None
        )

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_handle_sunfire_export_default_contract(self, mock_run_sunfire):
        """Test Sunfire export handler with default contract ID."""
        mock_run_sunfire.return_value = {"success": True}

        message_body = {"parameters": {}}

        result = self.dispatcher._handle_sunfire_export(message_body)

        assert result["success"] is True
        mock_run_sunfire.assert_called_once_with(
            contract_id="H8879", date_from=None, date_to=None
        )

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_handle_sunfire_export_failure(self, mock_run_sunfire):
        """Test Sunfire export handler failure."""
        mock_run_sunfire.return_value = {
            "success": False,
            "errors": ["No provider data found", "API connection failed"],
        }

        message_body = {"parameters": {"contract_id": "H8879"}}

        result = self.dispatcher._handle_sunfire_export(message_body)

        assert result["success"] is False
        assert result["job_type"] == "sunfire_export"
        assert len(result["errors"]) == 2
        assert "No provider data found" in result["errors"]
        mock_run_sunfire.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_handle_sunfire_export_exception(self, mock_run_sunfire):
        """Test Sunfire export handler with exception."""
        mock_run_sunfire.side_effect = Exception("SFTP connection error")

        message_body = {"parameters": {}}

        result = self.dispatcher._handle_sunfire_export(message_body)

        assert result["success"] is False
        assert result["job_type"] == "sunfire_export"
        assert "SFTP connection error" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_dispatch_sunfire_export_complete_flow(self, mock_run_sunfire):
        """Test complete Sunfire export job dispatch flow."""
        mock_run_sunfire.return_value = {
            "success": True,
            "provider_records": 200,
            "provider_filename": "Healthy Mississippi Inc_Provider_02142024.txt",
            "contract_id": "H8879",
            "s3_url": "s3://bucket/sunfire/provider/file.txt",
            "sftp_result": {
                "sftp_uploaded": True,
                "sftp_remote_path": "/inbound/file.txt",
            },
        }

        message_body = {
            "job_type": "sunfire_export",
            "job_id": "sunfire_test_123",
            "parameters": {
                "contract_id": "H8879",
                "date_from": "2024-01-01",
                "date_to": "2024-02-14",
            },
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "sunfire_test_123"
        assert result["job_type"] == "sunfire_export"
        assert result["success"] is True
        assert result["provider_records"] == 200
        assert result["s3_url"] == "s3://bucket/sunfire/provider/file.txt"
        assert result["sftp_result"]["sftp_uploaded"] is True
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

        mock_run_sunfire.assert_called_once_with(
            contract_id="H8879", date_from="2024-01-01", date_to="2024-02-14"
        )

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_dispatch_sunfire_export_with_failure(self, mock_run_sunfire):
        """Test Sunfire export dispatch flow with failure."""
        mock_run_sunfire.return_value = {
            "success": False,
            "errors": ["Invalid vendor configuration", "SFTP upload failed"],
        }

        message_body = {
            "job_type": "sunfire_export",
            "job_id": "sunfire_fail_123",
            "parameters": {"contract_id": "H8879"},
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "sunfire_fail_123"
        assert result["job_type"] == "sunfire_export"
        assert result["success"] is False
        assert len(result["errors"]) == 2
        assert "Invalid vendor configuration" in result["errors"]
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_sunfire.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_dispatch_sunfire_export_with_exception(self, mock_run_sunfire):
        """Test Sunfire export dispatch flow when exception is raised."""
        mock_run_sunfire.side_effect = Exception("Database connection error")

        message_body = {"job_type": "sunfire_export", "job_id": "sunfire_error_123"}

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "sunfire_error_123"
        assert result["job_type"] == "sunfire_export"
        assert result["success"] is False
        assert len(result["errors"]) > 0
        assert "Database connection error" in result["errors"][0]
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_sunfire.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_handle_sunfire_export_with_s3_only(self, mock_run_sunfire):
        """Test Sunfire export handler with S3 upload only (non-production)."""
        mock_run_sunfire.return_value = {
            "success": True,
            "provider_records": 120,
            "s3_url": "s3://bucket/sunfire/provider/file.txt",
            "is_production": False,
        }

        message_body = {"parameters": {"contract_id": "H8879"}}

        result = self.dispatcher._handle_sunfire_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "sunfire_export"
        assert "s3_url" in result
        assert result["is_production"] is False

    @patch("app.services.sqs_job_dispatcher.run_sunfire_export")
    def test_handle_sunfire_export_local_mode(self, mock_run_sunfire):
        """Test Sunfire export handler in local mode."""
        mock_run_sunfire.return_value = {
            "success": True,
            "provider_records": 90,
            "local_provider_file": "./sunfire_output/file.txt",
            "is_local_env": True,
        }

        message_body = {"parameters": {"contract_id": "H8879"}}

        result = self.dispatcher._handle_sunfire_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "sunfire_export"
        assert "local_provider_file" in result
        assert result["is_local_env"] is True

    # Nomi ID Card Export Tests
    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_success_int(self, mock_run_nomi):
        """Test Nomi ID Card export with integer return (success)."""
        mock_run_nomi.return_value = 0  # Success exit code

        message_body = {}

        result = self.dispatcher._handle_nomi_idcard_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "nomi_idcard_export"
        assert result["exit_code"] == 0
        mock_run_nomi.assert_called_once_with()

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_failure_int(self, mock_run_nomi):
        """Test Nomi ID Card export with integer return (failure)."""
        mock_run_nomi.return_value = 1  # Failure exit code

        result = self.dispatcher._handle_nomi_idcard_export({})

        assert result["success"] is False
        assert result["job_type"] == "nomi_idcard_export"
        assert result["exit_code"] == 1

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_bool_true(self, mock_run_nomi):
        """Test Nomi ID Card export with boolean return (True)."""
        mock_run_nomi.return_value = True

        result = self.dispatcher._handle_nomi_idcard_export({})

        assert result["success"] is True
        assert result["job_type"] == "nomi_idcard_export"
        assert "exit_code" not in result

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_bool_false(self, mock_run_nomi):
        """Test Nomi ID Card export with boolean return (False)."""
        mock_run_nomi.return_value = False

        result = self.dispatcher._handle_nomi_idcard_export({})

        assert result["success"] is False
        assert result["job_type"] == "nomi_idcard_export"
        assert "exit_code" not in result

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_dict_return(self, mock_run_nomi):
        """Test Nomi ID Card export with dict return."""
        mock_run_nomi.return_value = {
            "success": True,
            "members_processed": 250,
            "filename": "NOMI_IDCard_20250119.txt",
            "s3_uploaded": True,
            "sftp_uploaded": True,
        }

        result = self.dispatcher._handle_nomi_idcard_export({})

        assert result["success"] is True
        assert result["job_type"] == "nomi_idcard_export"
        assert result["members_processed"] == 250
        assert result["filename"] == "NOMI_IDCard_20250119.txt"
        assert result["s3_uploaded"] is True
        assert result["sftp_uploaded"] is True

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_dict_failure(self, mock_run_nomi):
        """Test Nomi ID Card export with dict return (failure)."""
        mock_run_nomi.return_value = {
            "success": False,
            "errors": ["No member data found", "API connection failed"],
        }

        result = self.dispatcher._handle_nomi_idcard_export({})

        assert result["success"] is False
        assert result["job_type"] == "nomi_idcard_export"
        assert "errors" in result
        assert len(result["errors"]) == 2

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_unexpected_return(self, mock_run_nomi):
        """Test Nomi ID Card export with unexpected return type."""
        mock_run_nomi.return_value = "unexpected_string"

        result = self.dispatcher._handle_nomi_idcard_export({})

        assert result["success"] is False
        assert result["job_type"] == "nomi_idcard_export"
        assert "Unexpected return type" in result["errors"][0]
        assert "str" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_exception(self, mock_run_nomi):
        """Test Nomi ID Card export with exception."""
        mock_run_nomi.side_effect = Exception("Service initialization failed")

        result = self.dispatcher._handle_nomi_idcard_export({})

        assert result["success"] is False
        assert result["job_type"] == "nomi_idcard_export"
        assert "Service initialization failed" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_dispatch_nomi_idcard_export_complete_flow_success(self, mock_run_nomi):
        """Test complete Nomi ID Card export job dispatch flow (success)."""
        mock_run_nomi.return_value = 0  # Unix-style exit code: 0 = success

        message_body = {
            "job_type": "nomi_idcard_export",
            "job_id": "nomi_idcard_test_123",
            "description": "Trigger Nomi ID Card export job",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "nomi_idcard_test_123"
        assert result["job_type"] == "nomi_idcard_export"
        assert result["success"] is True
        assert result["exit_code"] == 0
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

        mock_run_nomi.assert_called_once_with()

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_dispatch_nomi_idcard_export_complete_flow_failure(self, mock_run_nomi):
        """Test complete Nomi ID Card export job dispatch flow (failure)."""
        mock_run_nomi.return_value = 1  # Unix-style exit code: 1 = failure

        message_body = {
            "job_type": "nomi_idcard_export",
            "job_id": "nomi_idcard_fail_123",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "nomi_idcard_fail_123"
        assert result["job_type"] == "nomi_idcard_export"
        assert result["success"] is False
        assert result["exit_code"] == 1
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_nomi.assert_called_once_with()

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_dispatch_nomi_idcard_export_with_exception(self, mock_run_nomi):
        """Test Nomi ID Card export dispatch flow when exception is raised."""
        mock_run_nomi.side_effect = Exception("Database connection error")

        message_body = {
            "job_type": "nomi_idcard_export",
            "job_id": "nomi_idcard_error_123",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "nomi_idcard_error_123"
        assert result["job_type"] == "nomi_idcard_export"
        assert result["success"] is False
        assert len(result["errors"]) > 0
        assert "Database connection error" in result["errors"][0]
        assert result["start_time"] is not None
        assert result["end_time"] is not None

        mock_run_nomi.assert_called_once_with()

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_dispatch_nomi_idcard_export_with_dict_result(self, mock_run_nomi):
        """Test Nomi ID Card export dispatch with detailed dict result."""
        mock_run_nomi.return_value = {
            "success": True,
            "members_processed": 500,
            "filename": "NOMI_IDCard_20250119.txt",
            "s3_uploaded": True,
            "s3_url": "s3://bucket/nomi/NOMI_IDCard_20250119.txt",
            "sftp_uploaded": True,
            "sftp_remote_path": "/inbound/NOMI_IDCard_20250119.txt",
            "file_size_bytes": 102400,
            "execution_time_seconds": 45.2,
        }

        message_body = {
            "job_type": "nomi_idcard_export",
            "job_id": "nomi_idcard_detailed_123",
        }

        result = self.dispatcher.dispatch_job(message_body)

        assert result["job_id"] == "nomi_idcard_detailed_123"
        assert result["job_type"] == "nomi_idcard_export"
        assert result["success"] is True
        assert result["members_processed"] == 500
        assert result["filename"] == "NOMI_IDCard_20250119.txt"
        assert result["s3_uploaded"] is True
        assert result["s3_url"] == "s3://bucket/nomi/NOMI_IDCard_20250119.txt"
        assert result["sftp_uploaded"] is True
        assert result["sftp_remote_path"] == "/inbound/NOMI_IDCard_20250119.txt"
        assert result["file_size_bytes"] == 102400
        assert result["execution_time_seconds"] == 45.2
        assert result["start_time"] is not None
        assert result["end_time"] is not None
        assert result["errors"] == []

        mock_run_nomi.assert_called_once_with()

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_no_members(self, mock_run_nomi):
        """Test Nomi ID Card export when no members found (still success)."""
        mock_run_nomi.return_value = {
            "success": True,
            "members_processed": 0,
            "message": "No member data found for the specified criteria",
        }

        result = self.dispatcher._handle_nomi_idcard_export({})

        assert result["success"] is True
        assert result["job_type"] == "nomi_idcard_export"
        assert result["members_processed"] == 0
        assert "No member data found" in result["message"]

    @patch("app.services.sqs_job_dispatcher.run_nomi_idcard_export")
    def test_handle_nomi_idcard_export_partial_upload_success(self, mock_run_nomi):
        """Test Nomi ID Card export with partial upload success."""
        mock_run_nomi.return_value = {
            "success": True,
            "members_processed": 300,
            "filename": "NOMI_IDCard_20250119.txt",
            "s3_uploaded": True,
            "sftp_uploaded": False,
            "warnings": ["SFTP upload failed but S3 upload succeeded"],
        }

        result = self.dispatcher._handle_nomi_idcard_export({})

        assert result["success"] is True
        assert result["job_type"] == "nomi_idcard_export"
        assert result["s3_uploaded"] is True
        assert result["sftp_uploaded"] is False
        assert len(result["warnings"]) == 1
        assert "SFTP upload failed" in result["warnings"][0]

    # CAS Eligibility SFTP Ingestion Tests
    @patch("app.services.sqs_job_dispatcher.run_cas_eligibility_ingestion")
    def test_handle_cas_eligibility_sftp_ingestion_success(self, mock_run):
        """Test CAS eligibility SFTP ingestion handler success."""
        mock_run.return_value = {"success": True, "files_processed": 5}

        result = self.dispatcher._handle_cas_eligibility_sftp_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "cas_eligibility_sftp_ingestion"
        mock_run.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_cas_eligibility_ingestion")
    def test_handle_cas_eligibility_sftp_ingestion_exception(self, mock_run):
        """Test CAS eligibility SFTP ingestion handler exception."""
        mock_run.side_effect = Exception("CAS eligibility error")

        result = self.dispatcher._handle_cas_eligibility_sftp_ingestion({})

        assert result["success"] is False
        assert "CAS eligibility error" in result["errors"][0]

    # Reveleer MCMD Ingestion Tests
    @patch("app.services.sqs_job_dispatcher.run_reveleer_mcmd_ingestion")
    def test_handle_reveleermcmd_ingestion_success(self, mock_run):
        """Test Reveleer MCMD ingestion handler success."""
        mock_run.return_value = {"success": True, "records": 50}

        result = self.dispatcher._handle_reveleermcmd_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "reveleermcmd_ingestion"
        assert result["records"] == 50
        mock_run.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_reveleer_mcmd_ingestion")
    def test_handle_reveleermcmd_ingestion_exception(self, mock_run):
        """Test Reveleer MCMD ingestion handler exception."""
        mock_run.side_effect = Exception("MCMD ingestion failed")

        result = self.dispatcher._handle_reveleermcmd_ingestion({})

        assert result["success"] is False
        assert "MCMD ingestion failed" in result["errors"][0]

    # Reveleer 834 Ingestion Tests
    @patch("app.services.sqs_job_dispatcher.run_reveleer_834_ingestion")
    def test_handle_reveleer_834_ingestion_dict_with_body(self, mock_run):
        """Test Reveleer 834 ingestion with statusCode/body dict return."""
        mock_run.return_value = {
            "statusCode": 200,
            "body": {"files_processed": 3, "total_size": 2048},
        }

        result = self.dispatcher._handle_reveleer_834_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "reveleer_834_ingestion"
        assert result["files_processed"] == 3

    @patch("app.services.sqs_job_dispatcher.run_reveleer_834_ingestion")
    def test_handle_reveleer_834_ingestion_dict_with_string_body(self, mock_run):
        """Test Reveleer 834 ingestion with statusCode and non-dict body."""
        mock_run.return_value = {
            "statusCode": 200,
            "body": "Ingestion completed",
        }

        result = self.dispatcher._handle_reveleer_834_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "reveleer_834_ingestion"
        assert result["message"] == "Ingestion completed"

    @patch("app.services.sqs_job_dispatcher.run_reveleer_834_ingestion")
    def test_handle_reveleer_834_ingestion_failure_status(self, mock_run):
        """Test Reveleer 834 ingestion with failure statusCode."""
        mock_run.return_value = {
            "statusCode": 500,
            "body": {"error": "Connection failed"},
        }

        result = self.dispatcher._handle_reveleer_834_ingestion({})

        assert result["success"] is False
        assert result["job_type"] == "reveleer_834_ingestion"

    @patch("app.services.sqs_job_dispatcher.run_reveleer_834_ingestion")
    def test_handle_reveleer_834_ingestion_standardized(self, mock_run):
        """Test Reveleer 834 ingestion with standard dict return."""
        mock_run.return_value = {"success": True, "files_transferred": 2}

        result = self.dispatcher._handle_reveleer_834_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "reveleer_834_ingestion"

    @patch("app.services.sqs_job_dispatcher.run_reveleer_834_ingestion")
    def test_handle_reveleer_834_ingestion_exception(self, mock_run):
        """Test Reveleer 834 ingestion handler exception."""
        mock_run.side_effect = Exception("834 ingestion error")

        result = self.dispatcher._handle_reveleer_834_ingestion({})

        assert result["success"] is False
        assert "834 ingestion error" in result["errors"][0]

    # Papa 837 Ingestion Tests
    @patch("app.services.sqs_job_dispatcher.run_papa_837_ingestion")
    def test_handle_papa_837_ingestion_dict_with_body(self, mock_run):
        """Test Papa 837 ingestion with statusCode/body dict return."""
        mock_run.return_value = {
            "statusCode": 200,
            "body": {"files_processed": 5, "total_size": 4096},
        }

        result = self.dispatcher._handle_papa_837_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "papa_837_ingestion"
        assert result["files_processed"] == 5

    @patch("app.services.sqs_job_dispatcher.run_papa_837_ingestion")
    def test_handle_papa_837_ingestion_dict_with_string_body(self, mock_run):
        """Test Papa 837 ingestion with statusCode and non-dict body."""
        mock_run.return_value = {
            "statusCode": 200,
            "body": "Papa ingestion completed",
        }

        result = self.dispatcher._handle_papa_837_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "papa_837_ingestion"
        assert result["message"] == "Papa ingestion completed"

    @patch("app.services.sqs_job_dispatcher.run_papa_837_ingestion")
    def test_handle_papa_837_ingestion_failure_status(self, mock_run):
        """Test Papa 837 ingestion with failure statusCode."""
        mock_run.return_value = {
            "statusCode": 500,
            "body": {"error": "SFTP connection failed"},
        }

        result = self.dispatcher._handle_papa_837_ingestion({})

        assert result["success"] is False
        assert result["job_type"] == "papa_837_ingestion"

    @patch("app.services.sqs_job_dispatcher.run_papa_837_ingestion")
    def test_handle_papa_837_ingestion_standardized(self, mock_run):
        """Test Papa 837 ingestion with standard dict return."""
        mock_run.return_value = {"success": True, "files_transferred": 3}

        result = self.dispatcher._handle_papa_837_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "papa_837_ingestion"

    @patch("app.services.sqs_job_dispatcher.run_papa_837_ingestion")
    def test_handle_papa_837_ingestion_exception(self, mock_run):
        """Test Papa 837 ingestion handler exception."""
        mock_run.side_effect = Exception("Papa 837 ingestion error")

        result = self.dispatcher._handle_papa_837_ingestion({})

        assert result["success"] is False
        assert "Papa 837 ingestion error" in result["errors"][0]


class TestSQSJobDispatcherMedxoomExport:
    """Test cases for Medxoom export job handling."""

    def setup_method(self):
        """Set up test fixtures."""
        self.dispatcher = SQSJobDispatcher()

    @patch("app.services.sqs_job_dispatcher.run_medxoom_export")
    def test_handle_medxoom_export_success(self, mock_run_medxoom):
        """Test successful Medxoom export."""
        mock_run_medxoom.return_value = {
            "success": True,
            "header_records": 100,
            "detail_records": 250,
            "header_filename": "MX_Claim_Header_20260131_230000.txt",
            "detail_filename": "MX_Claim_Detail_20260131_230000.txt",
            "header_s3_url": "s3://bucket/medxoom/claims/header.txt",
            "detail_s3_url": "s3://bucket/medxoom/claims/detail.txt",
            "processing_time": 45.2,
        }

        message_body = {"job_type": "medxoom_export"}

        result = self.dispatcher._handle_medxoom_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "medxoom_export"
        assert result["header_records"] == 100
        assert result["detail_records"] == 250
        assert "header_s3_url" in result
        assert "detail_s3_url" in result
        mock_run_medxoom.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_medxoom_export")
    def test_handle_medxoom_export_with_parameters(self, mock_run_medxoom):
        """Test Medxoom export with contract and date parameters."""
        mock_run_medxoom.return_value = {
            "success": True,
            "header_records": 50,
            "detail_records": 125,
            "contract_id": "CONTRACT123",
            "date_from": "2024-01-01",
            "date_to": "2024-01-31",
            "header_filename": "MX_Claim_Header_20260131_230000.txt",
            "detail_filename": "MX_Claim_Detail_20260131_230000.txt",
        }

        message_body = {
            "job_type": "medxoom_export",
            "parameters": {
                "contract_id": "CONTRACT123",
                "date_from": "2024-01-01",
                "date_to": "2024-01-31",
            },
        }

        result = self.dispatcher._handle_medxoom_export(message_body)

        assert result["success"] is True
        assert result["contract_id"] == "CONTRACT123"
        assert result["date_from"] == "2024-01-01"
        assert result["date_to"] == "2024-01-31"

        # Verify function was called with correct parameters
        mock_run_medxoom.assert_called_once_with(
            contract_id="CONTRACT123", date_from="2024-01-01", date_to="2024-01-31"
        )

    @patch("app.services.sqs_job_dispatcher.run_medxoom_export")
    def test_handle_medxoom_export_failure(self, mock_run_medxoom):
        """Test Medxoom export failure."""
        mock_run_medxoom.side_effect = Exception("Export failed")

        message_body = {"job_type": "medxoom_export"}

        result = self.dispatcher._handle_medxoom_export(message_body)

        assert result["success"] is False
        assert "Export failed" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_medxoom_export")
    def test_handle_medxoom_export_no_data(self, mock_run_medxoom):
        """Test Medxoom export with no data."""
        mock_run_medxoom.return_value = {
            "success": False,
            "errors": ["No claim header data found for specified filters"],
            "header_records": 0,
            "detail_records": 0,
        }

        message_body = {
            "job_type": "medxoom_export",
            "parameters": {"date_from": "2024-01-01", "date_to": "2024-01-31"},
        }

        result = self.dispatcher._handle_medxoom_export(message_body)

        assert result["success"] is False
        assert "No claim header data found" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_medxoom_export")
    def test_handle_medxoom_export_with_sftp_upload(self, mock_run_medxoom):
        """Test Medxoom export with SFTP upload in production."""
        mock_run_medxoom.return_value = {
            "success": True,
            "header_records": 100,
            "detail_records": 250,
            "header_filename": "MX_Claim_Header_20260131_230000.txt",
            "detail_filename": "MX_Claim_Detail_20260131_230000.txt",
            "header_s3_url": "s3://bucket/medxoom/claims/header.txt",
            "detail_s3_url": "s3://bucket/medxoom/claims/detail.txt",
            "sftp_uploaded": True,
            "sftp_header_path": "/upload/MX_Claim_Header_20260131_230000.txt",
            "sftp_detail_path": "/upload/MX_Claim_Detail_20260131_230000.txt",
        }

        message_body = {"job_type": "medxoom_export"}

        result = self.dispatcher._handle_medxoom_export(message_body)

        assert result["success"] is True
        assert result["sftp_uploaded"] is True
        assert "sftp_header_path" in result
        assert "sftp_detail_path" in result

    @patch("app.services.sqs_job_dispatcher.run_medxoom_export")
    def test_handle_medxoom_export_local_mode(self, mock_run_medxoom):
        """Test Medxoom export in local mode (no S3/SFTP)."""
        mock_run_medxoom.return_value = {
            "success": True,
            "header_records": 100,
            "detail_records": 250,
            "header_filename": "MX_Claim_Header_20260131_230000.txt",
            "detail_filename": "MX_Claim_Detail_20260131_230000.txt",
            "local_header_file": "./medxoom_output/MX_Claim_Header_20260131_230000.txt",
            "local_detail_file": "./medxoom_output/MX_Claim_Detail_20260131_230000.txt",
            "processing_time": 25.5,
        }

        message_body = {"job_type": "medxoom_export"}

        result = self.dispatcher._handle_medxoom_export(message_body)

        assert result["success"] is True
        assert "local_header_file" in result
        assert "local_detail_file" in result
        assert "header_s3_url" not in result  # No S3 upload in local mode

    @patch("app.services.sqs_job_dispatcher.run_medxoom_export")
    def test_dispatch_job_medxoom_export(self, mock_run_medxoom):
        """Test dispatching Medxoom export job through main dispatcher."""
        mock_run_medxoom.return_value = {
            "success": True,
            "header_records": 100,
            "detail_records": 250,
        }

        message_body = {"job_type": "medxoom_export", "job_id": "medxoom_test_001"}

        result = self.dispatcher.dispatch_job(message_body)

        assert result["success"] is True
        assert result["job_type"] == "medxoom_export"
        assert result["job_id"] == "medxoom_test_001"
        assert result["end_time"] is not None

    @patch("app.services.sqs_job_dispatcher.run_medxoom_export")
    def test_handle_medxoom_export_with_warnings(self, mock_run_medxoom):
        """Test Medxoom export with warnings."""
        mock_run_medxoom.return_value = {
            "success": True,
            "header_records": 100,
            "detail_records": 250,
            "header_filename": "MX_Claim_Header_20260131_230000.txt",
            "detail_filename": "MX_Claim_Detail_20260131_230000.txt",
            "warnings": [
                "Removed 5 duplicate header records",
                "Removed 10 duplicate detail records",
            ],
        }

        message_body = {"job_type": "medxoom_export"}

        result = self.dispatcher._handle_medxoom_export(message_body)

        assert result["success"] is True
        assert "warnings" in result
        assert len(result["warnings"]) == 2
        assert "duplicate header records" in result["warnings"][0]


class TestSQSJobDispatcherMissingHandlers:
    """Test cases for handlers that were missing test coverage."""

    def setup_method(self):
        """Set up test fixtures."""
        self.dispatcher = SQSJobDispatcher()

    # Cervey Paidclaims Ingestion Tests
    @patch("app.services.sqs_job_dispatcher.run_cervey_paidclaims_ingestion")
    def test_handle_cervey_paidclaims_ingestion_success(self, mock_run):
        """Test Cervey paid claims ingestion handler success."""
        mock_run.return_value = {"success": True, "files_processed": 8}

        result = self.dispatcher._handle_cervey_paidclaims_ingestion({})

        assert result["success"] is True
        assert result["job_type"] == "cervey_paidclaims_ingestion"
        assert result["files_processed"] == 8
        mock_run.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_cervey_paidclaims_ingestion")
    def test_handle_cervey_paidclaims_ingestion_exception(self, mock_run):
        """Test Cervey paid claims ingestion handler exception."""
        mock_run.side_effect = Exception("Cervey paidclaims error")

        result = self.dispatcher._handle_cervey_paidclaims_ingestion({})

        assert result["success"] is False
        assert "Cervey paidclaims error" in result["errors"][0]

    # Cigna 834 EDI Export Tests
    @patch("app.services.sqs_job_dispatcher.run_cigna_edi_834_export")
    def test_handle_cigna_834_edi_export_bool_success(self, mock_run):
        """Test Cigna 834 EDI export with boolean True return."""
        mock_run.return_value = True

        result = self.dispatcher._handle_cigna_834_edi_export({})

        assert result["success"] is True
        assert result["job_type"] == "cigna_834_edi_export"
        assert "completed successfully" in result["message"]

    @patch("app.services.sqs_job_dispatcher.run_cigna_edi_834_export")
    def test_handle_cigna_834_edi_export_bool_failure(self, mock_run):
        """Test Cigna 834 EDI export with boolean False return."""
        mock_run.return_value = False

        result = self.dispatcher._handle_cigna_834_edi_export({})

        assert result["success"] is False
        assert result["job_type"] == "cigna_834_edi_export"
        assert "failed" in result["message"]

    @patch("app.services.sqs_job_dispatcher.run_cigna_edi_834_export")
    def test_handle_cigna_834_edi_export_dict_return(self, mock_run):
        """Test Cigna 834 EDI export with dict return."""
        mock_run.return_value = {"success": True, "records": 100}

        result = self.dispatcher._handle_cigna_834_edi_export({})

        assert result["success"] is True
        assert result["job_type"] == "cigna_834_edi_export"

    @patch("app.services.sqs_job_dispatcher.run_cigna_edi_834_export")
    def test_handle_cigna_834_edi_export_exception(self, mock_run):
        """Test Cigna 834 EDI export handler exception."""
        mock_run.side_effect = Exception("Cigna 834 export error")

        result = self.dispatcher._handle_cigna_834_edi_export({})

        assert result["success"] is False
        assert "Cigna 834 export error" in result["errors"][0]

    # Scripius EDI Export Tests
    @patch("app.services.sqs_job_dispatcher.run_scripius_edi_export")
    def test_handle_scripius_edi_export_bool_success(self, mock_run):
        """Test Scripius EDI export with boolean True return."""
        mock_run.return_value = True

        result = self.dispatcher._handle_scripius_edi_export({})

        assert result["success"] is True
        assert result["job_type"] == "scripius_edi_export"
        assert "completed successfully" in result["message"]

    @patch("app.services.sqs_job_dispatcher.run_scripius_edi_export")
    def test_handle_scripius_edi_export_bool_failure(self, mock_run):
        """Test Scripius EDI export with boolean False return."""
        mock_run.return_value = False

        result = self.dispatcher._handle_scripius_edi_export({})

        assert result["success"] is False
        assert result["job_type"] == "scripius_edi_export"
        assert "failed" in result["message"]

    @patch("app.services.sqs_job_dispatcher.run_scripius_edi_export")
    def test_handle_scripius_edi_export_dict_return(self, mock_run):
        """Test Scripius EDI export with dict return."""
        mock_run.return_value = {"success": True, "files_generated": 2}

        result = self.dispatcher._handle_scripius_edi_export({})

        assert result["success"] is True
        assert result["job_type"] == "scripius_edi_export"

    @patch("app.services.sqs_job_dispatcher.run_scripius_edi_export")
    def test_handle_scripius_edi_export_exception(self, mock_run):
        """Test Scripius EDI export handler exception."""
        mock_run.side_effect = Exception("Scripius export error")

        result = self.dispatcher._handle_scripius_edi_export({})

        assert result["success"] is False
        assert "Scripius export error" in result["errors"][0]

    # HRI 834 EDI Export Tests
    @patch("app.services.sqs_job_dispatcher.run_hri_834_export")
    def test_handle_hri_834_edi_export_bool_success(self, mock_run):
        """Test HRI 834 EDI export with boolean True return."""
        mock_run.return_value = True

        result = self.dispatcher._handle_hri_834_edi_export({})

        assert result["success"] is True
        assert result["job_type"] == "hri_834_export"
        assert "completed successfully" in result["message"]

    @patch("app.services.sqs_job_dispatcher.run_hri_834_export")
    def test_handle_hri_834_edi_export_bool_failure(self, mock_run):
        """Test HRI 834 EDI export with boolean False return."""
        mock_run.return_value = False

        result = self.dispatcher._handle_hri_834_edi_export({})

        assert result["success"] is False
        assert result["job_type"] == "hri_834_export"
        assert "failed" in result["message"]

    @patch("app.services.sqs_job_dispatcher.run_hri_834_export")
    def test_handle_hri_834_edi_export_dict_return(self, mock_run):
        """Test HRI 834 EDI export with dict return."""
        mock_run.return_value = {"success": True, "records": 75}

        result = self.dispatcher._handle_hri_834_edi_export({})

        assert result["success"] is True
        assert result["job_type"] == "hri_834_export"

    @patch("app.services.sqs_job_dispatcher.run_hri_834_export")
    def test_handle_hri_834_edi_export_exception(self, mock_run):
        """Test HRI 834 EDI export handler exception."""
        mock_run.side_effect = Exception("HRI 834 export error")

        result = self.dispatcher._handle_hri_834_edi_export({})

        assert result["success"] is False
        assert "HRI 834 export error" in result["errors"][0]

    # Cervey Accumulator Export Tests
    @patch("app.services.sqs_job_dispatcher.run_cervey_accumulator_job")
    def test_handle_cervey_accumulator_export_success(self, mock_run):
        """Test Cervey accumulator export handler success."""
        mock_run.return_value = {"success": True, "records_processed": 200}

        result = self.dispatcher._handle_cervey_accumulator_export({})

        assert result["success"] is True
        assert result["job_type"] == "cervey_accumulator_export"
        assert result["records_processed"] == 200
        mock_run.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_cervey_accumulator_job")
    def test_handle_cervey_accumulator_export_exception(self, mock_run):
        """Test Cervey accumulator export handler exception."""
        mock_run.side_effect = Exception("Cervey accumulator error")

        result = self.dispatcher._handle_cervey_accumulator_export({})

        assert result["success"] is False
        assert "Cervey accumulator error" in result["errors"][0]

    # Cervey RX Claim Export Tests
    @patch("app.services.sqs_job_dispatcher.run_cervey_rx_claim_export")
    def test_handle_cervey_rx_claim_export_success(self, mock_run):
        """Test Cervey RX Claim export handler success with service_date."""
        mock_run.return_value = 0

        result = self.dispatcher._handle_cervey_rx_claim_export(
            {"parameters": {"service_date": "2026-03-10"}}
        )

        assert result["success"] is True
        assert result["exit_code"] == 0
        assert result["job_type"] == "cervey_rx_claim_export"
        assert result["service_date"] == "2026-03-10"
        mock_run.assert_called_once_with(service_date="2026-03-10")

    @patch("app.services.sqs_job_dispatcher.run_cervey_rx_claim_export")
    def test_handle_cervey_rx_claim_export_failure(self, mock_run):
        """Test Cervey RX Claim export handler when job returns non-zero exit code."""
        mock_run.return_value = 1

        result = self.dispatcher._handle_cervey_rx_claim_export(
            {"parameters": {"service_date": "2026-03-10"}}
        )

        assert result["success"] is False
        assert result["exit_code"] == 1
        assert result["job_type"] == "cervey_rx_claim_export"

    @patch("app.services.sqs_job_dispatcher.run_cervey_rx_claim_export")
    def test_handle_cervey_rx_claim_export_no_date(self, mock_run):
        """Test Cervey RX Claim export handler with no service_date (defaults to yesterday)."""
        mock_run.return_value = 0

        result = self.dispatcher._handle_cervey_rx_claim_export({})

        assert result["success"] is True
        assert result["service_date"] is None
        mock_run.assert_called_once_with(service_date=None)

    def test_handle_cervey_rx_claim_export_invalid_date_format(self):
        """Test Cervey RX Claim export handler rejects invalid date format."""
        result = self.dispatcher._handle_cervey_rx_claim_export(
            {"parameters": {"service_date": "10-03-2026"}}
        )

        assert result["success"] is False
        assert "YYYY-MM-DD" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_cervey_rx_claim_export")
    def test_handle_cervey_rx_claim_export_exception(self, mock_run):
        """Test Cervey RX Claim export handler when job raises an exception."""
        mock_run.side_effect = Exception("Unexpected RX claim error")

        result = self.dispatcher._handle_cervey_rx_claim_export(
            {"parameters": {"service_date": "2026-03-10"}}
        )

        assert result["success"] is False
        assert "Unexpected RX claim error" in result["errors"][0]

    # AMPS Eligibility Export Tests
    @patch("app.services.sqs_job_dispatcher.run_amps_eligibility_export")
    def test_handle_amps_eligibility_export_int_success(self, mock_run):
        """Test AMPS eligibility export with integer return (success)."""
        mock_run.return_value = 0

        result = self.dispatcher._handle_amps_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "amps_eligibility_export"
        assert result["exit_code"] == 0

    @patch("app.services.sqs_job_dispatcher.run_amps_eligibility_export")
    def test_handle_amps_eligibility_export_int_failure(self, mock_run):
        """Test AMPS eligibility export with integer return (failure)."""
        mock_run.return_value = 1

        result = self.dispatcher._handle_amps_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "amps_eligibility_export"
        assert result["exit_code"] == 1

    @patch("app.services.sqs_job_dispatcher.run_amps_eligibility_export")
    def test_handle_amps_eligibility_export_with_params(self, mock_run):
        """Test AMPS eligibility export with date and limit parameters."""
        mock_run.return_value = 0

        message_body = {
            "parameters": {
                "effective_date_from": "2025-01-01",
                "effective_date_to": "2025-12-31",
                "limit": 5000,
            }
        }

        result = self.dispatcher._handle_amps_eligibility_export(message_body)

        assert result["success"] is True
        assert result["api_params"]["effective_date_from"] == "2025-01-01"
        assert result["api_params"]["limit"] == 5000
        assert result["date_filters"]["effective_date_from"] == "2025-01-01"

    @patch("app.services.sqs_job_dispatcher.run_amps_eligibility_export")
    def test_handle_amps_eligibility_export_limit_cap(self, mock_run):
        """Test AMPS eligibility export caps limit at 10000."""
        mock_run.return_value = 0

        message_body = {"parameters": {"limit": 50000}}

        result = self.dispatcher._handle_amps_eligibility_export(message_body)

        assert result["success"] is True
        assert result["api_params"]["limit"] == 10000

    @patch("app.services.sqs_job_dispatcher.run_amps_eligibility_export")
    def test_handle_amps_eligibility_export_bool_return(self, mock_run):
        """Test AMPS eligibility export with boolean return.

        Note: In Python, bool is a subclass of int, so isinstance(True, int)
        is True. The int branch catches booleans first: True == 0 is False,
        so success becomes False. This tests the actual handler behavior.
        """
        mock_run.return_value = True

        result = self.dispatcher._handle_amps_eligibility_export({})

        # bool is subclass of int; True (==1) != 0, so success is False
        assert result["success"] is False
        assert result["job_type"] == "amps_eligibility_export"
        assert result["exit_code"] == 1  # True as int is 1

    @patch("app.services.sqs_job_dispatcher.run_amps_eligibility_export")
    def test_handle_amps_eligibility_export_dict_return(self, mock_run):
        """Test AMPS eligibility export with dict return."""
        mock_run.return_value = {"success": True, "records": 100}

        result = self.dispatcher._handle_amps_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "amps_eligibility_export"

    @patch("app.services.sqs_job_dispatcher.run_amps_eligibility_export")
    def test_handle_amps_eligibility_export_unexpected_return(self, mock_run):
        """Test AMPS eligibility export with unexpected return type."""
        mock_run.return_value = "unexpected"

        result = self.dispatcher._handle_amps_eligibility_export({})

        assert result["success"] is False
        assert "Unexpected return type" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_amps_eligibility_export")
    def test_handle_amps_eligibility_export_exception(self, mock_run):
        """Test AMPS eligibility export handler exception."""
        mock_run.side_effect = Exception("AMPS service error")

        result = self.dispatcher._handle_amps_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "amps_eligibility_export"
        assert "AMPS service error" in result["errors"][0]

    # Provider Export Tests
    @patch("app.services.sqs_job_dispatcher.run_provider_export")
    def test_handle_provider_export_success(self, mock_run):
        """Test provider export handler success."""
        mock_run.return_value = {"success": True, "records": 150}

        message_body = {
            "parameters": {
                "contract_id": "H8879",
                "vendor_name": "reveleer",
                "is_test": False,
            }
        }

        result = self.dispatcher._handle_provider_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "provider_export"
        mock_run.assert_called_once_with(
            contract_id="H8879", vendor_name="reveleer", is_test=False
        )

    @patch("app.services.sqs_job_dispatcher.run_provider_export")
    def test_handle_provider_export_default_params(self, mock_run):
        """Test provider export handler with default parameters."""
        mock_run.return_value = {"success": True}

        result = self.dispatcher._handle_provider_export({})

        assert result["success"] is True
        mock_run.assert_called_once_with(
            contract_id="H8879", vendor_name="reveleer", is_test=True
        )

    @patch("app.services.sqs_job_dispatcher.run_provider_export")
    def test_handle_provider_export_exception(self, mock_run):
        """Test provider export handler exception."""
        mock_run.side_effect = Exception("Provider export error")

        result = self.dispatcher._handle_provider_export({})

        assert result["success"] is False
        assert result["job_type"] == "provider_export"
        assert "Provider export error" in result["errors"][0]

    # MedWatch Eligibility Export Tests
    @patch("app.services.sqs_job_dispatcher.run_medwatch_eligibility_export")
    def test_handle_medwatch_eligibility_export_int_success(self, mock_run):
        """Test MedWatch eligibility export with integer return (success)."""
        mock_run.return_value = 0

        result = self.dispatcher._handle_medwatch_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "medwatch_eligibility_export"
        assert result["exit_code"] == 0

    @patch("app.services.sqs_job_dispatcher.run_medwatch_eligibility_export")
    def test_handle_medwatch_eligibility_export_int_failure(self, mock_run):
        """Test MedWatch eligibility export with integer return (failure)."""
        mock_run.return_value = 1

        result = self.dispatcher._handle_medwatch_eligibility_export({})

        assert result["success"] is False
        assert result["exit_code"] == 1

    @patch("app.services.sqs_job_dispatcher.run_medwatch_eligibility_export")
    def test_handle_medwatch_eligibility_export_with_params(self, mock_run):
        """Test MedWatch eligibility export with parameters."""
        mock_run.return_value = 0

        message_body = {
            "parameters": {
                "group_id": "TEST123",
                "date_from": "2025-01-01",
                "date_to": "2025-12-31",
            }
        }

        result = self.dispatcher._handle_medwatch_eligibility_export(message_body)

        assert result["success"] is True
        assert result["group_id"] == "TEST123"
        assert result["date_from"] == "2025-01-01"
        assert result["date_to"] == "2025-12-31"
        mock_run.assert_called_once_with(
            group_id="TEST123", date_from="2025-01-01", date_to="2025-12-31"
        )

    @patch("app.services.sqs_job_dispatcher.run_medwatch_eligibility_export")
    def test_handle_medwatch_eligibility_export_bool_return(self, mock_run):
        """Test MedWatch eligibility export with boolean return.

        Note: In Python, bool is a subclass of int, so isinstance(True, int)
        is True. The int branch catches booleans first: True == 0 is False,
        so success becomes False. This tests the actual handler behavior.
        """
        mock_run.return_value = True

        result = self.dispatcher._handle_medwatch_eligibility_export({})

        # bool is subclass of int; True (==1) != 0, so success is False
        assert result["success"] is False
        assert result["job_type"] == "medwatch_eligibility_export"
        assert result["exit_code"] == 1  # True as int is 1

    @patch("app.services.sqs_job_dispatcher.run_medwatch_eligibility_export")
    def test_handle_medwatch_eligibility_export_dict_return(self, mock_run):
        """Test MedWatch eligibility export with dict return."""
        mock_run.return_value = {"success": True, "records": 300}

        result = self.dispatcher._handle_medwatch_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "medwatch_eligibility_export"

    @patch("app.services.sqs_job_dispatcher.run_medwatch_eligibility_export")
    def test_handle_medwatch_eligibility_export_unexpected_return(self, mock_run):
        """Test MedWatch eligibility export with unexpected return type."""
        mock_run.return_value = "unexpected"

        result = self.dispatcher._handle_medwatch_eligibility_export({})

        assert result["success"] is False
        assert "Unexpected return type" in result["errors"][0]

    @patch("app.services.sqs_job_dispatcher.run_medwatch_eligibility_export")
    def test_handle_medwatch_eligibility_export_exception(self, mock_run):
        """Test MedWatch eligibility export handler exception."""
        mock_run.side_effect = Exception("MedWatch service error")

        result = self.dispatcher._handle_medwatch_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "medwatch_eligibility_export"
        assert "MedWatch service error" in result["errors"][0]

    # Nomi Payment Export Tests
    @patch("app.services.sqs_job_dispatcher.NomiPaymentService")
    @patch("app.services.sqs_job_dispatcher.get_nomi_payment_output_directory")
    def test_handle_nomi_payment_export_success(self, mock_get_dir, mock_service_class):
        """Test NOMI payment export handler success."""
        mock_get_dir.return_value = "/tmp/nomi_payment"
        mock_service = Mock()
        mock_service_class.return_value = mock_service
        mock_service.process_payment_file.return_value = True

        message_body = {"parameters": {"paid_date": "2026-03-20"}}

        result = self.dispatcher._handle_nomi_payment_export(message_body)

        assert result["success"] is True
        assert result["job_type"] == "nomi_payment_export"
        assert result["paid_date"] == "2026-03-20"
        mock_service.process_payment_file.assert_called_once_with(
            paid_date="2026-03-20", output_dir="/tmp/nomi_payment"
        )

    @patch("app.services.sqs_job_dispatcher.NomiPaymentService")
    @patch("app.services.sqs_job_dispatcher.get_nomi_payment_output_directory")
    def test_handle_nomi_payment_export_no_date(self, mock_get_dir, mock_service_class):
        """Test NOMI payment export handler without paid_date."""
        mock_get_dir.return_value = "/tmp/nomi_payment"
        mock_service = Mock()
        mock_service_class.return_value = mock_service
        mock_service.process_payment_file.return_value = True

        result = self.dispatcher._handle_nomi_payment_export({})

        assert result["success"] is True
        assert result["paid_date"] is None
        mock_service.process_payment_file.assert_called_once_with(
            paid_date=None, output_dir="/tmp/nomi_payment"
        )

    @patch("app.services.sqs_job_dispatcher.NomiPaymentService")
    @patch("app.services.sqs_job_dispatcher.get_nomi_payment_output_directory")
    def test_handle_nomi_payment_export_failure(self, mock_get_dir, mock_service_class):
        """Test NOMI payment export handler failure."""
        mock_get_dir.return_value = "/tmp/nomi_payment"
        mock_service = Mock()
        mock_service_class.return_value = mock_service
        mock_service.process_payment_file.return_value = False

        result = self.dispatcher._handle_nomi_payment_export({})

        assert result["success"] is False
        assert result["job_type"] == "nomi_payment_export"

    @patch("app.services.sqs_job_dispatcher.NomiPaymentService")
    @patch("app.services.sqs_job_dispatcher.get_nomi_payment_output_directory")
    def test_handle_nomi_payment_export_exception(
        self, mock_get_dir, mock_service_class
    ):
        """Test NOMI payment export handler exception."""
        mock_get_dir.side_effect = Exception("Payment service error")

        result = self.dispatcher._handle_nomi_payment_export({})

        assert result["success"] is False
        assert result["job_type"] == "nomi_payment_export"
        assert "Payment service error" in result["errors"][0]

    # Medxoom Accumulator Export Tests
    @patch("app.services.sqs_job_dispatcher.run_medxoom_accumulator_job")
    def test_handle_medxoom_accumulator_export_success(self, mock_run):
        """Test Medxoom accumulator export handler success."""
        mock_run.return_value = 0

        result = self.dispatcher._handle_medxoom_accumulator_export({})

        assert result["success"] is True
        assert result["job_type"] == "medxoom_accumulator_export"
        assert result["exit_code"] == 0
        mock_run.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_medxoom_accumulator_job")
    def test_handle_medxoom_accumulator_export_failure(self, mock_run):
        """Test Medxoom accumulator export handler failure."""
        mock_run.return_value = 1

        result = self.dispatcher._handle_medxoom_accumulator_export({})

        assert result["success"] is False
        assert result["exit_code"] == 1

    @patch("app.services.sqs_job_dispatcher.run_medxoom_accumulator_job")
    def test_handle_medxoom_accumulator_export_exception(self, mock_run):
        """Test Medxoom accumulator export handler exception."""
        mock_run.side_effect = Exception("Medxoom accumulator error")

        result = self.dispatcher._handle_medxoom_accumulator_export({})

        assert result["success"] is False
        assert result["job_type"] == "medxoom_accumulator_export"
        assert "Medxoom accumulator error" in result["errors"][0]

    # Medxoom Eligibility Export Tests
    @patch("app.services.sqs_job_dispatcher.run_medxoom_eligibility_export")
    def test_handle_medxoom_eligibility_export_success(self, mock_run):
        """Test Medxoom eligibility export handler success."""
        mock_run.return_value = 0

        result = self.dispatcher._handle_medxoom_eligibility_export({})

        assert result["success"] is True
        assert result["job_type"] == "medxoom_eligibility_export"
        assert result["exit_code"] == 0
        mock_run.assert_called_once()

    @patch("app.services.sqs_job_dispatcher.run_medxoom_eligibility_export")
    def test_handle_medxoom_eligibility_export_failure(self, mock_run):
        """Test Medxoom eligibility export handler failure."""
        mock_run.return_value = 1

        result = self.dispatcher._handle_medxoom_eligibility_export({})

        assert result["success"] is False
        assert result["exit_code"] == 1

    @patch("app.services.sqs_job_dispatcher.run_medxoom_eligibility_export")
    def test_handle_medxoom_eligibility_export_exception(self, mock_run):
        """Test Medxoom eligibility export handler exception."""
        mock_run.side_effect = Exception("Medxoom eligibility error")

        result = self.dispatcher._handle_medxoom_eligibility_export({})

        assert result["success"] is False
        assert result["job_type"] == "medxoom_eligibility_export"
        assert "Medxoom eligibility error" in result["errors"][0]

    # B2BI Validation Result Tests
    @patch("app.services.sqs_job_dispatcher.handle_b2bi_validation_event")
    def test_handle_b2bi_validation_result_success(self, mock_handler):
        """Test B2BI validation result handler success."""
        mock_handler.return_value = {"success": True, "validation_status": "valid"}

        message_body = {
            "s3_bucket": "test-bucket",
            "s3_key": "b2bi/output/result.json",
            "s3_event_name": "s3:ObjectCreated:Put",
        }

        result = self.dispatcher._handle_b2bi_validation_result(message_body)

        assert result["success"] is True
        assert result["job_type"] == "b2bi_validation_result"
        mock_handler.assert_called_once_with(message_body)

    @patch("app.services.sqs_job_dispatcher.handle_b2bi_validation_event")
    def test_handle_b2bi_validation_result_failure(self, mock_handler):
        """Test B2BI validation result handler with validation failure."""
        mock_handler.return_value = {
            "success": False,
            "validation_status": "invalid",
            "errors": ["Schema validation failed"],
        }

        result = self.dispatcher._handle_b2bi_validation_result({})

        assert result["success"] is False
        assert result["job_type"] == "b2bi_validation_result"

    @patch("app.services.sqs_job_dispatcher.handle_b2bi_validation_event")
    def test_handle_b2bi_validation_result_exception(self, mock_handler):
        """Test B2BI validation result handler exception."""
        mock_handler.side_effect = Exception("B2BI validation error")

        result = self.dispatcher._handle_b2bi_validation_result({})

        assert result["success"] is False
        assert "B2BI validation error" in result["errors"][0]
