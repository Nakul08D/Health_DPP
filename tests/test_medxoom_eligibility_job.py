"""
Comprehensive test suite for Medxoom Eligibility Job.
"""

import os
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.jobs.medxoom_eligibility_job import main


class TestMedxoomEligibilityJob:

    @patch("app.jobs.medxoom_eligibility_job.MedxoomEligibilityService")
    def test_main_success(self, mock_service):
        mock_instance = mock_service.return_value
        mock_instance.process_eligibility_file.return_value = True

        with patch.dict(os.environ, {"API_ENV": "local"}):
            exit_code = main()

        assert exit_code == 0
        mock_instance.process_eligibility_file.assert_called_once()

    @patch("app.jobs.medxoom_eligibility_job.MedxoomEligibilityService")
    def test_main_failure(self, mock_service):
        mock_instance = mock_service.return_value
        mock_instance.process_eligibility_file.return_value = False

        with patch.dict(os.environ, {"API_ENV": "local"}):
            exit_code = main()

        assert exit_code == 1

    @patch("app.jobs.medxoom_eligibility_job.MedxoomEligibilityService")
    def test_main_exception(self, mock_service):
        mock_service.side_effect = Exception("Unexpected error")

        with patch.dict(os.environ, {"API_ENV": "local"}):
            exit_code = main()

        assert exit_code == 1
