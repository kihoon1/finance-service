"""金融助手 API 路由；这里只暴露 Task 和 Knowledge 两条轨道。"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from fastapi import APIRouter, Depends

from ..data.router import get_data_service
from ..response import ok
from .schemas import AssistantRequest
from .service import FinancialAssistantService

# 使用独立前缀，避免与既有结构化数据 API 和金融业务 API 混淆。
router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])


@lru_cache(maxsize=1)
def get_assistant_service() -> FinancialAssistantService:
    """创建进程级助手服务，并复用统一金融数据服务。"""
    return FinancialAssistantService(get_data_service())


@router.post("/message", summary="处理金融 task 或 knowledge 请求")
async def assistant_message(
    request: AssistantRequest,
    service: FinancialAssistantService = Depends(get_assistant_service),
) -> dict[str, Any]:
    """接收自然语言金融请求，返回结构化计划、回复和业务结果。"""
    result = await service.handle(request.sender_id, request.message, request.slots)
    # 响应元数据显式声明允许轨道，便于客户端和监控确认 Chitchat 未启用。
    return ok(result, metadata={"allowed_tracks": ["task", "knowledge"], "chitchat": "disabled"})
