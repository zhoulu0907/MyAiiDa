# 科研流程追溯 Provenance 服务 — 产品需求文档（历史方案）

> **方向说明（2026-06-27）**：本文描述的是一个与 aiida-core 零耦合的独立追溯服务，不能满足“以 AiiDA 为底座、完整使用其接口、面向实验室团队提供无代码业务闭环”的新目标。新前端产品方案以 [`files/FRONTEND_PRODUCT_DESIGN.md`](./FRONTEND_PRODUCT_DESIGN.md) 为准；本文仅作为现有 `provenance/` 子系统的实现依据保留，避免将两种架构混为一谈。

> 版本：v1.0 ｜ 日期：2026-06-26 ｜ 依据：`files/Provenance.md`
> 实现范围：**一期 MVP**（`Provenance.md` 第 16 节）
> 本 PRD 已与 `files/Provenance.md` 逐节比对，覆盖关系见第 11 节「验收标准矩阵」。

---

## 0. 文档说明与范围界定

### 0.1 本次开发范围（一期 MVP）

依据 `Provenance.md` 第 16 节，一期 MVP 必须交付：

1. 任务 / 阶段 / 节点 / 实验 / 数据产物基础模型
2. 过程事件接入 API（幂等、批量、异步、可重放）
3. 数据产物注册（API 自动注册为主）
4. 参数集与配置快照管理
5. 状态时间窗口关联
6. ProvenanceEdge 边表
7. 任务执行路径展示（任务追溯页）
8. 实验详情页追溯
9. 数据产物上游 / 下游查询
10. 复现包 JSON 导出
11. 基础权限和审计

### 0.2 本次开发明确不做（二 / 三期，记录备查）

- 图数据库 / 图计算服务（一期用关系表 + 边表，见第 7 节）
- 自动实验控制、设备驱动
- 复杂 AI Agent 写操作（一期 Agent 仅做只读查询 + AgentAction 记录）
- 全自动根因分析
- 完整 MLOps（数据集 / 模型 / 推理的完整血缘归**二期**，一期预留枚举与边类型但不建业务表）
- 大规模动态图谱计算

> 说明：`Provenance.md` 第 5、7.6、7.11、7.12 节出现的 Dataset / Model / InferenceResult / AgentAction 对象，本期**仅在边类型与节点类型枚举中预留**，不建立独立业务表与页面；预留是为了保证图谱查询与关系类型的前向兼容。

---

## 1. 项目背景与目标

### 1.1 定位

科研流程追溯 / Provenance 服务用于记录、管理和查询量子通信实验及任务执行过程中产生的**全链路过程信息**，将实验、任务、参数、配置、状态、数据产物、处理脚本统一组织为**可查询的过程图谱（ProvenanceGraph）**。

服务不替代数据采集、对象存储、时序库或流处理系统，而是对这些系统中产生的数据建立**统一的过程关联关系**。

### 1.2 必须能回答的 7 个问题（来源于 `Provenance.md` 第 1 节）

| # | 问题 | 对应能力 |
|---|------|---------|
| Q1 | 某个实验结果是如何产生的？ | 从结果反查来源（§7.8）|
| Q2 | 某个任务经历了哪些阶段和节点？ | 任务图谱（§7.1 / §7.6）|
| Q3 | 某个节点使用了哪些输入数据、参数、脚本、配置和设备状态？ | 节点详情 + USED 关系 |
| Q4 | 某个输出数据 / 报告 / 样本 / 模型结果来自哪些实验和处理过程？ | 上游追溯（§8.2）|
| Q5 | 某次实验失败时，失败发生在哪个阶段、哪个节点、哪类异常？ | 失败节点高亮 + 回放（§7.7）|
| Q6 | 相同实验能否在相同参数、配置、脚本、环境下复现？ | 复现包（§7.10）|
| Q7 | 某个训练集或模型版本引用了哪些实验数据，是否可信、是否可追溯？ | 二期（一期预留）|

### 1.3 与 AiiDA 的关系（`Provenance.md` 第 2 节）

借鉴 AiiDA 的 provenance 思想（ProcessNode / Data Node / 图谱 / QueryBuilder），但**不直接复用 aiida-core 代码**。本项目是独立服务。

---

## 2. 技术架构

### 2.1 总体架构

```
┌──────────────┐    HTTP/JSON     ┌─────────────────────────────┐
│  外部系统     │ ──────────────▶ │  FastAPI 后端 (事件接入/查询) │
│ (实验控制/    │   POST /events  │                             │
│  任务编排/    │                 │  ┌───────────────────────┐  │
│  数据处理)    │                 │  │  业务服务层 (services) │  │
└──────────────┘                 │  │  - 事件处理 (幂等)     │  │
       │                          │  │  - 图谱构建            │  │
       │                          │  │  - 追溯查询            │  │
┌──────────────┐    HTTP/JSON     │  │  - 复现包生成          │  │
│  React 前端  │ ◀──────────────▶ │  └───────────────────────┘  │
│ (Vite+AntD)  │                 │           │  │               │
└──────────────┘                 │           ▼  ▼               │
                                 │  PostgreSQL (元数据/边表)    │
                                 │  RabbitMQ  (异步事件队列)    │
                                 └─────────────────────────────┘
                                            │
                                            ▼
                                 对象存储 / 时序库（仅存引用与摘要，不在本期实现物理对接）
```

### 2.2 技术栈（已确认）

| 层 | 选型 | 说明 |
|----|------|------|
| 后端框架 | FastAPI | 异步、自动生成 OpenAPI |
| ORM | SQLAlchemy 2.x | 同步 Session（一期，事务一致性优先）|
| 数据库 | PostgreSQL 16（Docker）| 主存储 |
| 消息队列 | RabbitMQ 3.13（Docker）| 事件异步处理 / 死信队列（§7.2）|
| 迁移 | Alembic | 版本化 schema |
| 校验 | Pydantic v2 | 请求/响应模型 |
| 测试 | pytest + pytest-asyncio + httpx | TDD 单元/集成 |
| 前端 | React 18 + Vite + TypeScript | |
| UI 组件 | Ant Design 5 | |
| 图谱可视化 | @antv/g6 5 | 任务图谱 / 追溯图 |
| 前端测试 | Vitest + Playwright（E2E）| |
| 包管理 | uv（后端）/ pnpm（前端）| |

