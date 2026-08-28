# finance-data

金融业务数据中台。基于 FastAPI + MySQL，提供覆盖客户、账户、理财、贷款、还款、风险、催收、运营等领域的金融业务接口与 Task/Knowledge 双轨大模型助手。

## 特性

- **FastAPI** 自动生成 `/docs` (Swagger) 与 `/openapi.json`
- **98 张业务表**，覆盖个人/企业客户、活期账户、银行卡、资金冻结、对账、理财产品/持仓/收益、信贷申请与审批、贷款合同与还款、风险事件/人工复核/AML、催收案件与核销、运营工单与流程
- **同步 PyMySQL**，无 ORM（直接 SQL + DictCursor），事务可控
- **统一响应包装** `{status, code, message, request_id, data, metadata}` 与可预期业务异常（`AppError`）
- **进程内幂等**（`channel + business_type + request_no` 三元组去重）
- **数据发现与查询**（`/api/v1/data/*`）：MySQL 表与 seeds CSV 自动发现，支持过滤/分页/聚合/元数据查询
- **金融助手**（`/api/v1/assistant/message`）：自然语言 → Task（执行业务）或 Knowledge（规则/产品/指标查询）；Track 严格限制，禁用 chitchat
- **统一鉴权**：`Authorization: Bearer <customer_no|employee_no>` + `X-Channel-Code`，通道代码需为 `dim_channel` 中 active 状态

## 目录结构

```
finance-data/
├── app/
│   ├── main.py               # FastAPI 入口
│   ├── config.py             # 环境配置（DB / APP / LLM）
│   ├── database.py           # pymysql 帮助函数
│   ├── dependencies.py       # RequestContext（鉴权）
│   ├── errors.py             # 业务异常
│   ├── idempotency.py        # 写幂等
│   ├── response.py           # 统一响应
│   ├── services.py           # 业务辅助（额度占用、回款释放、工作流）
│   ├── utils.py              # 序列化 / make_no / Asia/Shanghai
│   ├── routers/              # 9 个业务路由模块
│   │   ├── foundation.py     # 机构 / 渠道 / 币种 / 风险等级 / 员工 / 产品分类
│   │   ├── customers.py      # 个人/企业客户 + KYC + 风险测评 + 标签
│   │   ├── accounts.py       # 账户 / 银行卡 / 交易 / 冻结 / 对账
│   │   ├── wealth.py         # 理财 / 持仓 / 收益
│   │   ├── loans.py          # 贷款产品 / 授信 / 申请 / 合同 / 放款
│   │   ├── repayments.py     # 还款计划 / 账单 / 逾期 / 费用减免
│   │   ├── risk.py           # 风险事件 / 人工复核 / 黑名单 / AML
│   │   ├── collections.py    # 催收案件 / 动作 / 法诉 / 核销 / 重组 / 抵押物处置
│   │   └── operations.py     # 流程 / 通知 / 工单 / 日指标
│   ├── data/                 # 结构化数据发现与查询（MySQL + CSV）
│   └── assistant/            # 金融助手（Task + Knowledge 双轨）
├── sql/finance.sql           # MySQL Schema（~98 张表）
├── seeds/                    # 种子 CSV（3 个域：基础维表 / 产品 / 规则）
├── generate/                 # 9 层数据生成器
├── docker/docker-compose.yaml
├── tests/                    # pytest + TestClient
├── data_tests/               # 数据层验收测试
├── Makefile
├── pyproject.toml
└── init_db.py
```

## 快速开始

### 1. 准备 MySQL 8.0

任选其一：

**Docker**（推荐）：
```bash
docker compose -f docker/docker-compose.yaml up -d
```

**或本地 MySQL**：建库 `finance`，字符集 `utf8mb4`。

### 2. 配置环境变量

复制并按需修改：

```bash
cp .env.example .env
```

关键变量：

```dotenv
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=123321
DB_NAME=finance
APP_HOST=0.0.0.0
APP_PORT=18082

# LLM（可选）。留空则助手走纯规则兜底
LLM_MODEL=Qwen/Qwen3.6-35B-A3B
LLM_BASE_URL=https://api.siliconflow.cn/v1
LLM_API_KEY=sk-...
LLM_TIMEOUT_SECONDS=20
```

### 3. 安装依赖 + 建表 + 灌种子

```bash
make smoke    # = init_db + generate.main --profile smoke（小数据集，推荐先跑）
# 或
make gen      # = init_db + generate.main --profile full（全量数据，较慢）
```

### 4. 启动服务

```bash
make run
# 或
uv run -m app.main
```

启动后访问：

- `http://127.0.0.1:18082/docs` — Swagger 交互文档
- `http://127.0.0.1:18082/openapi.json` — OpenAPI schema
- `http://127.0.0.1:18082/health` — 健康检查

## API 概览

所有业务接口统一前缀 `/api/v1`，结构化数据 `/api/v1/data/*`，助手 `/api/v1/assistant/*`，健康 `/health`。完整列表看 `/openapi.json`。

