from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.data.repository import FinancialDataRepository
from app.data.router import get_data_service
from app.data.service import FinancialDataService
from app.main import app


@pytest.fixture()
def service(tmp_path: Path) -> FinancialDataService:
    root = tmp_path / "seeds"
    root.mkdir()
    with (root / "sample.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["id", "market", "industry", "stat_date", "amount"])
        writer.writeheader()
        writer.writerows([
            {"id": "1", "market": "A", "industry": "bank", "stat_date": "2025-01-01", "amount": "10.50"},
            {"id": "2", "market": "A", "industry": "fund", "stat_date": "2025-01-02", "amount": "20.00"},
            {"id": "3", "market": "B", "industry": "bank", "stat_date": "2025-02-01", "amount": "30.00"},
        ])
    return FinancialDataService(FinancialDataRepository(root, use_database=False))


@pytest.fixture()
def client(service: FinancialDataService):
    app.dependency_overrides[get_data_service] = lambda: service
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_discovery_fields_and_metadata(service: FinancialDataService) -> None:
    assert service.initialize() == {
        "dataset_count": 1,
        "data_source": str(service.repository.seed_root),
        "database_available": False,
    }
    assert service.list_datasets()[0]["dataset"] == "sample"
    assert service.range("sample", "stat_date")["range"] == {"minimum": "2025-01-01", "maximum": "2025-02-01"}
    metadata = service.metadata("sample")
    assert {item["name"] for item in metadata["fields"]} == {"id", "market", "industry", "stat_date", "amount"}


def test_query_filters_projection_date_range_and_empty(service: FinancialDataService) -> None:
    result = service.query(
        dataset="sample",
        fields=["id", "amount"],
        filters={"market": "A", "industry": "fund"},
        date_field="stat_date",
        start_date=date(2025, 1, 2),
        end_date=date(2025, 1, 2),
        offset=0,
        limit=100,
    )
    assert result["records"] == [{"id": 2, "amount": "20.00"}]
    assert service.query(dataset="sample", filters={"market": "none"}, limit=100)["records"] == []


def test_statistics_and_invalid_dataset_field(service: FinancialDataService) -> None:
    result = service.statistics(dataset="sample", field="amount", operations=["count", "sum", "avg", "min", "max"])
    assert result["metrics"]["count"] == 3
    assert result["metrics"]["sum"] == "60.50"
    assert result["metrics"]["avg"].startswith("20.1666")
    with pytest.raises(Exception, match="does not exist"):
        service.query(dataset="missing", limit=10)
    with pytest.raises(Exception, match="Fields do not exist"):
        service.query(dataset="sample", fields=["missing"], limit=10)


def test_api_routes_success_empty_and_json_serialization(client: TestClient) -> None:
    datasets = client.get("/api/v1/data/datasets")
    metadata = client.get("/api/v1/data/datasets/sample/metadata")
    data_range = client.get("/api/v1/data/datasets/sample/ranges?field=stat_date")
    record = client.get("/api/v1/data/datasets/sample/records/2?key_field=id")
    query = client.post(
        "/api/v1/data/query",
        json={"dataset": "sample", "fields": ["id", "amount"], "filters": {"market": "A"}},
    )
    empty = client.post("/api/v1/data/query", json={"dataset": "sample", "filters": {"market": "none"}})
    statistics = client.post(
        "/api/v1/data/statistics",
        json={"dataset": "sample", "field": "amount", "operations": ["count", "sum"]},
    )
    assert datasets.status_code == metadata.status_code == data_range.status_code == record.status_code == query.status_code == statistics.status_code == 200
    assert data_range.json()["data"] == {"minimum": "2025-01-01", "maximum": "2025-02-01"}
    assert query.json()["data"] == [{"id": 1, "amount": "10.50"}, {"id": 2, "amount": "20.00"}]
    assert empty.json()["data"] == []
    assert statistics.json()["data"] == {"count": 3, "sum": "60.50"}
    assert set(query.json()) == {"status", "code", "message", "request_id", "data", "metadata"}


def test_api_structured_errors(client: TestClient) -> None:
    missing_parameter = client.post("/api/v1/data/query", json={})
    invalid_parameter = client.post("/api/v1/data/query", json={"dataset": "sample", "limit": 0})
    missing_dataset = client.post("/api/v1/data/query", json={"dataset": "missing"})
    missing_field = client.post("/api/v1/data/query", json={"dataset": "sample", "fields": ["missing"]})
    missing_record = client.get("/api/v1/data/datasets/sample/records/99?key_field=id")
    invalid_date = client.post("/api/v1/data/query", json={"dataset": "sample", "start_date": "2025-01-01"})
    assert missing_parameter.status_code == invalid_parameter.status_code == invalid_date.status_code == 422
    assert missing_dataset.status_code == missing_field.status_code == missing_record.status_code == 404
    for response in (missing_parameter, invalid_parameter, missing_dataset, missing_field, missing_record, invalid_date):
        assert response.json()["status"] == "error"
        assert response.json()["data"] is None
