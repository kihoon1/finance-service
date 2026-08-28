"""金融双轨助手的接口测试。"""
from __future__ import annotations

import csv

from fastapi.testclient import TestClient

from app.assistant.router import get_assistant_service
from app.assistant.service import FinancialAssistantService
from app.main import app


# 验证公开接口存在助手入口，且没有独立 Chitchat 接口。
def test_assistant_has_only_task_and_knowledge_tracks() -> None:
    assert "/api/v1/assistant/message" in app.openapi()["paths"]
    assert "chitchat" not in app.openapi()["paths"]


# 验证金融知识请求进入 Knowledge，并在响应中声明 Chitchat 已禁用。
def test_assistant_knowledge_does_not_use_chitchat(tmp_path) -> None:
    from app.data.repository import FinancialDataRepository
    from app.data.service import FinancialDataService

    root = tmp_path / "seeds"
    root.mkdir()
    with (root / "loan_product.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["id", "product_name"])
        writer.writeheader()
        writer.writerow({"id": "1", "product_name": "测试贷款"})
    service = FinancialAssistantService(FinancialDataService(FinancialDataRepository(root, use_database=False)))
    app.dependency_overrides[get_assistant_service] = lambda: service
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/assistant/message", json={"sender_id": "u1", "message": "贷款产品规则是什么"})
        assert response.status_code == 200
        assert response.json()["data"]["track"] == "knowledge"
        assert response.json()["metadata"]["chitchat"] == "disabled"
    finally:
        app.dependency_overrides.clear()


# 验证 Task 缺少业务编号时返回待补槽位，而不是伪造查询结果。
def test_assistant_task_requires_financial_slot(tmp_path) -> None:
    from app.data.repository import FinancialDataRepository
    from app.data.service import FinancialDataService

    root = tmp_path / "seeds"
    root.mkdir()
    with (root / "bank_account.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["account_no", "balance_amount"])
        writer.writeheader()
    service = FinancialAssistantService(FinancialDataService(FinancialDataRepository(root, use_database=False)))
    app.dependency_overrides[get_assistant_service] = lambda: service
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/assistant/message", json={"sender_id": "u2", "message": "查询余额"})
        assert response.status_code == 200
        assert response.json()["data"]["track"] == "task"
        assert response.json()["data"]["result"]["status"] == "needs_input"
        assert response.json()["data"]["state"]["pending_slots"] == ["account_no"]
    finally:
        app.dependency_overrides.clear()
