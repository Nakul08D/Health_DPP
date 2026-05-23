from typing import Optional

import pytest
from unittest.mock import MagicMock

from app.services.base_service import BaseService


class DummyGenerator:
    def __init__(self, path: str):
        self.path = path

    def generate_filename(self, date_str: Optional[str] = None, timestamp_str: Optional[str] = None) -> str:
        return "file.txt"

    def generate_file(self, records, output_path):
        return {"success": True, "filename": "file.txt", "records_processed": len(records), "total_input_records": len(records)}


class DummyService(BaseService):
    api_path = "/dummy/accumulator"
    vendor_name = "dummy"
    s3_prefix = "dummy/accumulator"
    default_remote_directory = "/dummy"
    config_default_path = "app/config/dummy.json"
    generator_class = DummyGenerator


@pytest.fixture
def service():
    svc = DummyService()
    svc.rest_client = MagicMock()
    svc.secrets_manager = MagicMock()
    return svc


def test_build_api_params_default(service):
    params = service._build_api_params(None)
    assert params["limit"] == 1000


def test_build_api_params_existing(service):
    params = service._build_api_params({"limit": 5})
    assert params["limit"] == 5


def test_fetch_page_invalid_response(service):
    service.rest_client.fetch_data = MagicMock(return_value="invalid")
    params = {"limit": 10}
    result = service._fetch_page(params, 1)
    assert result is None


def test_should_continue_pagination_true(service):
    assert service._should_continue_pagination({"has_next": True, "total_pages": 3}, 1)


def test_should_continue_pagination_false(service):
    assert not service._should_continue_pagination({"has_next": False}, 1)


def test_handle_upload_results_success(tmp_path, service):
    f = tmp_path / "x.txt"
    f.write_text("x")

    result = service._handle_upload_results(
        [("S3", True), ("SFTP", False)],
        str(f)
    )
    assert result is True
    assert not f.exists()


def test_handle_upload_results_failure(tmp_path, service):
    f = tmp_path / "x.txt"
    f.write_text("x")

    result = service._handle_upload_results(
        [("S3", False), ("SFTP", False)],
        str(f)
    )
    assert result is False
    assert f.exists()


def test_perform_uploads(service):
    service._upload_to_s3 = MagicMock(return_value=True)
    service.upload_to_sftp = MagicMock(return_value=False)
    service._handle_upload_results = MagicMock(return_value=True)

    assert service._perform_uploads("x", "y") is True


def test_process_accumulator_no_data(service):
    service.fetch_accumulator_data = MagicMock(return_value=[])
    assert service.process_accumulator_file() is False


def test_process_accumulator_local_env(service, monkeypatch):
    monkeypatch.setattr(service, "api_env", "local")
    service.fetch_accumulator_data = MagicMock(return_value=[{"x": 1}])
    assert service.process_accumulator_file() is True


def test_process_accumulator_exception(service):
    service.fetch_accumulator_data = MagicMock(side_effect=Exception("boom"))
    assert service.process_accumulator_file() is False
