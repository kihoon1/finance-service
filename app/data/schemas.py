"""Request models for structured financial data queries."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field, model_validator


class DatasetQuery(BaseModel):
    dataset: str = Field(min_length=1, max_length=128)
    fields: list[str] | None = None
    filters: dict[str, Any] = Field(default_factory=dict)
    date_field: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=100, ge=1, le=1000)

    @model_validator(mode="after")
    def validate_dates(self) -> "DatasetQuery":
        if (self.start_date or self.end_date) and not self.date_field:
            raise ValueError("date_field is required when a date range is provided")
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date must not be after end_date")
        return self


class StatisticsQuery(BaseModel):
    dataset: str = Field(min_length=1, max_length=128)
    field: str | None = None
    operations: list[str] = Field(min_length=1)
    filters: dict[str, Any] = Field(default_factory=dict)
    date_field: str | None = None
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def validate_request(self) -> "StatisticsQuery":
        if (self.start_date or self.end_date) and not self.date_field:
            raise ValueError("date_field is required when a date range is provided")
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date must not be after end_date")
        if any(operation != "count" for operation in self.operations) and not self.field:
            raise ValueError("field is required for numeric statistics")
        return self
