"""金融助手的规划器：LLM 仅负责分类和抽取，不直接执行金融操作。"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from ..config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TIMEOUT_SECONDS
from .schemas import AssistantPlan

logger = logging.getLogger(__name__)


class FinancialPlanner:
    """将自然语言请求约束为 task 或 knowledge 计划。"""

    async def plan(self, message: str, slots: dict[str, Any]) -> AssistantPlan:
        """优先调用配置的 LLM；失败时使用不产生外部副作用的规则兜底。"""
        if LLM_BASE_URL and LLM_MODEL:
            try:
                plan = await self._llm_plan(message, slots)
                # Pydantic 已限制轨道；这里再次显式检查，保护外部模型异常输出。
                if plan.track not in {"task", "knowledge"}:
                    raise ValueError("unsupported assistant track")
                return plan
            except Exception:
                logger.exception("LLM planning failed; using restricted fallback")
        return self._rule_plan(message, slots)

    async def _llm_plan(self, message: str, slots: dict[str, Any]) -> AssistantPlan:
        """调用 OpenAI-compatible Chat Completions，只请求结构化计划。"""
        endpoint = LLM_BASE_URL.rstrip("/")
        if not endpoint.endswith("/chat/completions"):
            endpoint += "/chat/completions"
        payload = {
            "model": LLM_MODEL,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是金融业务路由器。只能输出 JSON，不要任何解释或 markdown。"
                        "JSON 必须包含四个字段：track（只能是 task 或 knowledge）"
                        "、intent（金融业务意图的简短标识，如 account_balance / financial_knowledge 等）"
                        "、slots（已确认的业务参数对象，如 {\"customer_no\":\"CUS...\"}，没有则空对象）"
                        "、confidence（0 到 1 的数字）。"
                        "task 用于明确金融查询或办理，knowledge 用于金融规则、产品和指标解释。"
                        "禁止 chitchat，没有依据不要编造槽位。"
                    ),
                },
                {"role": "user", "content": json.dumps({"message": message, "slots": slots}, ensure_ascii=False)},
            ],
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {LLM_API_KEY}"} if LLM_API_KEY else {}
        async with httpx.AsyncClient(timeout=LLM_TIMEOUT_SECONDS) as client:
            response = await client.post(endpoint, json=payload, headers=headers)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        return AssistantPlan.model_validate_json(content)

    @staticmethod
    def _rule_plan(message: str, slots: dict[str, Any]) -> AssistantPlan:
        """无 LLM 时的保守分类，仅识别项目已支持的金融意图。"""
        text = message.casefold()
        merged = dict(slots)
        patterns = {
            "customer_no": r"(?:客户|customer)[：:\s]*([A-Za-z0-9_-]+)",
            "account_no": r"(?:账户|account)[：:\s]*([A-Za-z0-9_-]+)",
            "application_no": r"(?:申请|application)[：:\s]*([A-Za-z0-9_-]+)",
        }
        for key, pattern in patterns.items():
            match = re.search(pattern, message, re.IGNORECASE)
            if match:
                merged[key] = match.group(1)
        knowledge_words = ("什么是", "如何", "规则", "费用", "利率", "风险", "介绍", "说明", "条件")
        if any(word in text for word in knowledge_words) and not any(word in text for word in ("查询余额", "查询流水")):
            return AssistantPlan(track="knowledge", intent="financial_knowledge", slots=merged, confidence=0.5)
        if any(word in text for word in ("查询", "查看", "办理", "申请", "余额", "流水", "进度", "记录")):
            if "余额" in text:
                intent = "account_balance"
            elif "流水" in text or "交易" in text:
                intent = "account_transactions"
            elif "贷款" in text and ("进度" in text or "申请" in text):
                intent = "loan_application_status"
            else:
                intent = "financial_data_query"
            return AssistantPlan(track="task", intent=intent, slots=merged, confidence=0.5)
        # 不认识的请求也只能进入受限 Knowledge 提示，不进入闲聊。
        return AssistantPlan(track="knowledge", intent="financial_scope_help", slots=merged, confidence=0.2)