### 2.3 基础设施（Docker Compose）

- CPU 架构：本机为 **x86_64 (Intel)**，使用标准 `linux/amd64` 镜像，无需 platform 适配。
- 服务：
  - `postgres:16` — 端口 5432，库名 `provenance`，用户/密码 `provenance/provenance`
  - `rabbitmq:3.13-management` — AMQP 端口 5672，管理界面 15672
  - 健康检查 + 数据卷持久化
- 一期 MVP 阶段：RabbitMQ 用于事件异步处理管道（接收 → 入队 → worker 消费 → 写库），失败入死信队列。

### 2.4 存储分配设计（`Provenance.md` §12）

| 存储类型 | 承载数据 | 一期处理 |
|---------|---------|---------|
| 关系数据库（PostgreSQL）| Task/Phase/Node/ExperimentRun/DataArtifact 元数据/ParameterSet/ConfigSnapshot/ProvenanceEdge/AuditLog/RawEvent | ✅ 本期主存储 |
| 对象存储 | 原始实验文件、图片、报告、脚本、日志、模型文件、复现包 | 一期仅存 `storage_uri` 引用 + checksum/size，物理对象存储为外部系统（不对接）|
| 时序库 | 设备状态、环境状态、监控指标、任务运行指标 | 一期仅存 StateTimeWindow（时间范围 + 查询条件 + 摘要），不复制时序数据 |
| 图数据库 / 图查询层 | ProvenanceEdge、任务依赖图、血缘关系 | 一期用边表 + 索引（§3.9）；二期视压力引入图库 |
| 向量数据库 | 实验说明、报告、脚本说明、日志摘要、Agent 知识片段 | 三期 |

> 原则（§22）：大文件不入追溯库只存引用；状态数据不复制只存窗口与摘要；一期边表优先不引入图数据库。

---

## 3. 数据模型（详细字段 + 枚举）

> 主键统一为业务字符串 ID（`*_id`），由调用方提供或服务端生成（`<prefix>_<ulid>`）。所有表附加数据库自增 `pk` 作为内部主键以保证外键效率，业务 ID 加唯一索引。时间字段统一 `TIMESTAMPTZ`（UTC 存储）。

### 3.1 Task 任务

| 字段 | 类型 | 约束 | 说明 | 联动 |
|------|------|------|------|------|
| task_id | string | PK, 唯一 | 任务唯一标识 | 事件 TASK_CREATED 写入 |
| task_name | string | 非空 | 任务名称 | |
| task_type | enum | 非空 | `calibration` / `algorithm_validation` / `hybrid_compute` / `model_training` / `other` | |
| objective | text | 可空 | 任务目标 | |
| owner_id | string | 非空 | 负责人 | 审计 |
| status | enum | 非空, 默认 `draft` | `draft` / `running` / `success` / `failed` / `cancelled` | TASK_STARTED→running; TASK_FINISHED→success/failed/cancelled |
| start_time | timestamptz | 可空 | 开始时间 | TASK_STARTED 写入 |
| end_time | timestamptz | 可空 | 结束时间 | TASK_FINISHED 写入 |
| workflow_template_id | string | 可空 | 关联模板 | |
| parent_task_id | string | 可空, FK→Task | 上级任务 | 自动建 CONTAINS 边 |
| metadata_ | jsonb | 默认 {} | 扩展元数据 | |
| created_at | timestamptz | 非空 | 创建时间 | |
| updated_at | timestamptz | 非空 | 更新时间 | 任意变更触发 |

### 3.2 Phase 阶段

| 字段 | 类型 | 约束 | 说明 | 联动 |
|------|------|------|------|------|
| phase_id | string | PK, 唯一 | 阶段唯一标识 | PHASE_STARTED 写入 |
| task_id | string | 非空, FK→Task | 所属任务 | 自动建 Task CONTAINS Phase |
| phase_name | string | 非空 | 阶段名称 | |
| phase_order | int | 非空 | 顺序 | |
| condition_expr | text | 可空 | 执行条件 | |
| status | enum | 默认 `pending` | `pending` / `running` / `success` / `failed` / `skipped` | PHASE_STARTED→running; PHASE_FINISHED→success/failed/skipped |
| start_time | timestamptz | 可空 | | |
| end_time | timestamptz | 可空 | | |
| metadata_ | jsonb | 默认 {} | | |

### 3.3 ExecutionNode 执行节点（流程追溯核心）

| 字段 | 类型 | 约束 | 说明 | 联动 |
|------|------|------|------|------|
| node_id | string | PK, 唯一 | 节点唯一标识 | NODE_STARTED 写入 |
| task_id | string | 可空, FK→Task | 所属任务 | |
| phase_id | string | 可空, FK→Phase | 所属阶段 | 自动建 Phase CONTAINS Node |
| node_type | enum | 非空 | `experiment` / `compute` / `decision` / `inference` / `data_process` / `manual_step` | |
| node_name | string | 非空 | 节点名称 | |
| status | enum | 默认 `pending` | `pending` / `running` / `success` / `failed` / `cancelled` | NODE_STARTED→running; NODE_FINISHED→success; NODE_FAILED→failed |
| operator_id | string | 可空 | 执行人/系统账号 | |
| trigger_type | enum | 默认 `api` | `manual` / `schedule` / `api` / `workflow` / `agent` | |
| start_time | timestamptz | 可空 | | |
| end_time | timestamptz | 可空 | | |
| runtime_seconds | numeric | 可空 | 执行耗时 | NODE_FINISHED 时由 runtime 计算或 end-start |
| retry_count | int | 默认 0 | 重试次数 | |
| error_code | string | 可空 | 错误码 | NODE_FAILED 写入 |
| error_message | text | 可空 | 错误信息 | NODE_FAILED 写入 |
| metadata_ | jsonb | 默认 {} | 扩展上下文 | |

