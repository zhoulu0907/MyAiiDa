# 科研流程追溯 Provenance 服务 — 实现总结

> 日期：2026-06-26 ｜ 范围：一期 MVP
> 依据：`files/Provenance.md`（需求）、`files/PRD.md`（产品需求）、`files/TEST_CASES.md`（测试用例）

## 1. 交付物总览

| 类别 | 路径 | 说明 |
|------|------|------|
| 需求 | `files/Provenance.md` | 原始需求（输入）|
| PRD | `files/PRD.md` | 详细产品需求，已与需求逐节比对完全覆盖 |
| 测试用例 | `files/TEST_CASES.md` | 88 条 given-when-then 用例 |
| 实现总结 | `files/IMPLEMENTATION.md` | 本文 |
| 后端 | `provenance/backend/` | FastAPI + SQLAlchemy + PostgreSQL |
| 前端 | `provenance/frontend/` | React + Vite + Ant Design + @antv/g6 |
| 基础设施 | `provenance/docker-compose.yml` | PostgreSQL 16 + RabbitMQ 3.13 |

## 2. 技术栈

- **后端**：FastAPI · SQLAlchemy 2.0 · Alembic（可选）· Pydantic v2 · PostgreSQL 16 · RabbitMQ 3.13（异步事件管道预留）
- **前端**：React 18 · Vite 5 · TypeScript · Ant Design 5 · @antv/g6 5
- **测试**：pytest（后端单元/集成/E2E）· Vitest（前端组件）· Playwright（浏览器 E2E）
- **包管理**：uv（后端）/ pnpm（前端）
- **CPU 架构**：本机 x86_64（Intel），Docker 使用标准 linux/amd64 镜像

## 3. 项目结构

```
provenance/
├── docker-compose.yml              # PG + RabbitMQ
├── backend/
│   ├── pyproject.toml / .env
│   ├── app/
│   │   ├── main.py                 # FastAPI 应用工厂 + 路由装配
│   │   ├── config.py / db.py / deps.py / schemas.py
│   │   ├── models/                 # 11 张 ORM 表（Task/Phase/Node/ExperimentRun/
│   │   │                           #   DataArtifact/ParameterSet/ConfigSnapshot/
│   │   │                           #   StateTimeWindow/ProvenanceEdge/RawEvent/AuditLog）
│   │   ├── api/                    # 9 个路由（events/artifacts/tasks/experiments/
│   │   │                           #   state_windows/reproducibility/parameter_sets/
│   │   │                           #   config_snapshots/audit）
│   │   └── services/               # 事件处理/图谱/追溯/复现/质量/审计/哈希
│   └── tests/                      # 单元 + 集成 + E2E
└── frontend/
    ├── src/{api,components,pages,tests}
    └── e2e/                        # Playwright 浏览器 E2E
```

## 4. 运行方式

### 4.1 启动基础设施
```bash
cd provenance && docker compose up -d --wait
docker exec provenance-postgres psql -U provenance -d postgres -c "CREATE DATABASE provenance_test;"
```

### 4.2 后端
```bash
cd provenance/backend
uv sync
uv run python -c "from app.db import Base, engine; from app import models; Base.metadata.create_all(engine)"
uv run uvicorn app.main:app --reload --port 8000   # http://localhost:8000/docs
uv run pytest                                        # 测试
```

### 4.3 前端
```bash
cd provenance/frontend
pnpm install
pnpm dev        # http://localhost:5173（/api 代理到 8000）
pnpm test       # Vitest 组件测试
pnpm build      # 类型检查 + 构建
npx playwright test  # 浏览器 E2E（自动拉起前后端）
```

## 5. 测试结果（全部通过）

| 测试套件 | 数量 | 结果 |
|---------|------|------|
| 后端单元（hashing/quality） | 16 | ✅ 通过 |
| 后端事件/图谱（TC-EVT/GRP） | 12 | ✅ 通过 |
| 后端追溯查询（TC-QRY） | 8 | ✅ 通过 |
| 后端 API 集成（TC-MDL/AUT/PAR/REP） | 13 | ✅ 通过 |
| 后端 E2E 全链路（TC-E2E，§20 六用例） | 9（1 skip 二期）| ✅ 通过 |
| **后端合计** | **57 passed, 1 skipped** | ✅ |
| 前端组件（TC-UI，Vitest） | 3 | ✅ 通过 |
| 前端构建（tsc + vite build） | — | ✅ 2772 模块 |
| 前端浏览器 E2E（Playwright） | 3 | ✅ 通过 |

## 6. 关键设计决策

1. **幂等事件接入**：`event_id` 唯一约束 + savepoint 包裹建模，失败入 `RawEvent.processing_status=failed` 可重放。
2. **边表代替图数据库**：一期按 PRD §22 用 `provenance_edges` + 索引，预留图库迁移。
3. **placeholder 节点**：引用缺失上游时建 `quality_status=incomplete` 占位，后续注册补全。
4. **松耦合关联**：所有 `*_id` 用 String+索引而非外键约束，支持图模型与 placeholder。
5. **质量自动降级**：状态窗口 abnormal → 实验 `warning`；缺参数/配置/状态窗口 → `incomplete`。
6. **简单 RBAC**：`X-User-Id`/`X-Role` 头 + 命令式 `assert_role`，行级脱敏留二期。

