"""Financial data service orchestration."""

from __future__ import annotations

from datetime import date
from typing import Any

from ..errors import bad_request, not_found
from .repository import FinancialDataRepository
from .serialization import serialize_rows, serialize_value

SUPPORTED_OPERATIONS = {"count", "sum", "avg", "min", "max"}


class FinancialDataService:
    def __init__(self, repository: FinancialDataRepository | None = None):
        self.repository = repository or FinancialDataRepository()

    def _source_name(self) -> str:
        if self.repository.database_available():
            return "mysql:" + self.repository.seed_root.name
        return str(self.repository.seed_root)

    def initialize(self) -> dict[str, Any]:
        datasets = self.repository.discover()
        return {
            "dataset_count": len(datasets),
            "data_source": self._source_name(),
            "database_available": self.repository.database_available(),
        }

    def list_datasets(self) -> list[dict[str, Any]]:
        result = []
        for descriptor in self.repository.discover().values():
            fields = self.repository.fields(descriptor.name)
            result.append({
                "dataset": descriptor.name,
                "source_type": descriptor.source_type,
                "source_path": descriptor.source_path,
                "field_count": len(fields),
                "record_count": self.repository.count(descriptor.name),
                "fields": [field["name"] for field in fields],
            })
        return result

    def metadata(self, dataset: str) -> dict[str, Any]:
        descriptor = self.repository._descriptor(dataset)
        fields = self.repository.fields(dataset)
        return {
            "dataset": dataset,
            "source_type": descriptor.source_type,
            "source_path": descriptor.source_path,
            "record_count": self.repository.count(dataset),
            "fields": fields,
        }

    def range(self, dataset: str, field: str) -> dict[str, Any]:
        values = self.repository.range(dataset, field)
        return {
            "range": serialize_value(values),
            "metadata": {
                "dataset": dataset,
                "data_source": self._source_name(),
                "field": field,
                "range_basis": "all non-null values in the dataset",
            },
        }

    def query(
        self,
        *,
        dataset: str,
        fields: list[str] | None = None,
        filters: dict[str, Any] | None = None,
        date_field: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        available_fields = [field["name"] for field in self.repository.fields(dataset)]
        selected_fields = fields or available_fields
        if start_date and end_date and start_date > end_date:
            raise bad_request("INVALID_DATE_RANGE", "start_date must not be after end_date")
        if (start_date or end_date) and not date_field:
            raise bad_request("DATE_FIELD_REQUIRED", "date_field is required for a date range")
        rows, total = self.repository.query(
            dataset=dataset,
            fields=selected_fields,
            filters=filters or {},
            date_field=date_field,
            start_date=start_date,
            end_date=end_date,
            offset=offset,
            limit=limit,
        )
        return {
            "records": serialize_rows(rows),
            "metadata": {
                "dataset": dataset,
                "data_source": self._source_name(),
                "query_conditions": {
                    "filters": serialize_value(filters or {}),
                    "date_field": date_field,
                    "start_date": serialize_value(start_date),
                    "end_date": serialize_value(end_date),
                },
                "returned_fields": selected_fields,
                "record_count": total,
                "returned_count": len(rows),
                "offset": offset,
                "limit": limit,
            },
        }

    def statistics(
        self,
        *,
        dataset: str,
        field: str | None,
        operations: list[str],
        filters: dict[str, Any] | None = None,
        date_field: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> dict[str, Any]:
        unknown = sorted(set(operations) - SUPPORTED_OPERATIONS)
        if unknown:
            raise bad_request("INVALID_OPERATION", f"Unsupported operations: {', '.join(unknown)}")
        values, matched_count = self.repository.aggregate(
            dataset=dataset,
            field=field,
            operations=operations,
            filters=filters or {},
            date_field=date_field,
            start_date=start_date,
            end_date=end_date,
        )
        return {
            "metrics": serialize_value(values),
            "metadata": {
                "dataset": dataset,
                "data_source": self._source_name(),
                "query_conditions": {
                    "filters": serialize_value(filters or {}),
                    "date_field": date_field,
                    "start_date": serialize_value(start_date),
                    "end_date": serialize_value(end_date),
                },
                "field": field,
                "operations": operations,
                "matched_count": matched_count,
                "statistics_basis": "all records matching the query conditions",
            },
        }

    def metric(self, metric_code: str) -> dict[str, Any]:
        result = self.query(dataset="business_metric_dict", filters={"metric_code": metric_code, "yn": 1}, limit=1)
        if not result["records"]:
            raise not_found("METRIC_NOT_FOUND", f"Metric does not exist: {metric_code}")
        return {"record": result["records"][0], "metadata": result["metadata"]}