### 3.4 ExperimentRun 实验执行（ExecutionNode 的扩展类型）

> 与 ExecutionNode 一对一，通过 `node_id` 关联。

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| experiment_id | string | PK, 唯一 | 实验唯一标识 |
| node_id | string | 非空, 唯一, FK→ExecutionNode | 对应执行节点 |
| experiment_type | string | 非空 | 实验类型 |
| purpose | text | 可空 | 实验目的 |
| device_group_id | string | 可空 | 设备组 |
| parameter_set_id | string | 可空, FK→ParameterSet | 参数集（自动建 USED 边）|
| acquisition_config_id | string | 可空 | 采集配置 |
| config_snapshot_id | string | 可空, FK→ConfigSnapshot | 配置快照（自动建 USED 边）|
| state_window_id | string | 可空, FK→StateTimeWindow | 状态时间窗口（自动建 ALIGNED_WITH 边）|
| quality_status | enum | 默认 `unknown` | `unknown` / `valid` / `invalid` / `warning` / `incomplete` |
| quality_score | numeric | 可空 | 数据质量评分 |
| remark | text | 可空 | 备注 |

### 3.5 DataArtifact 数据产物

| 字段 | 类型 | 约束 | 说明 | 联动 |
|------|------|------|------|------|
| artifact_id | string | PK, 唯一 | 唯一标识 | ARTIFACT_REGISTERED / NODE_FINISHED.outputs 写入 |
| artifact_name | string | 非空 | 名称 | |
| artifact_type | enum | 非空 | `raw_data` / `processed_data` / `log` / `report` / `image` / `script` / `config` / `feature` / `dataset` / `model` / `inference_result` | |
| storage_type | enum | 非空 | `object` / `relational` / `timeseries` / `vector` / `graph` / `external` | |
| storage_uri | string | 非空 | 存储地址 | |
| schema_id | string | 可空 | 数据结构定义 | |
| checksum | string | 可空 | 校验值 | |
| size_bytes | bigint | 可空 | 数据大小 | |
| version | string | 非空, 默认 `1` | 数据版本 | 内容变化→新版本→VERSION_OF 边 |
| owner_id | string | 非空 | 负责人 | |
| created_by_node_id | string | 可空, FK→ExecutionNode | 生成节点 | 自动建 Node GENERATED Artifact 边 |
| created_at | timestamptz | 非空 | | |
| metadata_ | jsonb | 默认 {} | | |
| quality_status | enum | 默认 `unknown` | `unknown` / `valid` / `invalid` / `warning` / `incomplete` | |
| quality_score | numeric | 可空 | | |

### 3.6 ParameterSet 参数集

| 字段 | 类型 | 约束 | 说明 | 联动 |
|------|------|------|------|------|
| parameter_set_id | string | PK, 唯一 | 唯一标识 | |
| name | string | 非空 | 名称 | |
| version | string | 非空 | 参数版本 | |
| parameters | jsonb | 非空 | 参数内容（排序后参与哈希）| |
| hash | string | 非空, 唯一 | 参数内容哈希（确定性）| 相同内容→相同 hash（去重）|
| created_by | string | 非空 | 创建人 | |
| created_at | timestamptz | 非空 | | |

> 哈希规则：`sha256(canonical_json(parameters))`，其中 `canonical_json` = 对 dict 递归按 key 排序后 `json.dumps(..., separators=(',',':'), ensure_ascii=False)`。

### 3.7 ConfigSnapshot 配置快照

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| config_snapshot_id | string | PK, 唯一 | 唯一标识 |
| snapshot_time | timestamptz | 非空 | 快照时间 |
| hardware_topology | jsonb | 可空 | 硬件拓扑 |
| software_versions | jsonb | 可空 | 软件版本 |
| control_parameters | jsonb | 可空 | 控制参数 |
| device_configs | jsonb | 可空 | 设备配置 |
| environment_config | jsonb | 可空 | 环境配置 |
| hash | string | 非空 | 快照哈希（同 ParameterSet 规则）|
| created_by | string | 非空 | 创建人或系统 |
| created_at | timestamptz | 非空 | |

### 3.8 StateTimeWindow 状态时间窗口

| 字段 | 类型 | 约束 | 说明 | 联动 |
|------|------|------|------|------|
| state_window_id | string | PK, 唯一 | 唯一标识 | |
| target_type | enum | 非空 | `task` / `phase` / `node` / `experiment` | |
| target_id | string | 非空 | 关联对象 ID | 自动建 ALIGNED_WITH 边 |
| start_time | timestamptz | 非空 | 窗口开始 | |
| end_time | timestamptz | 非空 | 窗口结束 | |
| time_precision_ms | int | 默认 0 | 时间精度 | |
| timeseries_query | jsonb | 可空 | 状态数据查询条件 | |
| snapshot_summary | jsonb | 可空 | 状态摘要（见 §7.5 示例）| |
| abnormal_flags | jsonb | 默认 {} | 异常标记 | 存在异常→关联对象质量降级 |
| created_at | timestamptz | 非空 | | |

### 3.9 ProvenanceEdge 追溯关系（边表）

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| edge_id | string | PK, 唯一 | 关系唯一标识 |
| source_type | enum | 非空 | `task` / `phase` / `node` / `artifact` / `parameter` / `config` / `state_window` / `dataset` / `model` |
| source_id | string | 非空 | 源对象 ID |
| target_type | enum | 非空 | 同 source_type 取值 |
| target_id | string | 非空 | 目标对象 ID |
| edge_type | enum | 非空 | 见第 6 节关系类型表 |
| direction | enum | 默认 `forward` | `forward` / `reverse` |
| confidence | numeric | 默认 1.0 | 可信度（§9）|
| created_by | string | 非空 | 创建人或系统 |
| created_at | timestamptz | 非空 | |
| metadata_ | jsonb | 默认 {} | |

