from unittest.mock import MagicMock

import pytest

from app.services.provider_demographic_service import ProviderDemographicService


@pytest.fixture
def service(tmp_path):
    svc = ProviderDemographicService(config_path="app/config/provider_demographic_layout.json")
    svc.rest_client = MagicMock()
    svc.generator = MagicMock()
    svc.generator.generate_filename.return_value = "file.txt"
    svc.generator.generate_file.return_value = {"success": True}
    return svc


def test_fetch_provider_data_pagination(service):
    service.rest_client.fetch_data.side_effect = [
        {"data": [{"id": 1}], "pagination": {"pages": 2, "total": 2, "limit": 1}},
        {"data": [{"id": 2}], "pagination": {"pages": 2, "total": 2, "limit": 1}},
    ]

    results = service.fetch_provider_data(group_id="HMH8879", params={"limit": 1})
    assert results == [{"id": 1}, {"id": 2}]


def test_fetch_page_invalid_response(service):
    service.rest_client.fetch_data.return_value = []
    data, pagination = service._fetch_page({"limit": 1}, 1)
    assert data == []
    assert pagination == {}


def test_fetch_page_valid_response(service):
    service.rest_client.fetch_data.return_value = {
        "data": [{"id": 1}],
        "pagination": {"pages": 1, "total": 1, "limit": 1},
    }
    data, pagination = service._fetch_page({"limit": 1}, 1)
    assert data == [{"id": 1}]
    assert pagination == {"pages": 1, "total": 1, "limit": 1}


def test_process_provider_demographic_no_data(service):
    service.fetch_provider_data = MagicMock(return_value=[])
    assert service.process_provider_demographic_file() is False


def test_process_provider_demographic_local(service, monkeypatch):
    monkeypatch.setattr(service, "api_env", "local")
    service.fetch_provider_data = MagicMock(return_value=[{"x": 1}])
    service._perform_uploads = MagicMock(return_value=True)

    assert service.process_provider_demographic_file() is True
    service._perform_uploads.assert_not_called()


def test_process_provider_demographic_non_local(service, monkeypatch):
    monkeypatch.setattr(service, "api_env", "production")
    service.fetch_provider_data = MagicMock(return_value=[{"x": 1}])
    service._perform_uploads = MagicMock(return_value=True)

    assert service.process_provider_demographic_file() is True
    service._perform_uploads.assert_called_once()
