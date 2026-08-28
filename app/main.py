"""FastAPI 应用入口，统一注册金融业务、数据服务和双轨助手路由。"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# 金融助手仅提供 Task/Knowledge 双轨，不注册 Chitchat 路由。
from .assistant.router import router as assistant_router
from .config import APP_HOST, APP_PORT
from .data.router import get_data_service
from .data.router import router as data_router
from .data.serialization import serialize_value
from .errors import AppError
from .response import fail
from .routers.accounts import router as accounts_router
from .routers.collections import router as collections_router
from .routers.customers import router as customers_router
from .routers.foundation import router as foundation_router
from .routers.loans import router as loans_router
from .routers.operations import router as operations_router
from .routers.repayments import router as repayments_router
from .routers.risk import router as risk_router
from .routers.wealth import router as wealth_router

logger = logging.getLogger(__name__)

OPENAPI_TAGS = [
    {"name": "foundation", "description": "Foundation configuration APIs"},
    {"name": "customers", "description": "Customer APIs"},
    {"name": "accounts", "description": "Accounts and transactions APIs"},
    {"name": "wealth", "description": "Wealth management APIs"},
    {"name": "loans", "description": "Credit and loan APIs"},
    {"name": "repayments", "description": "Repayment and overdue APIs"},
    {"name": "risk", "description": "Risk and AML APIs"},
    {"name": "collections", "description": "Collection APIs"},
    {"name": "operations", "description": "Operations support APIs"},
    {"name": "data", "description": "Structured financial data discovery and analysis APIs"},
    {"name": "assistant", "description": "Financial assistant with task and knowledge tracks"},
]

app = FastAPI(title="Finance Data API", version="1.0.0", openapi_tags=OPENAPI_TAGS)

for router in (
    foundation_router,
    customers_router,
    accounts_router,
    wealth_router,
    loans_router,
    repayments_router,
    risk_router,
    collections_router,
    operations_router,
    data_router,
    # 助手路由复用 finance-data 自身的数据服务，不依赖客服项目运行时。
    assistant_router,
):
    app.include_router(router)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    """将可预期业务异常转换为稳定 JSON，不暴露服务端堆栈。"""
    return JSONResponse(
        status_code=exc.status_code,
        content=fail(exc.code, exc.message, request.headers.get("X-Request-Id")),
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """统一返回请求参数校验错误，并序列化日期等特殊值。"""
    return JSONResponse(
        status_code=422,
        content=fail(
            "VALIDATION_ERROR",
            "Request validation failed",
            request.headers.get("X-Request-Id"),
            {"errors": serialize_value(exc.errors())},
        ),
    )


@app.exception_handler(ValueError)
async def handle_value_error(request: Request, exc: ValueError) -> JSONResponse:
    """将业务层 ValueError 映射为客户端可理解的错误。"""
    return JSONResponse(
        status_code=400,
        content=fail("BAD_REQUEST", str(exc), request.headers.get("X-Request-Id")),
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """记录未预期异常，但只向客户端返回通用错误信息。"""
    logger.exception("Unhandled API error", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content=fail("INTERNAL_ERROR", "Internal service error", request.headers.get("X-Request-Id")),
    )


@app.get("/health", summary="Health check")
def health() -> dict[str, object]:
    """检查应用和金融数据源是否已完成初始化。"""
    initialization = get_data_service().initialize()
    return {
        "status": "success",
        "code": 0,
        "message": "ok",
        "request_id": None,
        "data": {"status": "ok", "ready": True},
        "metadata": initialization,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=APP_HOST, port=APP_PORT, reload=False)
