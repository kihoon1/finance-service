"""Read-only repositories for MySQL tables and authoritative seed CSV files."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pymysql

from ..config import DB_CONFIG, FINANCE_SEED_PATH
from ..errors import AppError, bad_request, not_found

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True, slots=True)
class DatasetDescriptor:
    name: str
    source_type: str
    source_path: str | None


class FinancialDataRepository:
    def __init__(self, seed_root: Path = FINANCE_SEED_PATH, use_database: bool = True):
        self.seed_root = seed_root.resolve()
        self.use_database = use_database
        self._database_status: bool | None = None
        self._dataset_cache: dict[str, DatasetDescriptor] | None = None

    def database_available(self) -> bool:
        if not self.use_database:
            return False
        if self._database_status is not None:
            return self._database_status
        try:
            connection = pymysql.connect(**DB_CONFIG, connect_timeout=1)
            connection.close()
            self._database_status = True
        except Exception:
            self._database_status = False
        return self._database_status

    def discover(self) -> dict[str, DatasetDescriptor]:
        if self._dataset_cache is not None:
            return self._dataset_cache
        datasets = self._seed_datasets()
        if self.database_available():
            for row in self._db_fetch_all(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = %s ORDER BY table_name",
                (DB_CONFIG["database"],),
            ):
                name = str(row["table_name"])
                datasets[name] = DatasetDescriptor(name, "mysql", None)
        if not datasets:
            raise AppError(503, "DATA_SOURCE_UNAVAILABLE", "No financial datasets are available")
        self._dataset_cache = datasets
        return datasets

    def fields(self, dataset: str) -> list[dict[str, Any]]:
        descriptor = self._descriptor(dataset)
        if descriptor.source_type == "mysql":
            rows = self._db_fetch_all(
                """
                SELECT column_name, data_type, is_nullable, column_comment, ordinal_position
                FROM information_schema.columns
                WHERE table_schema = %s AND table_name = %s
                ORDER BY ordinal_position
                """,
                (DB_CONFIG["database"], dataset),
            )
            return [
                {
                    "name": row["column_name"],
                    "type": row["data_type"],
                    "nullable": row["is_nullable"] == "YES",
                    "description": row["column_comment"] or None,
                }
                for row in rows
            ]
        header, rows = self._csv_header_samples(descriptor)
        return [
            {
                "name": field,
                "type": self._infer_type(field, rows),
                "nullable": any(row.get(field) is None for row in rows),
                "description": None,
            }
            for field in header
        ]

    def count(self, dataset: str) -> int:
        descriptor = self._descriptor(dataset)
        if descriptor.source_type == "mysql":
            row = self._db_fetch_one(f"SELECT COUNT(*) AS total FROM `{dataset}`")
            return int(row["total"]) if row else 0
        return sum(1 for _ in self._csv_rows(descriptor))

    def query(
        self,
        *,
        dataset: str,
        fields: list[str],
        filters: dict[str, Any],
        date_field: str | None,
        start_date: date | None,
        end_date: date | None,
        offset: int,
        limit: int,
    ) -> tuple[list[dict[str, Any]], int]:
        descriptor = self._descriptor(dataset)
        valid_fields = {field["name"] for field in self.fields(dataset)}
        self._validate_fields(dataset, valid_fields, fields + list(filters) + ([date_field] if date_field else []))
        if descriptor.source_type == "mysql":
            return self._query_mysql(dataset, fields, filters, date_field, start_date, end_date, offset, limit)
        matched = [
            row
            for row in self._csv_rows(descriptor)
            if self._matches(row, filters, date_field, start_date, end_date)
        ]
        return ([{field: row.get(field) for field in fields} for row in matched[offset : offset + limit]], len(matched))

    def range(self, dataset: str, field: str) -> dict[str, Any]:
        descriptor = self._descriptor(dataset)
        valid_fields = {item["name"] for item in self.fields(dataset)}
        self._validate_fields(dataset, valid_fields, [field])
        if descriptor.source_type == "mysql":
            row = self._db_fetch_one(
                f"SELECT MIN(`{field}`) AS minimum, MAX(`{field}`) AS maximum FROM `{dataset}`"
            ) or {}
            return {"minimum": row.get("minimum"), "maximum": row.get("maximum")}
        values = [row.get(field) for row in self._csv_rows(descriptor) if row.get(field) is not None]
        if not values:
            return {"minimum": None, "maximum": None}
        try:
            return {"minimum": min(values), "maximum": max(values)}
        except TypeError as exc:
            raise bad_request("FIELD_NOT_ORDERABLE", f"Field cannot be used for range queries: {field}") from exc

    def aggregate(
        self,
        *,
        dataset: str,
        field: str | None,
        operations: list[str],
        filters: dict[str, Any],
        date_field: str | None,
        start_date: date | None,
        end_date: date | None,
    ) -> tuple[dict[str, Any], int]:
        descriptor = self._descriptor(dataset)
        valid_fields = {item["name"] for item in self.fields(dataset)}
        self._validate_fields(dataset, valid_fields, list(filters) + ([field] if field else []) + ([date_field] if date_field else []))
        if descriptor.source_type == "mysql":
            expressions = []
            for operation in operations:
                if operation == "count":
                    expressions.append(f"COUNT({f'`{field}`' if field else '*'}) AS `count`")
                else:
                    expressions.append(f"{operation.upper()}(`{field}`) AS `{operation}`")
            where_sql, params = self._mysql_conditions(filters, date_field, start_date, end_date)
            row = self._db_fetch_one(f"SELECT {', '.join(expressions)} FROM `{dataset}` {where_sql}", tuple(params)) or {}
            count_row = self._db_fetch_one(f"SELECT COUNT(*) AS total FROM `{dataset}` {where_sql}", tuple(params))
            return ({operation: row.get(operation) for operation in operations}, int(count_row["total"]) if count_row else 0)
        rows = [row for row in self._csv_rows(descriptor) if self._matches(row, filters, date_field, start_date, end_date)]
        values = [self._decimal(row.get(field)) for row in rows] if field else []
        numeric = [value for value in values if value is not None]
        result: dict[str, Any] = {}
        for operation in operations:
            if operation == "count":
                result[operation] = len(numeric) if field else len(rows)
            elif not numeric:
                result[operation] = None
            elif operation == "sum":
                result[operation] = sum(numeric, Decimal("0"))
            elif operation == "avg":
                result[operation] = sum(numeric, Decimal("0")) / len(numeric)
            elif operation == "min":
                result[operation] = min(numeric)
            elif operation == "max":
                result[operation] = max(numeric)
        return result, len(rows)

    def _descriptor(self, dataset: str) -> DatasetDescriptor:
        self._identifier(dataset)
        descriptor = self.discover().get(dataset)
        if descriptor is None:
            raise not_found("DATASET_NOT_FOUND", f"Financial dataset does not exist: {dataset}")
        return descriptor

    def _seed_datasets(self) -> dict[str, DatasetDescriptor]:
        if not self.seed_root.is_dir():
            return {}
        result = {}
        for path in sorted(self.seed_root.rglob("*.csv")):
            if path.stem in result:
                raise AppError(503, "DUPLICATE_DATASET", f"Duplicate seed dataset: {path.stem}")
            result[path.stem] = DatasetDescriptor(path.stem, "csv", str(path.relative_to(self.seed_root)))
        return result

    def _query_mysql(self, dataset: str, fields: list[str], filters: dict[str, Any], date_field: str | None, start_date: date | None, end_date: date | None, offset: int, limit: int) -> tuple[list[dict[str, Any]], int]:
        where_sql, params = self._mysql_conditions(filters, date_field, start_date, end_date)
        columns = ", ".join(f"`{field}`" for field in fields)
        rows = self._db_fetch_all(f"SELECT {columns} FROM `{dataset}` {where_sql} LIMIT %s OFFSET %s", tuple(params + [limit, offset]))
        total = self._db_fetch_one(f"SELECT COUNT(*) AS total FROM `{dataset}` {where_sql}", tuple(params))
        return rows, int(total["total"]) if total else 0

    def _mysql_conditions(self, filters: dict[str, Any], date_field: str | None, start_date: date | None, end_date: date | None) -> tuple[str, list[Any]]:
        clauses = []
        params: list[Any] = []
        for field, expected in filters.items():
            values = expected if isinstance(expected, list) else [expected]
            placeholders = ", ".join(["%s"] * len(values))
            clauses.append(f"`{field}` IN ({placeholders})")
            params.extend(values)
        if date_field and start_date:
            clauses.append(f"DATE(`{date_field}`) >= %s")
            params.append(start_date)
        if date_field and end_date:
            clauses.append(f"DATE(`{date_field}`) <= %s")
            params.append(end_date)
        return (f"WHERE {' AND '.join(clauses)}" if clauses else "", params)

    def _csv_header_samples(self, descriptor: DatasetDescriptor) -> tuple[list[str], list[dict[str, Any]]]:
        rows = []
        iterator = self._csv_rows(descriptor)
        for _ in range(25):
            try:
                rows.append(next(iterator))
            except StopIteration:
                break
        path = self.seed_root / str(descriptor.source_path)
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            header = next(csv.reader(handle), [])
        return header, rows

    def _csv_rows(self, descriptor: DatasetDescriptor):
        path = self.seed_root / str(descriptor.source_path)
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                yield {key: self._parse(value) for key, value in row.items() if key is not None}

    @staticmethod
    def _matches(row: dict[str, Any], filters: dict[str, Any], date_field: str | None, start_date: date | None, end_date: date | None) -> bool:
        for field, expected in filters.items():
            values = expected if isinstance(expected, list) else [expected]
            if not any(str(row.get(field)).casefold() == str(value).casefold() for value in values):
                return False
        if date_field:
            value = row.get(date_field)
            current = value.date() if isinstance(value, datetime) else value if isinstance(value, date) else None
            if current is None or (start_date and current < start_date) or (end_date and current > end_date):
                return False
        return True

    @staticmethod
    def _validate_fields(dataset: str, valid: set[str], fields: list[str | None]) -> None:
        missing = [str(field) for field in fields if field and field not in valid]
        if missing:
            raise not_found("FIELD_NOT_FOUND", f"Fields do not exist in dataset {dataset}: {', '.join(missing)}")

    @staticmethod
    def _identifier(value: str) -> None:
        if not IDENTIFIER.fullmatch(value):
            raise bad_request("INVALID_IDENTIFIER", f"Invalid dataset or field identifier: {value}")

    @staticmethod
    def _infer_type(field: str, rows: list[dict[str, Any]]) -> str:
        for row in rows:
            value = row.get(field)
            if value is not None:
                return "datetime" if isinstance(value, datetime) else "date" if isinstance(value, date) else "integer" if isinstance(value, int) else "decimal" if isinstance(value, Decimal) else "string"
        return "unknown"

    @staticmethod
    def _parse(value: str | None) -> Any:
        if value is None or not value.strip():
            return None
        value = value.strip()
        if " " in value or "T" in value:
            try:
                return datetime.fromisoformat(value)
            except ValueError:
                pass
        if len(value) == 10:
            try:
                return date.fromisoformat(value)
            except ValueError:
                pass
        try:
            number = Decimal(value)
            return int(number) if number == number.to_integral_value() and "." not in value else number
        except InvalidOperation:
            return value

    @staticmethod
    def _decimal(value: Any) -> Decimal | None:
        try:
            return Decimal(str(value)) if value is not None else None
        except InvalidOperation:
            return None

    @staticmethod
    def _db_fetch_all(sql: str, params: tuple[Any, ...] | None = None) -> list[dict[str, Any]]:
        connection = pymysql.connect(**DB_CONFIG, cursorclass=pymysql.cursors.DictCursor)
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                return [{str(key).lower(): value for key, value in row.items()} for row in cursor.fetchall()]
        finally:
            connection.close()

    @classmethod
    def _db_fetch_one(cls, sql: str, params: tuple[Any, ...] | None = None) -> dict[str, Any] | None:
        rows = cls._db_fetch_all(sql, params)
        return rows[0] if rows else None