> 唯一约束：`(source_type, source_id, target_type, target_id, edge_type)` 防重复边；为 `(target_type, target_id)`、`(source_type, source_id)`、`(edge_type)` 建索引以支持上下游查询。

### 3.10 RawEvent 原始事件表（幂等 + 审计基础）

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| event_id | string | PK, 唯一 | 事件唯一标识（幂等键）|
| event_type | enum | 非空 | 见 §4.1 |
| source_system | string | 非空 | 来源系统 |
| event_time | timestamptz | 非空 | 事件时间 |
| trace_id | string | 可空 | 追踪 ID |
| raw_payload | jsonb | 非空 | 完整原始报文 |
| processing_status | enum | 默认 `pending` | `pending` / `processed` / `failed` |
| processed_at | timestamptz | 可空 | 处理完成时间 |
| error | text | 可空 | 处理错误信息 |
| received_at | timestamptz | 非空 | 接收时间 |

### 3.11 FailedEvent 错误事件表（死信 / 可重放）

复用 RawEvent 中 `processing_status = 'failed'` 的记录；提供查询与重放 API。不单独建表，降低冗余（满足 `Provenance.md` §13.2「写入错误事件表」语义）。

### 3.12 AuditLog 审计日志

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| audit_id | string | PK | 审计记录 ID |
| actor_id | string | 非空 | 操作人/系统/Agent |
| actor_type | enum | 非空 | `user` / `system` / `agent` |
| action | enum | 非空 | 见 §8.2 |
| target_type | string | 非空 | 操作对象类型 |
| target_id | string | 非空 | 操作对象 ID |
| before_value | jsonb | 可空 | 修改前值（关系修改时）|
| after_value | jsonb | 可空 | 修改后值 |
| detail | jsonb | 可空 | 附加详情 |
| created_at | timestamptz | 非空 | |

### 3.13 预留对象（二期，本期不建业务表）

- Dataset / Model / InferenceResult（数据集与模型血缘，§7.11）
- AgentAction（Agent 操作审计，§7.12）—— 一期仅记录 Agent 只读查询到 AuditLog

---

## 4. API 设计（一期 MVP）

> 所有 API 前缀：`/api/provenance`。鉴权：一期采用简单 `X-User-Id` + `X-Role` 头（基础权限，§8），生产级 RBAC 后续。

### 4.1 事件接入 `POST /events`

**幂等键：** `event_id`。重复 `event_id` 返回原结果（HTTP 200，不重复生成节点/边）。

**支持：** 单条 / 批量（数组）/ 异步处理 / 错误重放。

请求体（单条，见 `Provenance.md` §7.2 统一格式）：

```json
{
  "event_id": "evt_20260626_000001",
  "event_type": "NODE_FINISHED",
  "source_system": "experiment-control-system",
  "event_time": "2026-06-26T10:00:00.000Z",
  "trace_id": "trace_task_001",
  "task_id": "task_001",
  "phase_id": "phase_001",
  "node_id": "node_001",
  "operator_id": "user_001",
  "payload": {
    "status": "success",
    "inputs": [{"artifact_id": "raw_001", "artifact_type": "raw_data"}],
    "outputs": [{
      "artifact_name": "processed_result.csv",
      "artifact_type": "processed_data",
      "storage_uri": "s3://bucket/path/processed_result.csv",
      "checksum": "xxxx"
    }],
    "parameters": {"window_size": 1000, "threshold": 0.8},
    "runtime": {"start_time": "...", "end_time": "..."}
  }
}
```

**一期支持的事件类型（16 类，见 `Provenance.md` §7.2）：**
TASK_CREATED, TASK_STARTED, TASK_FINISHED, PHASE_STARTED, PHASE_FINISHED, NODE_STARTED, NODE_FINISHED, NODE_FAILED, ARTIFACT_REGISTERED, PARAMETER_USED, CONFIG_SNAPSHOT_CREATED, STATE_WINDOW_ALIGNED, DATA_DERIVED, DATASET_CREATED, MODEL_TRAINED, INFERENCE_FINISHED。

> 一期完整接收并落 RawEvent；其中 DATASET_CREATED / MODEL_TRAINED / INFERENCE_FINISHED 一期仅入库审计、不触发图谱建模（二期实现）。

**响应：**
```json
{"event_id": "...", "status": "accepted", "processing_status": "processed", "duplicated": false}
```

**联动行为：** 见第 6 节。

### 4.2 任务图谱 `GET /tasks/{task_id}/graph`

参数：`depth`（默认 3）、`include_artifacts`、`include_state`、`include_logs`、`only_actual_path`。

返回：任务及其阶段、节点、产物、参数、配置、状态窗口及它们之间的边，组装为图结构（nodes + edges），用于前端 G6 渲染。

### 4.3 数据产物上游 `GET /artifacts/{artifact_id}/upstream`

沿 GENERATED / DERIVED_FROM / USED 等边的反向路径，返回生成该产物的节点、输入数据、参数、配置、所属任务/实验、状态窗口、上游原始数据。

### 4.4 数据产物下游 `GET /artifacts/{artifact_id}/downstream`

返回该产物被哪些节点使用、派生出哪些产物、影响哪些报告/模型。支持按 `impact_type` / `task_id` / `time` / `owner` 筛选。

### 4.5 实验追溯 `GET /experiments/{experiment_id}`

返回：实验元信息、任务归属、输入输出产物、参数集、配置快照、状态窗口、日志、报告（聚合视图）。

### 4.6 状态影响 `GET /state-windows/{state_window_id}/affected-targets`

返回某状态窗口影响的实验、任务、节点、数据产物（沿 ALIGNED_WITH 反查 + 时间窗口重叠）。

