"""基于 finance-data 数据服务执行只读金融任务。"""
from __future__ import annotations

from typing import Any

from ..data.service import FinancialDataService


class FinancialTaskService:
    """把有限的金融意图映射到真实数据集，不执行写操作。"""

    REQUIRED_SLOTS = {
        "account_balance": ["account_no"],
        "account_transactions": ["account_no"],
        "loan_application_status": ["application_no"],
    }

    def __init__(self, data_service: FinancialDataService) -> None:
        # 所有查询都经过统一 Repository/Service，避免路由层散落 SQL。
        self.data_service = data_service

    def missing_slots(self, intent: str, slots: dict[str, Any]) -> list[str]:
        """返回执行指定金融意图还缺少的必要槽位。"""
        return [name for name in self.REQUIRED_SLOTS.get(intent, []) if not slots.get(name)]

    def execute(self, intent: str, slots: dict[str, Any]) -> dict[str, Any]:
        """执行只读任务；缺参数时返回 needs_input，由上层负责追问。"""
        missing = self.missing_slots(intent, slots)
        if missing:
            return {"intent": intent, "status": "needs_input", "missing_slots": missing, "records": []}
        if intent == "account_balance":
            return self._query_by_key(intent, "bank_account", "account_no", slots)
        if intent == "loan_application_status":
            return self._query_by_key(intent, "loan_application", "application_no", slots)
        if intent == "account_transactions":
            return self._transactions(slots)
        # 尚未建立专用意图时，只返回业务统计数据，不推断其他金融结果。
        result = self.data_service.query(dataset="business_stat_daily", filters={}, limit=20)
        return {"intent": intent, "status": "completed", "records": result["records"], "metadata": result["metadata"]}

    def _query_by_key(self, intent: str, dataset: str, key: str, slots: dict[str, Any]) -> dict[str, Any]:
        """按金融业务编号查询单一数据集。"""
        result = self.data_service.query(dataset=dataset, filters={key: slots[key]}, limit=20)
        return {"intent": intent, "status": "completed", "records": result["records"], "metadata": result["metadata"]}

    def _transactions(self, slots: dict[str, Any]) -> dict[str, Any]:
        """先将账户号解析为内部账户 ID，再合并转出和转入交易。"""
        account_no = slots["account_no"]
        account = self.data_service.query(dataset="bank_account", fields=["id", "account_no"], filters={"account_no": account_no}, limit=1)
        if not account["records"]:
            return {"intent": "account_transactions", "status": "completed", "records": [], "metadata": account["metadata"]}
        account_id = account["records"][0]["id"]
        rows: dict[str, dict[str, Any]] = {}
        for field in ("from_account_id", "to_account_id"):
            result = self.data_service.query(dataset="account_transaction", filters={field: account_id}, limit=1000)
            for row in result["records"]:
                # 交易可能同时命中转出和转入条件，用 id 去重。
                rows[str(row.get("id"))] = row
        return {"intent": "account_transactions", "status": "completed", "records": list(rows.values()), "metadata": {"dataset": "account_transaction", "account_no": account_no, "returned_count": len(rows), "query_conditions": {"from_account_id": account_id, "to_account_id": account_id}}}
