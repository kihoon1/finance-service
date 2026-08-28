"""Structured financial data routes."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from fastapi import APIRouter, Depends, Query

from ..response import ok
from .repository import FinancialDataRepository
from .schemas import DatasetQuery, StatisticsQuery
from .service import FinancialDataService

router = APIRouter(prefix="/api/v1/data", tags=["data"])


@lru_cache(maxsize=1)
def get_data_service() -> FinancialDataService:
    return FinancialDataService(FinancialDataRepository())


@router.get("/datasets", summary="发现可用金融数据集")
def list_datasets(service: FinancialDataService = Depends(get_data_service)) -> dict[str, Any]:
    return ok({"list": service.list_datasets()})


@router.get("/datasets/{dataset}/metadata", summary="查询数据集字段和元数据")
def dataset_metadata(dataset: str, service: FinancialDataService = Depends(get_data_service)) -> dict[str, Any]:
    return ok(service.metadata(dataset))


@router.get("/datasets/{dataset}/ranges", summary="Query dataset field range")
def dataset_range(
    dataset: str,
    field: str = Query(min_length=1),
    service: FinancialDataService = Depends(get_data_service),
) -> dict[str, Any]:
    result = service.range(dataset, field)
    return ok(result["range"], metadata=result["metadata"])


@router.get("/datasets/{dataset}/records/{key_value}", summary="按字段查询金融记录")
def get_record(
    dataset: str,
    key_value: str,
    key_field: str = Query(default="id", min_length=1),
    service: FinancialDataService = Depends(get_data_service),
) -> dict[str, Any]:
    result = service.query(dataset=dataset, filters={key_field: key_value}, limit=1)
    if not result["records"]:
        from ..errors import not_found

        raise not_found("RECORD_NOT_FOUND", "Financial record does not exist")
    return ok({"record": result["records"][0], "metadata": result["metadata"]})


@router.post("/query", summary="查询金融数据集")
def query_dataset(request: DatasetQuery, service: FinancialDataService = Depends(get_data_service)) -> dict[str, Any]:
    result = service.query(**request.model_dump())
    return ok(result["records"], metadata=result["metadata"])


@router.get("/metrics", summary="查询指标字典")
def list_metrics(
    domain: str | None = Query(default=None),
    service: FinancialDataService = Depends(get_data_service),
) -> dict[str, Any]:
    filters = {"yn": 1}
    if domain:
        filters["stat_domain"] = domain
    result = service.query(dataset="business_metric_dict", filters=filters, limit=1000)
    return ok(result["records"], metadata=result["metadata"])


@router.get("/metrics/{metric_code}", summary="查询指标定义")
def get_metric(metric_code: str, service: FinancialDataService = Depends(get_data_service)) -> dict[str, Any]:
    result = service.metric(metric_code)
    return ok(result["record"], metadata=result["metadata"])


@router.post("/statistics", summary="计算基础统计指标")
def statistics(request: StatisticsQuery, service: FinancialDataService = Depends(get_data_service)) -> dict[str, Any]:
    result = service.statistics(**request.model_dump())
    return ok(result["metrics"], metadata=result["metadata"])