### 4.7 复现包 `POST /reproducibility-packages`

请求体：
```json
{
  "target_type": "experiment",   // experiment | task | node
  "target_id": "exp_001",
  "include_files": false,
  "include_logs": true,
  "include_state_summary": true,
  "format": "json"               // 一期仅 json
}
```
返回：复现包 JSON（含 §7.10 全部 13 项内容）+ 生成记录（生成时间、生成者、版本）。

### 4.8 数据产物注册 CRUD

- `POST /artifacts` 注册（自动建 GENERATED 边，若指定 `created_by_node_id`）
- `GET /artifacts/{id}` 详情
- `GET /artifacts` 列表（分页、按 type/owner/quality 筛选）
- `DELETE /artifacts/{id}` 仅删注册关系（标记 `metadata_.deleted=true`），不删物理数据；需 `data_manager` 角色

### 4.9 参数集 / 配置快照

- `POST /parameter-sets`（自动算 hash，去重）
- `GET /parameter-sets/{id}`、`GET /parameter-sets`（按 hash/version 查）
- `POST /config-snapshots`、`GET /config-snapshots/{id}`
- `GET /parameter-sets/compare?left=&right=` 参数对比（一期：JSON diff 摘要）
- `GET /config-snapshots/compare?left=&right=` 配置对比

### 4.10 管理类

- `GET /events/failed` 查询失败事件
- `POST /events/{event_id}/replay` 重放
- `GET /audit-logs` 审计查询
- `GET /healthz`、`GET /readyz` 健康检查

---

## 5. 前端页面设计（5 个页面）

> 框架：React 18 + Vite + TypeScript + Ant Design 5 + @antv/g6。
> 布局：左侧导航 + 顶部面包屑 + 主内容区。统一通过 OpenAPI 生成的 client 调后端。

### 5.1 任务追溯页（`/tasks/:taskId`）

**页面区域（`Provenance.md` §9.1）：**
1. 任务基本信息卡片
2. 阶段与节点流程图（G6，横向流程，阶段为容器节点）
3. 执行时间线（AntD Timeline，按 start_time 排序）
4. 节点状态统计（按 status 分组计数，AntD Statistic）
5. 输入输出数据列表（Table）
6. 异常节点列表（筛选 status=failed/error_message 非空）
7. 关联报告和日志（列表 + 跳转）
8. 操作按钮：查看图谱（跳 5.3）、导出复现包（跳 5.5）、生成报告（二期，禁用）

**字段（基本信息卡片）：** task_name、task_type、status（Tag 着色）、owner_id、objective、start_time、end_time、duration、parent_task_id、workflow_template_id。

**数据联动：**
- 进入页面 → `GET /tasks/{id}/graph?depth=3&include_artifacts=true`，分别填充流程图、时间线、统计、IO 列表。
- 流程图节点点击 → 右侧抽屉显示节点详情（§5.3 抽屉复用）。
- 失败节点在流程图中高亮红色 + 异常列表点击定位。
- `only_actual_path` 切换 → 重新请求，仅渲染实际执行（status≠pending/skipped）路径。
- 状态窗口存在 abnormal → 任务卡片显示异常徽标。

### 5.2 实验详情页（`/experiments/:experimentId`）

**页面区域（`Provenance.md` §9.2）：** 实验元信息 / 参数集 / 采集配置 / 配置快照 / 原始数据 / 处理数据 / 状态时间窗口 / 环境设备状态曲线 / 日志 / 报告 / 上下游追溯入口（11 区）。

**字段：** experiment_id、experiment_type、purpose、quality_status（Tag）、quality_score、对应 node_id、device_group_id、parameter_set_id、config_snapshot_id、state_window_id。

**数据联动：**
- `GET /experiments/{id}` 聚合填充所有区域。
- 状态窗口区 → 若 `abnormal_flags` 非空，显示异常标记 + 「查看曲线」跳转（一期曲线用占位/示意，真实时序对接二期）。
- 上下游追溯入口 → 点击跳 5.3 图谱页并定位该实验。
- 参数集 / 配置快照 → 点击展开 JSON，支持「对比」（选两个跳对比视图，一期复用 compare API）。

### 5.3 Provenance 图谱页（`/provenance/graph`）

**页面能力（`Provenance.md` §9.3）：**
1. 图谱节点展示（G6，节点按类型着色/图标）
2. 关系展示（边按 edge_type 标注）
3. 节点类型筛选（多选）
4. 关系类型筛选（多选）
5. 上游/下游切换（按钮组，切换查询方向）
6. 查询深度设置（Slider 1–5）
7. 失败路径高亮
8. 异常状态高亮
9. 图谱导出（导出为 JSON，调用 §7.6 验收 5）
10. 节点详情抽屉（点击节点弹出 Drawer，展示该节点完整信息 + 直接上下游）

**数据联动：**
- 顶部搜索：选择起点对象类型 + ID + 方向 + 深度 → 调 upstream/downstream 或 graph 接口。
- 筛选变化 → 前端过滤已加载的 nodes/edges（无需重请求，提升性能）。
- 节点抽屉点击「查看上游/下游」→ 以该节点为新起点展开（图增量加载）。

### 5.4 数据产物详情页（`/artifacts/:artifactId`）

**页面区域（`Provenance.md` §9.4）：** 基本信息 / 存储位置 / 数据版本 / 数据质量 / 生成来源 / 使用去向 / 关联实验 / 关联任务 / 关联模型（二期占位）/ 下载或预览。

**字段：** artifact_name、artifact_type、storage_type、storage_uri、checksum、size_bytes、version、quality_status、quality_score、owner_id、created_by_node_id、created_at。

**数据联动：**
- `GET /artifacts/{id}` 基本信息 + `GET /artifacts/{id}/upstream` 生成来源 + `GET /artifacts/{id}/downstream` 使用去向，三接口填充。
- 「下载/预览」：一期 storage_uri 为外部引用，提供「复制 URI」+ 权限校验（`data_download` 角色）。
- 版本切换 → 查询同 lineage 的 VERSION_OF 链，切换展示。

