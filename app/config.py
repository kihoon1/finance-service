"""Application configuration."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")
APP_PORT = int(os.getenv("APP_PORT", "8000"))
# 应用监听地址由环境变量控制，便于本地和部署环境复用。
APP_HOST = os.getenv("APP_HOST", "127.0.0.1")
# LLM 配置是可选的；缺失时规划器使用受限规则兜底。
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
# 密钥只从环境变量读取，不写入代码或接口响应。
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
# 限制模型请求等待时间，避免阻塞金融接口。
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "15"))
FINANCE_PROJECT_PATH = Path(os.getenv("FINANCE_DATA_PROJECT_PATH", str(ROOT_DIR))).resolve()
FINANCE_SEED_PATH = Path(os.getenv("FINANCE_DATA_PATH", str(FINANCE_PROJECT_PATH / "seeds"))).resolve()
DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", ""),
    "database": os.environ.get("DB_NAME", "finance"),
    "charset": "utf8mb4",
    "autocommit": False,
}
