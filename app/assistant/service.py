"""金融助手编排：保留 Task/Knowledge，明确禁用 Chitchat。"""
from __future__ import annotations

from typing import Any

from ..data.service import FinancialDataService
from .knowledge import FinancialKnowledgeService
from .planner import FinancialPlanner
from .state import ConversationStore
from .task import FinancialTaskService


class FinancialAssistantService:
    """协调规划、槽位状态和金融业务执行。"""

    def __init__(self, data_service: FinancialDataService) -> None:
        self.store = ConversationStore()
        self.planner = FinancialPlanner()
        self.task = FinancialTaskService(data_service)
        self.knowledge = FinancialKnowledgeService(data_service)

    async def handle(self, sender_id: str, message: str, slots: dict[str, Any]) -> dict[str, Any]:
        """处理一轮请求；待补槽位优先于新规划，保证流程可以恢复。"""
        state = self.store.get(sender_id)
        state.slots.update(slots)
        # 当前只有一个待补槽位时，将下一句短文本视为该槽位值。
        if state.pending_slots and not slots and len(state.pending_slots) == 1:
            state.slots[state.pending_slots[0]] = message.strip()
        plan = await self.planner.plan(message, state.slots)
        if state.pending_intent:
            plan.intent = state.pending_intent
            plan.track = "task"
        state.slots.update(plan.slots)
        if plan.track == "task":
            result = self.task.execute(plan.intent, state.slots)
            missing = result.get("missing_slots", [])
            if missing:
                state.pending_intent = plan.intent
                state.pending_slots = missing
                reply = f"为了完成{plan.intent}，请提供：{', '.join(missing)}。"
            else:
                state.pending_intent = None
                state.pending_slots = []
                reply = f"已按金融业务查询完成，共返回 {len(result['records'])} 条记录。"
        else:
            result = self.knowledge.answer(plan.intent, message)
            reply = result["answer"]
        self.store.save_turn(sender_id, message, reply)
        return {"track": plan.track, "intent": plan.intent, "reply": reply, "result": result, "slots": state.slots, "state": {"pending_intent": state.pending_intent, "pending_slots": state.pending_slots}}