### 5.5 复现包页面（`/reproducibility`）

**页面能力（`Provenance.md` §9.5）：**
1. 选择复现对象（类型 experiment/task/node + ID 选择器）
2. 选择包含内容（include_files / include_logs / include_state_summary 复选）
3. 生成复现包（调用 §4.7）
4. 查看复现包内容（折叠面板展示 13 项）
5. 下载复现包（一期 JSON 文件下载）
6. 查看复现包生成记录（历史列表，按生成时间倒序）

**数据联动：**
- 生成 → `POST /reproducibility-packages` → 展示结果 JSON + 记入本地历史 + 后端审计。
- 大文件引用提示：`include_files=false` 时提示「大文件仅保存引用」。

---

## 6. 数据联动规则（事件 → 模型 → 边 → 图谱）

> 这是系统的核心业务逻辑，对应 `Provenance.md` §7.6「图谱生成规则」与 §13「事件处理流程」。

### 6.1 事件处理标准流程

```
外部系统产生事件
  → POST /events 接收
  → 写 RawEvent（processing_status=pending）    ← 原始报文持久化（可靠性）
  → 幂等校验（event_id 已存在则直接返回，不重复处理）
  → 解析 payload
  → 创建/更新 Task / Phase / Node / Artifact
  → 生成 ProvenanceEdge（见 6.3）
  → 触发状态时间对齐（STATE_WINDOW_ALIGNED）
  → 写审计日志
  → processing_status=processed
（任一步失败 → processing_status=failed + error，可重放）
```

### 6.2 各事件类型的联动行为

| 事件类型 | 模型写入 | 自动生成的边 |
|---------|---------|-------------|
| TASK_CREATED | 创建 Task(status=draft) | 若有 parent_task_id → Task CONTAINS Task |
| TASK_STARTED | Task.status=running, start_time | （建立 task→phase CONTAINS 在 phase 创建时）|
| TASK_FINISHED | Task.status=success/failed/cancelled, end_time | 若 depends_on → Task DEPENDS_ON Task |
| PHASE_STARTED | 创建/更新 Phase(status=running) | Task CONTAINS Phase |
| PHASE_FINISHED | Phase.status 更新 | |
| NODE_STARTED | 创建/更新 ExecutionNode(status=running) | Phase CONTAINS Node；若 node_type=experiment 创建 ExperimentRun |
| NODE_FINISHED | Node.status=success, end_time, runtime_seconds | 见 6.3（USED/GENERATED/DERIVED_FROM）|
| NODE_FAILED | Node.status=failed, error_code, error_message | （仍建 USED 边记录输入）|
| ARTIFACT_REGISTERED | 创建 DataArtifact | 若 created_by_node_id → Node GENERATED Artifact |
| PARAMETER_USED | 创建/复用 ParameterSet（按 hash 去重）| Node USED Parameter |
| CONFIG_SNAPSHOT_CREATED | 创建 ConfigSnapshot | 若绑定 node → Node USED Config（+ SNAPSHOT_OF experiment）|
| STATE_WINDOW_ALIGNED | 创建 StateTimeWindow + snapshot_summary + abnormal_flags | target ALIGNED_WITH StateWindow；abnormal 时降级关联对象质量 |
| DATA_DERIVED | 创建 derived DataArtifact | Artifact DERIVED_FROM Artifact |
| DATASET_CREATED | （二期）入库审计 | （二期）INCLUDED_IN |
| MODEL_TRAINED | （二期）入库审计 | （二期）TRAINED_BY / GENERATED Model |
| INFERENCE_FINISHED | （二期）入库审计 | （二期）INFERRED_BY / USED Model |

### 6.3 NODE_FINISHED 边生成细则（最关键）

节点结束事件 payload 含 `inputs[]`、`outputs[]`、`parameters{}`：

1. 对每个 input：`ExecutionNode USED DataArtifact(input.artifact_id)`
   - 若 input.artifact_id 不存在 → 创建 placeholder DataArtifact（quality_status=incomplete，metadata.placeholder=true），后续注册补全。
2. 对每个 output：
   - 创建/更新 DataArtifact（created_by_node_id = node_id）
   - `ExecutionNode GENERATED DataArtifact`
   - 若该 output 由某 input 处理而来（payload 显式声明 `derived_from`，或同节点同时有 input/output）→ `DataArtifact(output) DERIVED_FROM DataArtifact(input)`
3. parameters：`ExecutionNode USED ParameterSet`（参数集按 §4.9 去重）

### 6.4 缺失上游处理（`Provenance.md` §13.2）

- 引用的 artifact_id / parameter_set_id 等不存在 → 创建 placeholder 节点（quality=incomplete），后续对象注册时自动补全关系。
- 关系生成失败 → 事件保持 pending，定时任务/重放补偿。

---

## 7. 追溯关系与图谱生成规则

### 7.1 关系类型（`Provenance.md` 第 6 节，11 类）

| 关系类型 | 含义 | 一期是否生成 |
|---------|------|------------|
| CONTAINS | 包含（任务→阶段→节点）| ✅ |
| DEPENDS_ON | 依赖（任务间）| ✅ |
| USED | 使用（节点→数据/参数/配置）| ✅ |
| GENERATED | 生成（节点→产物/模型）| ✅ |
| DERIVED_FROM | 派生（数据→数据）| ✅ |
| SNAPSHOT_OF | 快照（配置→实验）| ✅ |
| ALIGNED_WITH | 时间对齐（对象→状态窗口）| ✅ |
| VERSION_OF | 版本（数据版本链）| ✅ |
| INCLUDED_IN | 数据集包含样本 | ⏳ 二期（预留）|
| TRAINED_BY | 训练关系 | ⏳ 二期（预留）|
| INFERRED_BY | 推理关系 | ⏳ 二期（预留）|

