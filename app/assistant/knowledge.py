"""基于真实金融数据集提供可核验的 Knowledge 响应。"""
from __future__ import annotations

from typing import Any

from ..data.service import FinancialDataService


class FinancialKnowledgeService:
    """只引用当前数据服务可发现的数据，不凭空生成金融规则。"""

    TOPICS = {
        "贷款": "loan_product",
        "理财": "wealth_product",
        "账户产品": "account_product",
        "指标": "business_metric_dict",
    }

    def __init__(self, data_service: FinancialDataService) -> None:
        # Knowledge 和 Task 共用同一个金融数据服务，保证数据口径一致。
        self.data_service = data_service

    def answer(self, intent: str, message: str) -> dict[str, Any]:
        """根据关键词定位数据集；无法定位时明确说明缺少主题。"""
        available = set(self.data_service.repository.discover())
        dataset = next((name for keyword, name in self.TOPICS.items() if keyword in message and name in available), None)
        records: list[dict[str, Any]] = []
        metadata: dict[str, Any] = {}
        if dataset:
            result = self.data_service.query(dataset=dataset, limit=10)
            records = result["records"]
            metadata = result["metadata"]
        answer = f"已依据金融数据集 {dataset} 返回 {len(records)} 条可核验信息。" if dataset else "当前请求属于金融知识范围，但缺少可定位的产品、规则或指标主题。"
        return {"answer": answer, "intent": intent, "dataset": dataset, "records": records, "metadata": metadata, "evidence": "finance-data 当前数据集"}
