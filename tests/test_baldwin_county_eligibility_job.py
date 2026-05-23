"""
Integration tests for Baldwin County Eligibility Job
"""

import unittest
from unittest.mock import patch, Mock
import os

from app.jobs.baldwin_county_eligibility_job import run_baldwin_county_eligibility_ingestion


class TestBaldwinCountyEligibilityJob(unittest.TestCase):
    """Integration test cases for Baldwin County eligibility job"""

    @patch('app.jobs.baldwin_county_eligibility_job.BaldwinCountyEligibilityService')
    def test_job_success_no_files(self, mock_service_class):
        """Test job execution when no files are available"""
        mock_service = Mock()
        mock_service.process_eligibility_files.return_value = {
            "success": True,
            "files_processed": 0,
            "files_found": [],
            "message": "No files to process"
        }
        mock_service_class.return_value = mock_service

        result = run_baldwin_county_eligibility_ingestion()

        self.assertEqual(result["statusCode"], 200)
        self.assertTrue(result["body"]["success"])

    @patch('app.jobs.baldwin_county_eligibility_job.BaldwinCountyEligibilityService')
    def test_job_success_with_files(self, mock_service_class):
        """Test job execution when files are processed successfully"""
        mock_service = Mock()
        mock_service.process_eligibility_files.return_value = {
            "success": True,
            "files_processed": 2,
            "files_failed": 0,
            "results": [
                {"success": True, "file": "test1.csv", "records_processed": 100},
                {"success": True, "file": "test2.csv", "records_processed": 150}
            ],
            "message": "Processed 2/2 files successfully"
        }
        mock_service_class.return_value = mock_service

        result = run_baldwin_county_eligibility_ingestion()

        self.assertEqual(result["statusCode"], 200)
        self.assertTrue(result["body"]["success"])
        self.assertEqual(result["body"]["files_processed"], 2)

    @patch('app.jobs.baldwin_county_eligibility_job.BaldwinCountyEligibilityService')
    def test_job_with_failures(self, mock_service_class):
        """Test job execution when some files fail to process"""
        mock_service = Mock()
        mock_service.process_eligibility_files.return_value = {
            "success": False,
            "files_processed": 1,
            "files_failed": 1,
            "results": [
                {"success": True, "file": "test1.csv", "records_processed": 100},
                {"success": False, "file": "test2.csv", "error": "Parse error"}
            ],
            "message": "Processed 1/2 files successfully"
        }
        mock_service_class.return_value = mock_service

        result = run_baldwin_county_eligibility_ingestion()

        self.assertEqual(result["statusCode"], 500)
        self.assertFalse(result["body"]["success"])

    @patch('app.jobs.baldwin_county_eligibility_job.BaldwinCountyEligibilityService')
    def test_job_exception_handling(self, mock_service_class):
        """Test job handles unexpected exceptions"""
        mock_service_class.side_effect = Exception("Unexpected error")

        result = run_baldwin_county_eligibility_ingestion()

        self.assertEqual(result["statusCode"], 500)
        self.assertFalse(result["body"]["success"])
        self.assertIn("error", result["body"])

    @patch('app.jobs.baldwin_county_eligibility_job.BaldwinCountyEligibilityService')
    @patch.dict(os.environ, {'API_ENV': 'production'})
    def test_job_production_environment(self, mock_service_class):
        """Test job respects production environment setting"""
        mock_service = Mock()
        mock_service.process_eligibility_files.return_value = {
            "success": True,
            "files_processed": 1,
            "message": "Processed 1/1 files successfully"
        }
        mock_service_class.return_value = mock_service

        result = run_baldwin_county_eligibility_ingestion()

        self.assertEqual(result["statusCode"], 200)
        # Verify service was initialized
        mock_service_class.assert_called_once()


class TestBaldwinCountyEndToEndWorkflow(unittest.TestCase):
    """End-to-end workflow tests (these would require test SFTP setup)"""

    def test_end_to_end_workflow_placeholder(self):
        """
        Placeholder for end-to-end integration test.

        This test would require:
        1. Test SFTP server with /Eligibility/In directory
        2. Sample CSV file in test directory
        3. Test S3 bucket for archiving
        4. Mock Cervey SFTP for delivery

        Example implementation:
        def test_end_to_end_workflow(self):
            # 1. Upload test CSV to test SFTP
            # 2. Run the job
            # 3. Verify CSV archived to S3
            # 4. Verify Excel generated
            # 5. Verify Excel uploaded to S3
            # 6. Verify Excel uploaded to Cervey SFTP (prod only)
            # 7. Verify CSV moved to /Eligibility/Processed
            pass
        """
        self.skipTest("End-to-end test requires test SFTP and S3 infrastructure")


if __name__ == '__main__':
    unittest.main()