### 7.2 图谱节点类型（一期实际建模）

Task / Phase / ExecutionNode / ExperimentRun / DataArtifact / ParameterSet / ConfigSnapshot / StateTimeWindow（Dataset/Model/InferenceResult 预留枚举，二期建模）。

### 7.3 图谱生成规则（`Provenance.md` §7.6，12 条，全部一期实现）

见 §6.2 / §6.3 联动表，规则 1–12 均在一期事件处理中实现。

---

## 8. 权限与审计（一期基础版）

### 8.1 权限粒度与角色（一期简化 RBAC）

系统角色与业务角色映射（`Provenance.md` §4 用户角色 + §10.1 权限粒度）：

| 业务角色（§4） | 系统角色 | 权限 |
|------|------|------|
| 科研人员 | `researcher` | 查看实验/任务/图谱、查询上下游、生成复现包 |
| 实验工程师 | `engineer` | researcher + 人工补录（标记 manual）|
| 算法人员 | `researcher` | 同科研人员（查找训练样本、追踪来源、评估质量）|
| 项目负责人 | `researcher`+（admin 视组织）| 查看任务进度、失败节点、数据产出（只读为主）|
| 平台管理员 | `admin` | 全部 + 修改追溯关系、审核提升可信度、管理规则 |
| 数据管理 | `data_manager` | 数据下载、删除注册关系 |
| **AI Agent** | `agent`（一期只读）| 调用查询 API（图谱/上下游/复现），**写操作只生成建议不执行**，全部调用入 AuditLog（`agent_call_tool`）；AgentAction 完整模型二期 |

鉴权方式：请求头 `X-User-Id` + `X-Role`（一期，不做行级权限细化，仅角色级；行级/脱敏二期）。

> 无权限数据：一期在图谱查询中按 owner_id 粗粒度过滤（脱敏二期）。

### 8.2 审计事件（`Provenance.md` §10.2，10 类，一期全覆盖）

`view_experiment` / `view_task` / `query_graph` / `download_data` / `generate_reproducibility_package` / `modify_relation` / `manual_record` / `agent_call_tool` / `agent_generate_report` / `delete_or_archive`。

规则：
1. 追溯关系修改必须记录 before/after（AuditLog.before_value / after_value）。
2. 人工补录必须标记来源 manual（edge.confidence≤0.6，metadata.source=manual）。
3. 自动采集 vs 人工补录在图谱中可区分（confidence + metadata.source）。

---

## 9. 数据质量与可信度（`Provenance.md` §11）

### 9.1 质量状态枚举

`unknown` / `valid` / `invalid` / `warning` / `incomplete`。

### 9.2 可信度规则（confidence 默认值）

| 来源 | 默认 confidence |
|------|----------------|
| 系统自动采集事件 | 1.0 |
| 外部系统同步但缺校验值 | 0.8 |
| 人工补录 | 0.6 |
| 管理员审核通过 | 可提升（最高 1.0）|

### 9.3 自动质量标记规则

- 缺失参数 / 配置 / 状态窗口的实验 → `quality_status = incomplete`。
- 状态窗口存在 abnormal → 关联实验 `quality_status = warning`。
- 校验值缺失的外部同步 → confidence=0.8。

---

## 10. 非功能需求（`Provenance.md` §15）

| 类别 | 要求 | 一期达成方式 |
|------|------|------------|
| 性能 | 事件批量提交 | 批量接口 + RabbitMQ 异步 |
| 性能 | 图谱查询 3 层内秒级 | 边表索引 + 单次查询组装 |
| 性能 | 大图查询异步 | 一期 depth≤5 同步，超限返回提示（异步二期）|
| 性能 | 回放页首屏 3s | graph 接口仅返基础结构，详情懒加载 |
| 性能 | 大文件只存引用 | DataArtifact 仅存 storage_uri/checksum |
| 可靠性 | 事件幂等 | event_id 唯一约束 |
| 可靠性 | 原始事件持久化 | RawEvent 表 |
| 可靠性 | 关系生成失败可重放 | failed 状态 + replay API |
| 可靠性 | 图谱索引失败不影响入库 | 解析与建边分离事务 |
| 可靠性 | 关键修改审计 | AuditLog |
| 可靠性 | 自动/人工可区分 | confidence + metadata.source |
| 安全 | 产物访问鉴权 | 角色级 |
| 安全 | 图谱继承数据权限 | owner 过滤（一期粗粒度）|
| 安全 | Agent 写操作审计 | AuditLog |
| 安全 | 破坏性操作人工确认 | delete 类操作需确认标记 |
| 安全 | 复现包下载鉴权 | 角色校验 |
| 安全 | 敏感数据脱敏 | 二期 |

### 10.5 外部接口边界（`Provenance.md` §14）

| 对接系统 | 接口内容 | 一期方向 |
|---------|---------|---------|
| 实验控制系统 | 实验开始/结束、参数、原始数据、日志、异常 | **入**：事件来源（NODE_*/ARTIFACT_REGISTERED）|
| 任务编排系统 | 任务、阶段、节点、依赖、状态变更 | **入**：事件来源（TASK_*/PHASE_*）|
| 数据采集系统 | 原始数据注册、采集配置、采集状态 | **入**：ARTIFACT_REGISTERED |
| 对象存储 | 文件 URI、大小、checksum | **引用**：storage_uri |
| 时序数据库 | 状态窗口查询、状态摘要 | **引用**：StateTimeWindow.timeseries_query |
| 数据处理服务 | 输入、输出、脚本、处理参数 | **入**：NODE_FINISHED（data_process）|
| 模型训练服务 | 训练集、训练参数、模型产物、评估指标 | 二期（MODEL_TRAINED 预留）|
| 推理服务 | 模型版本、推理输入、输出 | 二期（INFERENCE_FINISHED 预留）|
| AI Agent 平台 | 工具调用、查询上下文、回答引用、写操作审计 | 一期只读查询 + 审计 |
| 权限系统 | 用户、角色、对象权限、行级权限 | 一期角色级（X-Role）；行级二期 |

