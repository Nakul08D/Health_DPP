import os
import sys
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.append(str(Path(__file__).parent.parent))

from app.services.medxoom_eligibility_service import MedxoomEligibilityService


@pytest.fixture
def service():
    with patch.dict(os.environ, {"API_ENV": "local"}):
        return MedxoomEligibilityService()


class TestFetchMemberData:

    def test_fetch_member_data_success_single_page(self, service):
        service.rest_client.fetch_data = MagicMock(return_value={
            "data": [{"id": 1}],
            "pagination": {"has_next": False, "total_pages": 1}
        })

        result = service.fetch_member_data()

        assert result == [{"id": 1}]

    def test_fetch_member_data_empty_response(self, service):
        service.rest_client.fetch_data = MagicMock(return_value={
            "data": [],
            "pagination": {}
        })

        result = service.fetch_member_data()

        assert result == []

    def test_fetch_member_data_invalid_response(self, service):
        service.rest_client.fetch_data = MagicMock(return_value="invalid")

        result = service.fetch_member_data()

        assert result == []


class TestProcessEligibilityFile:

    @patch.object(MedxoomEligibilityService, "fetch_member_data")
    @patch.object(MedxoomEligibilityService, "_generate_file_path")
    def test_no_member_data(self, mock_path, mock_fetch, service):
        mock_fetch.return_value = []
        mock_path.return_value = ("file.txt", "file.txt")

        result = service.process_eligibility_file()

        assert result is False

    @patch.object(MedxoomEligibilityService, "fetch_member_data")
    @patch.object(MedxoomEligibilityService, "_generate_file_path")
    def test_file_generation_failure(self, mock_path, mock_fetch, service):
        mock_fetch.return_value = [{"id": 1}]
        mock_path.return_value = ("file.txt", "file.txt")
        service.generator.generate_file = MagicMock(
            return_value={"success": False, "error": "failure"}
        )

        result = service.process_eligibility_file()

        assert result is False

    @patch.object(MedxoomEligibilityService, "fetch_member_data")
    @patch.object(MedxoomEligibilityService, "_generate_file_path")
    def test_local_env_success(self, mock_path, mock_fetch, service):
        mock_fetch.return_value = [{"id": 1}]
        mock_path.return_value = ("file.txt", "file.txt")
        service.generator.generate_file = MagicMock(
            return_value={
                "success": True,
                "filename": "file.txt",
                "records_processed": 1,
                "total_input_records": 1,
            }
        )

        result = service.process_eligibility_file()

        assert result is True
