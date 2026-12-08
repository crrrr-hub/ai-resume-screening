# 简历筛选系统（Resume Screening System）

基于 **Python FastAPI + SQLModel + MySQL** 的后端渲染式简历智能筛选系统，支持后台登录（图形验证码）、简历上传与解析（Word/PDF）、AI 大模型智能评分、岗位管理、AI 模型配置、后台用户管理（三级 RBAC）以及自动/手动评分流程。

## ✨ 核心功能

- **后台登录与验证码**：Pillow 绘制图形验证码，5 分钟有效、一次性使用；连续失败 5 次锁定账号 15 分钟；Session 会话 30 分钟空闲超时。
- **三级 RBAC 权限**：超级管理员（全权限）、运营管理员（业务管理，不可删除用户/不可改 AI 模型与系统规则）、只读观察员（仅查看）。
- **岗位管理**：岗位 CRUD，支持开放/关闭状态，关闭后不再参与新的自动评分。
- **简历上传与解析**：支持 `.docx` / `.pdf`，前端+后端双重校验大小（10MB）与 MIME 魔数；提取姓名、邮箱、电话、技能、工作经历、教育背景；文件以 `{uuid4}_{原名}` 存储。
- **AI 评分**：统一适配器支持 DeepSeek / Qwen / 小米 / Kimi，带视觉化评分规则（维度权重、加减分项、版本回滚）、重试（3 次/间隔 2s）、熔断降级（AI 失败返回规则引擎保底分并标记状态）。
- **AI 模型管理**：模型配置增删改查，API Key 加密存储，启用模型为单选（默认模型）。
- **手动重新评分**：仅 SuperAdmin/Admin 可触发，保留最近 5 次评分历史。
- **日志与审计**：按天切割日志，记录操作人、操作类型、对象 ID、客户端 IP。
- **系统配置**：简历保留天数（RESUME_RETENTION_DAYS）可在后台调整，并提供按日期批量清理。

## 🧱 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | FastAPI（后端渲染 + Jinja2 模板） |
| 数据库 | MySQL 8 + SQLModel（同步 ORM） |
| 模板/静态 | Jinja2、HTML/CSS/JS（`/static`） |
| 文件解析 | python-docx、pdfplumber / PyPDF2 |
| AI 适配 | httpx + 统一 Provider 适配器 |
| 验证码 | Pillow |
| 密码/加密 | bcrypt（12 轮）、Fernet（AES） |
| 测试 | pytest + pytest-cov |
| 部署 | Docker + docker-compose |

## 📁 项目结构

```
.
├── app/
│   ├── main.py            # 应用工厂
│   ├── config.py          # 配置（.env）
│   ├── database.py        # 引擎与会话
│   ├── models.py          # SQLModel 数据模型
│   ├── schemas/           # Pydantic 请求/响应
│   ├── routers/           # 路由（auth/users/jobs/resumes/scores/ai_models/rules/...）
│   ├── services/          # parser / llm_provider / scoring / score_service
│   ├── templates/         # Jinja2 页面
│   ├── static/            # css / js
│   └── utils/             # security / rbac / logging / rate_limit / file_validation
├── tests/                 # pytest 单元与集成测试
├── uploads/resumes/       # 简历文件
├── init_db.py             # 建表 + 种子数据
├── requirements.txt
├── .env.example
├── Dockerfile
├── docker-compose.yml
└── ER_Diagram.mermaid
```

## 🚀 快速开始（本地）

### 1. 准备环境

- Python 3.10+（推荐 3.11）
- 本地 MySQL 服务，创建数据库 `fastapidb`（utf8mb4）

```bash
mysql -uroot -p123456 -e "CREATE DATABASE IF NOT EXISTS fastapidb CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

### 2. 安装依赖

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

### 3. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，填入数据库连接信息与各 AI 模型的 API Key。测试阶段可保持 `AI_MOCK=true`，系统将使用 Mock 模式评分，无需真实 Key。

### 4. 初始化数据库并启动

```bash
python init_db.py
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

> 默认超级管理员：**admin / 123456**（请及时修改）

访问后台：<http://localhost:8000/auth/login>

## 🐳 使用 Docker 部署

```bash
cp .env.example .env
docker compose up -d --build
```

- Web: <http://localhost:8000>
- MySQL: `localhost:3306`（账号 root / 123456，库 fastapidb）
- 首次启动会自动 `init_db.py` 建表并写入种子数据。

> compose 中已用服务主机名 `db` 覆盖 `DATABASE_URL`，并将 `AI_MOCK` 等交由 `.env` 控制。

## 🤖 AI 评分说明

- `AI_MOCK=true`：使用内置 Mock 模型，返回可复现的评分，无需联网/Key，便于演示与测试。
- `AI_MOCK=false`：在后台「AI 模型」配置 DeepSeek / Qwen / 小米 / Kimi 的 API 地址与 Key，并设为默认。
- 调用失败自动重试 3 次（每次间隔 2s）；仍失败则返回规则引擎保底分，并在界面突出显示「AI 评分暂不可用，当前显示规则引擎保底分」。

## 🧪 测试

```bash
pytest
```

覆盖率报告：`htmlcov/index.html`（目标 ≥ 80%，当前 89%）。

## 🔐 安全设计

- bcrypt（12 轮）密码哈希；API Key 使用 Fernet 加密存储。
- 参数化查询（SQLModel），防 SQL 注入。
- 验证码与 Session 绑定、一次性、5 分钟有效；账号锁定防暴力破解。
- 文件魔数校验（PDF 头 / ZIP 容器），防止伪装文件；单 IP 每分钟最多上传 10 次。
- 后台路由与前端菜单双重 RBAC 校验。

## 📄 文档

- 数据库 ER 图：[ER_Diagram.mermaid](./ER_Diagram.mermaid)
- 代码审查报告：[REVIEW_REPORT.md](./REVIEW_REPORT.md)