> 一期核心是**统一事件协议**（§4.1）：所有「入」向系统通过事件接入；「引用」向系统通过 URI/查询条件间接关联，不直接对接物理存储。

### 10.6 实施约束（`Provenance.md` §22）

1. 不依赖人工录入作为主要追溯来源，核心过程通过系统事件自动采集。
2. 人工补录必须明显标记、设置较低可信度（confidence≤0.6，metadata.source=manual）。
3. 原始大文件不进追溯库，只存对象存储引用、元数据和校验值。
4. 状态数据不复制到追溯库，只存时间窗口、查询条件和摘要。
5. 一期优先做边表 + 查询 API，不引入图数据库。
6. 必须先统一事件协议（§4.1），否则后续系统难以接入。
7. 追溯图谱服务业务问题，不做单纯技术展示。

---

## 11. 验收标准矩阵（与 `Provenance.md` 逐条映射）

| 需求章节 | 验收标准 | PRD 落点 | 状态 |
|---------|---------|---------|------|
| §7.1 流程模板 | ①创建发布≥3阶段5节点模板 ②基于模板生成任务结构 ③模板修改不影响已建任务 | 一期：**支持基于模板结构创建任务**（通过事件批量下发阶段/节点）；完整模板管理 UI 列为二期。模板数据模型预留 `workflow_template_id` | ⚠️ 部分（建模✓，模板管理 UI 二期）|
| §7.2 事件接入 | ①幂等 ②重复 event_id 不重复生成 ③NODE_FINISHED 自动建边 ④失败入死信/错误表 ⑤保留原始报文 | §4.1 / §6 / §3.10 / §3.11 | ✅ |
| §7.3 数据产物注册 | ①对象存储注册 ②DB 表/查询注册 ③自动建 GENERATED ④删除仅删注册关系 | §4.8 / §6.2 | ✅（②DB 表注册一期为 API 声明 storage_type=relational，物理扫描二期）|
| §7.4 参数/配置 | ①同内容同 hash ②变化生新版本 ③查看实验参数配置 ④对比差异 ⑤反查硬件/软件/控制参数 | §3.6 / §3.7 / §4.9 | ✅ |
| §7.5 状态对齐 | ①按实验时间生窗口 ②按阶段 ③按节点 ④查状态 ⑤查环境 ⑥摘要 ⑦标记异常 ⑧ALIGNED_WITH ⑨手动调整窗口 ⑩调整历史 | §3.8 / §4.6 / §6.2 / §9.3 | ✅（⑨⑩手动调整+历史一期为 API 支持，UI 二期）|
| §7.6 图谱生成 | ①从产物查上游 ②从实验查下游 ③从任务查全图 ④从模型查训练来源 ⑤图谱导出 JSON | §4.2/4.3/4.4 / §5.3 / §7 | ✅（④模型血缘二期，预留）|
| §7.7 过程回放 | ①历史任务完整路径 ②实际执行路径 ③失败高亮 ④点失败节点看日志/IO/状态/配置 | §5.1 / §4.2 only_actual_path | ✅（筛选失败/人工/模型/数据处理节点✓；导出报告二期）|
| §7.8 反查来源 | ①报告反查 ②样本反查 ③模型反查 ④层级展开折叠 | §4.3 / §5.3 / §5.4 | ✅（②③样本/模型二期预留）|
| §7.9 追踪下游 | ①artifact_id 查下游 ②config_snapshot_id 查实验 ③state_window_id 查受影响 ④筛选 | §4.4 / §4.6 | ✅ |
| §7.10 复现包 | ①生成 ②含重建元数据 ③大文件仅引用 ④记录生成时间/者/版本 | §4.7 / §5.5 | ✅（JSON✓；ZIP/对象存储目录二期）|
| §7.11 数据集/模型 | 5 条验收 | §0.2 / §3.13 | ⏳ 二期 |
| §7.12 Agent | 4 条验收 | §3.13 / §8.2 | ⏳ 二期（一期 Agent 只读查询入审计）|
| §10 权限审计 | ①修改记前后值 ②补录标 manual ③自动/人工可区分 ④无权限脱敏 | §8 | ✅（④脱敏二期）|
| §11 质量 | ①看质量状态 ②看关系来源 ③筛选 valid 构建训练集 ④Agent 提示风险 | §9 / §4.8 筛选 | ✅（③④训练集/Agent 二期）|
| §20 关键用例 | 6 个 E2E 用例 | §阶段4 | 见 TEST_CASES.md |

---

## 12. 范围外明确清单（二期 / 三期）

**二期：** 图谱可视化增强、过程回放增强、失败路径分析、状态异常影响分析、数据集与模型血缘、语义检索、Agent 可追溯回答、数据质量评分细化、复现包 ZIP 导出、图数据库/加速、完整模板管理 UI、状态窗口手动调整 UI、行级权限与脱敏。

**三期（AI4S 闭环）：** AI4S 数据集工厂、训练样本自动生成、特征与标签管理、模型训练过程追溯、推理结果回流、实验参数推荐、历史过程优化建议、Agent 辅助实验设计。

---

## 13. 交付物清单（一期 MVP）

**后端：**
- `provenance/backend/`：FastAPI 应用、SQLAlchemy 模型（§3）、Alembic 迁移、服务层（事件处理/图谱/追溯/复现包）、API 路由（§4）。
- 测试：pytest 单元 + 集成（TDD）。

**前端：**
- `provenance/frontend/`：React + Vite + AntD，5 个页面（§5）。
- 测试：Vitest 组件测试 + Playwright E2E（§阶段4）。

**基础设施：**
- `provenance/docker-compose.yml`：PostgreSQL 16 + RabbitMQ 3.13（x86_64 标准镜像）。

**文档（`files/`）：**
- `PRD.md`（本文档）、`TEST_CASES.md`（阶段2）。
