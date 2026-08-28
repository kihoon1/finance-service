"""Unified API response helpers."""

from __future__ import annotations

from typing import Any


def ok(
    data: Any = None,
    request_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "status": "success",
        "code": 0,
        "message": "ok",
        "request_id": request_id,
        "data": data,
        "metadata": metadata or {},
    }


def fail(
    code: str,
    message: str,
    request_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "status": "error",
        "code": code,
        "message": message,
        "request_id": request_id,
        "data": None,
        "metadata": metadata or {},
    }
