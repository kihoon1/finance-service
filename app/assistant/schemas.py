"""金融助手的请求与 LLM 结构化计划契约。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class AssistantRequest(BaseModel):
    """定义助手接口输入，避免使用非结构化的隐式参数。"""

    # sender_id 用于关联同一会话；它不是金融身份认证凭据。
    sender_id: str = Field(min_length=1, max_length=128)
    # message 是用户的自然语言请求，实际业务仍由 Task/Knowledge 决定。
    message: str = Field(min_length=1, max_length=4000)
    # slots 允许客户端显式补充账号、申请号等已确认参数。
    slots: dict[str, Any] = Field(default_factory=dict)


class AssistantPlan(BaseModel):
    """LLM 或规则规划器输出的受限计划。"""

    # Literal 从类型层面禁止 chitchat 进入金融主流程。
    track: Literal["task", "knowledge"]
    # intent 是金融业务意图，不是任意函数名或 URL。
    intent: str = Field(min_length=1, max_length=128)
    # slots 只承载后续金融服务确实需要的查询条件。
    slots: dict[str, Any] = Field(default_factory=dict)
    confidence: float | None = Field(default=None, ge=0, le=1)