| 域 | tag | 关键能力 |
| --- | --- | --- |
| 基础 | `foundation` | 机构、渠道、币种、风险等级、员工、产品分类、账户/服务产品 |
| 客户 | `customers` | 个人/企业开户、实名、KYC、企业受益人、风险测评、标签 |
| 账户 | `accounts` | 开户/绑卡/状态变更、账户交易、资金冻结/解冻、对账批次/调账 |
| 理财 | `wealth` | 理财产品/净值、申购/赎回/确认、持仓、收益结算 |
| 信贷 | `loans` | 授信申请与审批、贷款申请/合同/放款、抵押物、担保、合同签署 |
| 还款 | `repayments` | 还款计划、账单生成、还款、还款授权、逾期、费用减免 |
| 风险 | `risk` | 风险事件、人工复核、黑名单、AML 案件、可疑交易报告 |
| 催收 | `collections` | 催收案件/动作/联系、承诺还款、催收回款、法诉、核销、重组、抵押物处置 |
| 运营 | `operations` | 流程实例与任务、通知消息、客服工单与反馈、业务日指标 |
| 数据 | `data` | 自动发现的数据集（MySQL 表 + seeds CSV）、通用查询、聚合、业务指标字典 |
| 助手 | `assistant` | 自然语言请求 → Task（执行业务）或 Knowledge（产品/规则/指标） |

### 通用请求头

| 头 | 是否必填 | 说明 |
| --- | --- | --- |
| `Authorization: Bearer <customer_no\|employee_no>` | 是（业务接口） | 客户号或员工编号作为身份令牌 |
| `X-Channel-Code` | 是（业务接口） | 渠道编码，对应 `dim_channel.channel_code`，必须为 `active` |
| `X-Request-Id` | 否 | 请求追踪号，会回传到响应 |
| `X-Operator-No` | 否 | 员工操作审计编号 |

助手 `/assistant/message` 与结构化数据 `/data/*` **不要求鉴权**，但加上更安全。

### 统一响应

```json
{
  "status": "success",
  "code": 0,
  "message": "ok",
  "request_id": "...",
  "data": <any>,
  "metadata": {}
}
```

错误响应 `status="error"`，`code` 为业务错误码（如 `CUSTOMER_NOT_FOUND` / `INSUFFICIENT_AVAILABLE_AMOUNT`），`message` 为可读提示。

## 金融助手（LLM）

```http
POST /api/v1/assistant/message
Content-Type: application/json
Authorization: Bearer CUS00000001
X-Channel-Code: mobile_bank

{
  "sender_id": "u1001",
  "message": "账户 ACC0000000001 余额",
  "slots": {"customer_no": "CUS00000001"}
}
```

返回：

```json
{
  "status": "success",
  "code": 0,
  "message": "ok",
  "data": {
    "track": "task",
    "intent": "account_balance",
    "reply": "已按金融业务查询完成，共返回 1 条记录。",
    "result": {
      "intent": "account_balance",
      "status": "completed",
      "records": [
        {"account_no": "ACC0000000001", "balance_amount": "2125.00", "currency_code": "CNY"}
      ],
      "metadata": {}
    },
    "slots": {"account_no": "ACC0000000001"},
    "state": {"pending_intent": null, "pending_slots": []}
  },
  "metadata": {"allowed_tracks": ["task", "knowledge"], "chitchat": "disabled"}
}
```

**轨道**：`task`（执行业务查询）或 `knowledge`（规则 / 产品 / 指标解释），chitchat 禁用。

**已支持的 task intent**（缺槽时助手会追问）：

| intent | 必需 slot |
| --- | --- |
| `account_balance` | `account_no` |
| `account_transactions` | `account_no` |
| `loan_application_status` | `application_no` |

**已支持的 knowledge 数据集**（按关键词触发）：

| 关键词 | 数据集 |
| --- | --- |
| 贷款 / 利率 | `loan_product` |
| 理财 | `wealth_product` |
| 账户产品 | `account_product` |
| 指标 | `business_metric_dict` |

**未配置 LLM**：plan 走 `_rule_plan` 兜底，立即返回；可识别范围更窄。

## 数据架构

98 张表，按域分组（详见 `sql/finance.sql`）：

- **基础维度**（6 张）：机构 / 渠道 / 币种 / 风险等级 / 员工 / 产品分类
- **产品**（12 张）：账户 / 服务 / 贷款（含准入规则、利率档、材料）/ 理财（含开放期、交易日历、结算规则、净值）
- **客户主数据**（11 张）：客户 + 实名 + 联系方式 + 设备 + KYC + 企业受益人 + 风险测评 + 标签 + 状态历史
- **账户与交易**（9 张）：银行账户 + 银行卡 + 账户交易 + 渠道流水 + 账户资金流水 + 状态历史 + 冻结/解冻 + 对账批次/结果/调账
- **理财**（4 张）：订单 + 持仓 + 收益 + 产品公告
- **信贷**（15 张）：授信 / 申请 / 审批 / 合同 / 文件 / 签署 / 抵押物 / 担保 / 放款 + 额度 / 变更 / 评估
- **还款与逾期**（7 张）：还款计划 + 账单 + 授权 + 还款记录 + 分配 + 逾期记录 + 费用减免
- **风险与 AML**（11 张）：策略 / 规则 / 关联 / 事件 / 命中 / 人工复核 / 黑名单 / AML 案件 / 交易 / 可疑报告 / 复核结果
- **催收**（10 张）：案件 + 动作 + 联系 + 承诺还款 + 催收回款 + 法诉 + 核销 + 重组 + 抵押物处置 + 日绩效
- **运营**（6 张）：流程实例/任务 + 通知 + 工单 + 反馈 + 日指标

数据生成器 `generate/main.py` 分 9 层输出，按 `--profile smoke` / `--profile full` 切量级。

## 开发

```bash
make run              # 启服务
make clean            # 清理 __pycache__ / logs / .venv 等
uv run pytest tests/          # 端到端业务流 + 路由覆盖率
uv run pytest data_tests/     # 数据层验收
```

环境：Python ≥ 3.12，使用 [uv](https://docs.astral.sh/uv/) 管理依赖。

## 许可证

按仓库实际 LICENSE 文件声明。若未声明，默认私有仓库、不授权外部分发。