## 7. 一期未实现（二/三期，已在 PRD/测试标注）

- 完整图数据库、数据集/模型/推理血缘（TC-E2E-005 skip）
- 复杂 AI Agent 写操作（一期 Agent 只读 + 审计）
- 行级权限/脱敏、复现包 ZIP、过程回放增强

这些在 PRD §12「范围外清单」与 TEST_CASES 中均标注为二期/三期。

## 8. 与 aiida-core 的关系

### 8.1 关系定位：零耦合（独立子系统）

provenance **未使用 aiida-core 的任何接口**，是完全独立的子系统。

- 证据：`grep` 全量扫描 `provenance/`，零 `import aiida` / `from aiida`
- 后端依赖（`pyproject.toml`）：`fastapi / sqlalchemy / alembic / psycopg / pydantic / pika`，无 `aiida-core`
- 前端依赖：`react / antd / g6 / axios`，无任何 aiida
- 符合 PRD §2「借鉴 AiiDA 的 provenance 思想，但不直接照搬 AiiDA」

> provenance 只借用了**概念**（ProcessNode / DataNode / 图谱 / QueryBuilder 思想），未复用**任何接口代码**。

### 8.2 aiida-core 接口全景（六大类，provenance 均未使用）

| 类别 | 代表接口 | provenance 是否用 |
|------|---------|------------------|
| Python 公共 API | `aiida.orm`（Node/Data/ProcessNode/Group/Computer/QueryBuilder）、`aiida.engine`（CalcJob/WorkChain/calcfunction/run/submit）、`aiida.plugins`（Factory）、`aiida.manage`/`aiida.common`/`aiida.tools` | ✗ |
| `verdi` CLI（25 子命令）| process / data / node / group / computer / code / run / archive / storage / daemon / config … | ✗ |
| REST API | `aiida.restapi`（Flask-RESTful，Node/Process/Computer/Group/Query）| ✗ |
| Entry Points（20 类）| `aiida.calculations`/`aiida.data`/`aiida.node`/`aiida.workflows`/`aiida.schedulers`/`aiida.transports`/`aiida.storage`/`aiida.parsers`/`aiida.groups`/`aiida.brokers` … | ✗ |
| 核心 ABC | `StorageBackend` / `Transport` / `Scheduler` / `Parser` / `AbstractCode` | ✗ |
| 图 / Provenance | `QueryBuilder`（DSL 图查询）、`Node.get_incoming/outgoing`、`LinkType`（INPUT_CALC/CREATE/RETURN/CALL…）| ✗ |

### 8.3 概念映射（provenance 自有实现 ↔ aiida 概念，仅语义对应）

| provenance 自有实现 | aiida 对应概念 | 关系说明 |
|---------------------|---------------|---------|
| FastAPI 9 组路由 | `verdi` CLI + `restapi` | 自建 HTTP API，替代两者 |
| `ProvenanceEdge` 边表 + `_trace`/`lineage` | `Node.get_incoming/outgoing` + `QueryBuilder` | 自建关系表 + BFS，替代图查询 |
| 11 张 ORM 表（Task/Node/Artifact…）| `Node`/`Data`/`ProcessNode` 类层级 | 自建模型，schema 不同 |
| `POST /events`（16 类事件）| `Process` 状态机事件 / daemon | 自建事件协议，替代进程引擎 |
| `GraphNodeType` + `EdgeType` 枚举 | `LinkType` | 借鉴语义，独立定义 |
| PostgreSQL + SQLAlchemy | `StorageBackend`（psql_dos）| 直接用 SQLAlchemy，未实现 ABC |
| RabbitMQ（pika，异步预留）| `kiwipy` / `aiida.brokers` | 仅消息队列，未用 kiwipy |
| 头鉴权 RBAC（`X-Role`）| aiida 无（靠 profile/系统用户）| provenance 自加 |
| 复现包 JSON | `verdi archive`（AiiDA 导出格式）| 自建轻量导出，格式不同 |

### 8.4 若未来对接 aiida-core（而非平行替代）的价值排序

| 优先级 | aiida 接口 | 对接场景 |
|-------|-----------|---------|
| ★★★ | `QueryBuilder` | provenance `lineage` 查百万级图时复用其查询优化 |
| ★★★ | `verdi archive` / `aiida.tools.archive` | provenance 复现包导入 aiida 实例需对齐导出格式 |
| ★★☆ | `Node` / `LinkType` | `ProvenanceEdge` 双向映射为 aiida Node links |
| ★★☆ | `StorageBackend` ABC | provenance 作为 aiida 的存储后端插件（注册 `aiida.storage`）|
| ★☆☆ | `aiida.engine` 事件 / `brokers` | provenance 事件接入消费 aiida 进程事件 |
| ★☆☆ | `Scheduler` / `Transport` ABC | 一期不涉及 HPC 提交，暂无需求 |

> **一句话**：provenance 与 aiida-core 当前是「零耦合」——借了**思想**、没用**接口**。aiida 的 Python API、verdi、REST、entry points、ABC、QueryBuilder **全部未被使用**，provenance 用 FastAPI + SQLAlchemy + 自建边表实现了等价能力。若转「集成」而非「替代」，`QueryBuilder` 与 `archive` 是最值得对齐的两个接口。
