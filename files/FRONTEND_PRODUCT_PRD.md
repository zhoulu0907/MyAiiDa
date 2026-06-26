# AiiDA 实验室科研工作台——前端产品 PRD（MVP 全栈闭环）

> 版本：v1.0
> 日期：2026-06-27
> 依据：[`FRONTEND_PRODUCT_DESIGN.md`](./FRONTEND_PRODUCT_DESIGN.md)（上篇·无代码开展实验）+ [`FRONTEND_PRODUCT_DESIGN_STEP2.md`](./FRONTEND_PRODUCT_DESIGN_STEP2.md)（下篇·数据管理平台）
> 范围：上篇 §11 MVP 闭环 + 下篇 §17 阶段一基础闭环，二者共用同一项目、短编号、任务中心与业务后端，**不建设两套产品**。
> 技术栈：React 18 + TypeScript + Vite + Ant Design 5（前端）/ Python FastAPI（业务后端，真实调用 AiiDA）/ Playwright（E2E）。
> 代码位置：仓库内 `workbench/`，与 `provenance/` 子系统并列、相互独立。

---

## 0. 文档说明与覆盖约定

本 PRD 是两份设计文档的**工程化细化**，不替代设计文档。设计文档定义"做什么、为什么"，本 PRD 定义"几个页面、每页字段、数据如何联动、API 契约"。

**覆盖验证方法**：本文末尾 §14 提供"设计文档章节 → PRD 实现"对照表；§15 提供"MVP 验收场景 → 测试用例"追溯表。任何设计文档中的 MVP 要求在此表都能找到对应的页面/字段/API/测试。

**术语**：本文坚持设计文档 §8.1 的文案翻译规则（ProcessNode→运行、WorkChain→实验流程、CalcJob→计算步骤、Data Node→数据资产、Computer→计算资源、Code→计算软件、provenance→来源与过程、exit status→失败原因、UUID/PK→技术标识折叠）。

---

## 1. MVP 范围界定

### 1.1 本轮纳入（MVP 闭环）

来源：上篇 §11 MVP 第 1–8 项 + 下篇 §17 阶段一第 1–11 项，去重合并为以下能力域：

| 能力域 | MVP 内容 | 来源 |
|---|---|---|
| 认证与项目 | 登录；项目/成员只读权限 | 上 11.1 |
| 方案库 | 方案列表；ProcessSpec 动态表单 | 上 11.2 |
| 实验提交 | 单次提交 + 参数扫描矩阵；提交预检 | 上 11.3 |
| 监控处置 | 批次监控；终止；克隆重跑 | 上 11.4 |
| 数据资产 | 列表、详情七页签、文件下载、关键 provenance 链 | 上 11.5 / 下 4/7 |
| 数据进入 | 文件/目录导入 + 类型识别 + 来源 + 重复检测 + 不可变修订 | 下 6/17.2/17.3 |
| 数据集 | Group 数据集、发布快照、批量加入实验 | 下 8 / 上 11.6 |
| 结果对比判读 | 并排对比、人工判读、项目数据集 | 上 11.6 / 下 7.3 |
| 资源只读 | Computer/Code 只读选择与健康状态 | 上 11.7 |
| 归档交付 | archive 导出 test-run + 执行 + 报告；process/group dump | 上 11.8 / 下 11 |
| 治理 | comments、extras 质量状态、业务审计；删除 dry-run + 确认 | 下 12/13 |
| 通用底座 | 全局搜索、任务中心、短编号、文案/单位/时区 | 上 4/10 |

### 1.2 本轮明确排除（留待后续阶段）

- Computer/Code 可视化配置向导、暂停/继续、检查点恢复（上篇第二阶段）。
- 自然语言检索（上篇第二阶段，须显示解析后条件）。
- RemoteData 可访问性/retrieve/stash/restore/清理策略（下篇阶段二）。
- calculation caching 命中解释/治理（下篇阶段二）。
- archive 导入/迁移/合并/只读 profile 挂载（下篇阶段二）。
- 文件内容全文索引、跨实验室联邦共享、AI 助手（下篇阶段二 / 上篇第三阶段）。

> 这些在 PRD 中标注为 **[后续阶段]**，不进入 MVP 测试与实现。

---

## 2. 技术架构

### 2.1 总体分层

```
┌─────────────────────────────────────────────────────────────┐
│  前端 SPA：React 18 + TS + Vite + Ant Design 5 + @antv/g6   │
│  （workbench/frontend）                                      │
└───────────────────────────┬─────────────────────────────────┘
                            │ HTTPS REST + SSE（实时状态）
┌───────────────────────────▼─────────────────────────────────┐
│  业务后端：FastAPI（workbench/backend）                       │
│  - 认证/授权/审计  - 短编号/读模型聚合  - 表单 schema 生成     │
│  - ProcessBuilder 构造与 submit  - process control            │
│  - 导入/导出/dump/删除预演  - 任务中心                          │
└───────────────────────────┬─────────────────────────────────┘
                            │ load_profile() 后直接调用
┌───────────────────────────▼─────────────────────────────────┐
│  AiiDA Core（src/aiida）：事实源                              │
│  ORM/QueryBuilder/Group/ProcessSpec/submit/archive/Data       │
│  + storage(disk-objectstore) + daemon(RabbitMQ)               │
└─────────────────────────────────────────────────────────────┘
```

**关键约束（来自设计文档）**：
- 前端**绝不直连 AiiDA**，所有写操作经业务后端（上 §7.1）。
- AiiDA 是科学事实源；业务库只存短编号/权限/审批/收藏/审计/展示配置（下 §2.1）。
- 凭据、transport 密钥、环境机密**永不返回前端**（下 §15）。

### 2.2 后端模块划分（`workbench/backend/app/`）

| 模块 | 职责 |
|---|---|
| `main.py` | FastAPI 应用工厂 `create_app()`，注册 `/healthz` `/readyz` 与 `/api/workbench/*` 路由 |
| `aiida_client.py` | 唯一封装 `load_profile()` 与 AiiDA 调用的边界层（QueryBuilder/submit/archive/Group/Computer/Code/comments） |
| `auth.py` | 认证、项目级授权（实验室→项目→对象三级继承）、当前用户上下文 |
| `shortid.py` | 短编号生成与解析（如 `EXP-20260627-023`、`DAT-20260627-101`） |
| `readmodels/` | 聚合读模型（业务 DB：项目/成员/短编号索引/判读/质量/审计/任务） |
| `forms.py` | 从 `ProcessSpec` 生成表单 UI schema；表单值→`ProcessBuilder` |
| `routers/` | 各资源 REST 端点（见 §8） |
| `tasks.py` | 长任务编排（导入/导出/dump/删除），返回 operation id，写任务中心 |
| `audit.py` | 所有改变状态/配置/权限的动作落审计 |

### 2.3 前端模块划分（`workbench/frontend/src/`）

| 目录 | 职责 |
|---|---|
| `pages/` | 每个页面一个组件（见 §6） |
| `components/` | 通用组件：对象引用卡、状态标签、provenance 因果链、@antv/g6 图、文件树、参数矩阵 |
| `api/` | axios 客户端 + 类型定义（与后端 Pydantic schema 对齐） |
| `form-renderer/` | 基于 schema 的动态表单（formily 风格：分组/折叠/单位/条件显示/校验） |
| `renderers/` | 数据类型专用预览器注册表（Structure/Bands/Array/Xy/Singlefile/Folder + 通用降级） |
| `store/` | 全局状态：当前用户/项目、通知、任务中心 |

---

## 3. 业务对象模型与命名体系

### 3.1 三层名称体系（上 §2.1）

每个业务对象同时具备三种标识，**普通页面只展示前两种**：

| 层级 | 例子 | 展示规则 |
|---|---|---|
| 名称 | "硅能带计算 / 第 3 轮" | 主列、卡片标题 |
| 短编号 | `EXP-20260627-023` | 沟通/搜索/打印；可复制 |
| 技术标识 | PK `1234` / UUID `a1b2…` | 仅"技术信息"折叠区 + 复制按钮 |

对象引用统一渲染：`图标 + 名称 + 类型 + 状态 + 短编号`；**禁止在表格主列显示长 UUID**。

### 3.2 短编号规则

| 业务对象 | 前缀 | 格式 | 示例 |
|---|---|---|---|
| 项目 | `PRJ` | `PRJ-YYYYMMDD-NNN` | `PRJ-20260627-001` |
| 实验方案 | `TPL` | `TPL-YYYYMMDD-NNN` | `TPL-20260627-007` |
| 实验批次 | `EXP` | `EXP-YYYYMMDD-NNN` | `EXP-20260627-023` |
| 实验运行 | `RUN`（=ProcessNode） | `RUN-YYYYMMDD-NNN` | `RUN-20260627-158` |
| 数据资产 | `DAT`（=Data Node） | `DAT-YYYYMMDD-NNN` | `DAT-20260627-101` |
| 数据集 | `GRP`（=Group） | `GRP-YYYYMMDD-NNN` | `GRP-20260627-003` |
| 资源 | `CMP`（Computer）/ `COD`（Code） | `CMP-NNN` / `COD-NNN` | `CMP-001` |

短编号存于业务 DB（短编号 ↔ AiiDA PK/UUID 索引）；可重建，非科学事实源。

### 3.3 业务对象 ↔ AiiDA 对象映射（上 §2 核心模型表）

| 业务对象 | AiiDA 实现 | 业务元数据存放 |
|---|---|---|
| 项目 | `Group`（type 标记为 project）+ extras 项目元数据 | extras + 业务 DB |
| 实验方案 | `WorkflowFactory`/`WorkChain` spec + UI schema | 业务 DB（template_metadata） |
| 实验批次 | 父 `WorkChainNode` + 批次 `Group` | 业务 DB + extras |
| 实验运行 | `ProcessNode`/`CalcJobNode`/`WorkChainNode` | extras（判读/质量）+ 业务 DB |
| 数据资产 | `Data` 子类 + repository | extras（质量/标签）+ 业务 DB |
| 计算方法 | `InstalledCode`/`PortableCode` + calculation entry point | 业务 DB（兼容关系） |
| 计算资源 | `Computer` + Transport + Scheduler | 业务 DB（连通性缓存） |
| 数据集 | typed `Group` | 业务 DB（负责人/用途/发布元数据） |
| 研究结论 | node extras + comments | extras + comments + 业务 DB（审计） |

---

## 4. 角色与权限模型（上 §3）

| 角色 | 默认主页 | MVP 权限 |
|---|---|---|
| 研究成员 | 我的工作台 | 建实验、运行、查看本项目数据、记录结论、导入数据 |
| 实验负责人 | 项目驾驶舱 | 审核方案、停止/重启运行、共享与归档、批准删除 |
| 数据管理员 | 数据资产 | 质量标注、元数据规范、导入导出、生命周期、发起删除 |
| 资源管理员 | 资源中心 | （MVP 只读）查看 Computer/Code/插件/健康 |
| 访客/评审 | 项目报告 | 只读查看被授权结果与追溯 |

权限三级继承：**实验室 → 项目 → 对象**。后端在每次读/写时强制项目级授权；禁止 UUID 越权（下 §15）。

**MVP 认证简化**：内置用户表 + 会话令牌（JWT 或服务端 session）。不引入外部 IdP。

---

## 5. 全局能力（跨页面）

### 5.1 顶部全局搜索（上 §4）

- 输入框支持受控筛选表达式，例如 `项目:硅能带 状态:失败 创建者:张老师 本周`。
- 搜索先解析为**确定性筛选条件**并在页面显示已解析条件（避免黑盒），再编译为受限 `QueryBuilder`。
- 结果按对象类型分组跳转。
- **[后续阶段]** 自然语言输入。

### 5.2 任务中心（下 §16）

- 所有长任务（导入、导出 archive、dump、删除、批量运行）返回 `operation_id`。
- 任务中心展示：进度、状态、日志摘要、结果、失败恢复方式。
- 实时更新走 SSE。

### 5.3 实时状态（上 §6.4 / §10）

- 批次监控、运行详情通过 SSE 推送状态；断线自动重连，**最终状态以 AiiDA storage 为准**。

### 5.4 文案 / 单位 / 时区（上 §10）

- 中英文文案、时区、科学单位、有效数字格式可配置；MVP 默认中文 + 用户本地时区。

---

## 6. 页面清单（MVP）——功能 / 字段 / 数据联动

> 每页给出：路由、角色、核心功能、关键字段、数据联动（读取/写入哪些对象与 API）。

### 6.1 登录页 `/login`

- **角色**：未认证
- **功能**：用户名/密码登录；选择/记住当前实验室与项目上下文（可选）。
- **字段**：用户名、密码、（可选）默认项目。
- **联动**：`POST /api/workbench/auth/login` → 返回用户与令牌；成功后跳转角色默认主页。

### 6.2 我的工作台 `/`（研究员）/ `/dashboard`

- **角色**：研究员、负责人
- **功能**（上 §6.1）：
  - 第一屏卡片：待我处理、正在运行、失败需处理、待判读结果。
  - 项目进展：本周实验数、有效结果率、资源使用、主要阻塞。
  - 快捷动作：从模板新建、导入数据、克隆最近实验。
- **字段**：每个卡片含 计数 + 跳转链接 +（异常时）面向人的提示。
- **联动**：`GET /api/workbench/workbench/summary`（聚合计数）；快捷动作跳转对应页。

### 6.3 项目列表 `/projects`

- **功能**：列出我有权限的项目；新建项目（负责人/管理员）。
- **字段（列）**：名称、短编号、负责人、成员数、实验数、近期活动、状态。
- **联动**：`GET /api/workbench/projects`；`POST /api/workbench/projects`。

### 6.4 项目驾驶舱 `/projects/:projectId`

- **角色**：项目成员/负责人
- **功能**（上 §6.2）：
  - 项目目标、里程碑、成员、近期活动。
  - 以"实验批次"而非 ProcessNode 列表呈现工作。
  - 结果看板按**研究判读状态**分栏（待判读/可用/存疑/排除）。
  - 项目数据集、已确认结论、可复现实验、共享记录。
- **字段**：项目元数据（目标/里程碑）、批次卡片、判读看板列、成员表、活动流。
- **联动**：`GET /api/workbench/projects/{id}`（含批次聚合、判读看板、成员、活动）。

### 6.5 方案库 `/templates`

- **功能**（上 §5.1.2 / §6.3）：列出可用方案模板（结构弛豫、能带计算、自定义插件流程…）；查看模板元数据（适用场景、预计成本、前置条件、示例）。
- **字段（卡片）**：业务名称、流程类型、版本、适用场景、预计成本、前置条件、插件来源、状态。
- **联动**：`GET /api/workbench/templates`（由 `Factory`/entry points 动态发现 + `template_metadata`）；点击"新建实验"跳转设计器并带模板上下文。

### 6.6 无代码实验设计器 `/experiments/new`（上 §6.3）

- **布局**：三栏——左：流程步骤；中：当前步骤配置；右：完整性与资源预估。
- **功能**：
  1. 选择方案模板（来自方案库）。
  2. 向导按 workflow `ProcessSpec` + 插件 `form_schema` 自动生成表单：必填优先、专业参数分组折叠。
  3. 输入用业务对象选择器，不要 UUID：数据用资产选择器、代码用"软件+版本"、资源用"队列+预计等待"。
  4. 参数支持单值/列表/范围；列表/范围自动生成**参数矩阵**，展示预计运行数与资源成本。
  5. 提交前预检：输入完整性、Code/Computer 可用性、插件兼容性、配额、重复/缓存提示（缓存命中为后续阶段，MVP 仅重复提示）、业务摘要。
  6. 用户确认摘要后提交；草稿自动保存；提交带**幂等键**。
- **字段（中栏表单，由 schema 驱动）**：输入数据资产引用、计算软件、计算资源、队列、各端口参数（含单位/分组/条件/校验）、备注。
- **字段（右栏）**：完整性检查清单、预计运行数、预计资源成本、已修改高级参数清单。
- **联动**：
  - `GET /api/workbench/templates/{id}/form-schema`（ProcessSpec→UI schema）。
  - `GET /api/workbench/data?selectable=true`（资产选择器）。
  - `GET /api/workbench/codes`、`GET /api/workbench/computers`（选择器 + 健康状态）。
  - `POST /api/workbench/experiments/preflight`（预检）。
  - `POST /api/workbench/experiments`（幂等键）→ 创建父 WorkChainNode + 批次 Group + 提交；返回批次 id，跳转批次监控。

### 6.7 批次监控 `/experiments/:batchId`（上 §6.4）

- **布局**：顶部状态漏斗；中间按阶段/状态分组；右侧异常与建议。
- **功能**：
  - 实时聚合（SSE）：排队、运行、成功、需关注、失败。
  - 按样本、参数、资源、状态、负责人筛选。
  - 批量操作：终止（二次确认，明确影响数量与权限）。
  - 失败聚合：按 exit status、日志指纹、输入特征归并。
- **字段（运行行）**：短编号、名称、状态（业务态+时间+下一步）、所在资源、已耗时、参数摘要。
- **字段（失败诊断卡）**：失败阶段、可能原因（exit code→人类文案）、影响对象、建议动作。
- **联动**：`GET /api/workbench/batches/{id}`；`GET /api/workbench/batches/{id}/runs`（游标分页）；`GET /api/workbench/batches/{id}/events`（SSE）；`POST /api/workbench/runs/{id}/control`（pause/kill）；`POST /api/workbench/runs/{id}/clone`（克隆重跑）。

### 6.8 运行详情 `/runs/:runId`（上 §5.2 / §6.4）

- **功能**：
  - 时间线为主，provenance 图为辅：当前步骤、已耗时、最近进展、所在资源、预计状态。
  - 失败先显示"面向人诊断卡"。
  - 可执行动作：终止、重新运行、克隆并修改（暂停/继续、检查点恢复为后续阶段）。
  - 技术详情折叠：日志、scheduler 输出、exit status。
- **字段**：状态时间线、诊断卡、输入摘要、输出结果引用、技术详情（折叠）。
- **联动**：`GET /api/workbench/runs/{id}`（含时间线、输入输出、诊断）；`POST /api/workbench/runs/{id}/control`；`POST /api/workbench/runs/{id}/clone`。

### 6.9 数据资产目录 `/data`（下 §3.1 / §7.1）

- **功能**：跨项目查找 Data 资产；多维度筛选；游标分页。
- **默认列**：名称、短编号、类型、项目、来源、质量、创建方式、创建时间、存储位置、可用性。
- **筛选维度**：Data 类型/插件、项目/Group/创建者/来源/时间、已注册可查询 attributes/extras 字段、上游过程类型/Code/Computer、是否被某项目/实验/数据集使用、本地/远程/归档 + 可访问性、内容 hash、质量状态。
- **联动**：`GET /api/workbench/data/catalog`（游标分页）；`POST /api/workbench/data/search`（受控 DSL→QueryBuilder）。

### 6.10 数据资产详情 `/data/:assetId`（下 §7.2 七页签）

固定七个页签：

1. **概览**：名称、类型、摘要、质量、来源、位置、关键属性。
2. **预览**：类型专用 renderer（Structure 3D / Bands 曲线 / Array 表格 / Xy 曲线 / Trajectory 帧 / Singlefile 安全预览 / Folder 树；无扩展走通用降级）。
3. **来源与影响**：可读因果链（上 §5.4）+ 完整 provenance 图（@antv/g6，折叠内部过程，CREATE/RETURN 分别解释为"生成"/"引用返回"）+ 使用位置 + 影响对象。
4. **文件**：repository/remote 文件树、manifest、预览、下载；危险格式不直接执行。
5. **版本与相似项**：同系列修订、相同 hash、缓存来源、差异（MVP：相同 hash + 同系列修订；缓存来源后续阶段）。
6. **讨论与治理**：comments、判读、标签、审批、审计。
7. **技术信息**：UUID、PK、node type、attributes、extras、source、hash。
- **联动**：`GET /api/workbench/data/{short_id}`；`/lineage`；`/repository`；`/similar`；comments/quality/audit 端点。

### 6.11 数据集与集合 `/datasets`（下 §8）

- **功能**：列出/创建数据集（typed Group）；查看成员；创建发布快照；批量加入实验。
- **字段（卡片）**：名称、短编号、类型（项目/批次/候选/发布/参考）、负责人、用途、成员数、质量门槛、审批状态、发布日期。
- **发布快照**（下 §8.2）：固定成员 UUID 清单 + 每节点 hash、选择条件、生成时间、创建人/批准人/许可/版本说明、生成 archive 后保存校验；后续增删须新建发布版本。
- **联动**：`GET/POST /api/workbench/datasets`；`POST /api/workbench/datasets/{id}/releases`。

### 6.12 导入中心 `/imports`（下 §6）

- **向导步骤**：选择来源（本地文件/目录/远程路径/archive/外部库）→ 类型识别（候选+置信度+依据，用户确认）→ 元数据与来源补充 → 内容预检 → 重复检测 → 权限确认 → 导入报告。
- **字段**：来源类型与路径/文件、识别候选类型、来源（数据库/URI/外部ID/作者/许可证/版本/引用/获取时间）、重复检测结果（完全相同/内容相同来源不同/名称相同内容不同/无法确定）。
- **联动**：`POST /api/workbench/imports`（启动，返回 operation_id）；任务中心跟踪；完成后跳转新资产详情。

### 6.13 结果对比 `/compare`（上 §5.3 / 下 §7.3）

- **功能**：选择多个兼容运行/结果并排对比；输入—结果并列视图；表格/曲线/结构对比；标注哪些是科学内容差异、哪些仅 extras/label 差异；从差异页选版本作新实验输入（不可"合并覆盖"已存储节点）。
- **字段**：选择器（多选兼容对象）、对比维度、差异标注、判读操作。
- **联动**：`POST /api/workbench/data/compare`；判读端点。

### 6.14 资源中心 `/resources`（上 §6.6，MVP 只读）

- **Computer 卡片**：业务名称、位置、调度器、连通性、队列、当前负载。
- **Code 卡片**：软件名称、版本、插件、适用资源、验证状态。
- **插件中心**：已安装 entry points、版本、兼容性、提供的流程/数据渲染能力。
- **联动**：`GET /api/workbench/computers`；`GET /api/workbench/codes`；`GET /api/workbench/plugins`。
- **[后续阶段]** 新建资源向导（Transport/Scheduler/Code 配置与测试）。

### 6.15 archive 导出向导 `/exports/archive`（下 §11.1 / 上 §11.8）

- **流程**：选择对象（最终结果/批次/发布数据集）→ test-run（展示节点数/Group/Computer/用户/comments/logs/repository 大小/图遍历范围）→ 选择策略（完整复现/结果共享/自定义-仅数据管理员）→ 执行 → 报告。
- **联动**：`POST /api/workbench/exports/archive/plan`（test-run）；`POST /api/workbench/exports/archive/execute`。

### 6.16 普通目录 Dump `/dumps`（下 §11.4）

- **功能**：process dump（按工作流层级导出输入/输出/元数据）、group dump（项目/发布数据集）；页面说明 dump ≠ 可恢复 archive。
- **联动**：`POST /api/workbench/dumps/plan`；`POST /api/workbench/dumps/execute`。
- **[后续阶段]** profile dump、增量 dump。

### 6.17 删除预演确认（流程/模态）（下 §12）

- **流程**：发起删除申请 → `delete_nodes(dry_run=True)` → 展示将直接删除对象、连带删除对象、会失去来源但保留的数据、按项目/类型/运行/大小汇总 → 用户确认 traversal 规则与最终数量 → 生成一次性确认令牌 → 正式删除（图变化则令牌失效重演）。
- **联动**：`POST /api/workbench/deletions/plan`；`POST /api/workbench/deletions/execute`（令牌）。

### 6.18 任务中心 `/tasks`（下 §16）

- **功能**：列出我的长任务；进度/状态/日志摘要/结果/失败恢复。
- **联动**：`GET /api/workbench/tasks`；`GET /api/workbench/tasks/{id}/events`（SSE）。

---

## 7. 状态机

### 7.1 运行业务状态（上 §8.2）

`草稿 → 等待资源 → 运行中 → 已完成`；分支：`需关注`、`已停止`。
- 映射 AiiDA process state：`created/waiting`→等待资源/运行中、`running`→运行中、`finished`→已完成、`excepted/killed`→需关注/已停止。
- 每个状态附带**时间 + 下一步动作**；颜色非唯一表达。

### 7.2 研究判读状态（上 §5.3）

`待判读 → 可用 / 存疑 / 排除`。"已完成"与"结果可用"分离，后者由判读决定。

### 7.3 数据质量状态（下 §13.2）

`未检查 / 自动检查通过 / 待人工确认 / 可用 / 存疑 / 排除`。
质量页必须区分五个独立维度：插件校验、自动质量规则、人工判读、provenance 完整性、可访问性——互不替代，不用单一"质量分"掩盖。

---

## 8. 后端 API 契约（REST，前缀 `/api/workbench`）

> 全部写接口使用幂等键（`Idempotency-Key` 头）；长任务返回 `{operation_id}`；所有改变状态/配置/权限的动作落审计。响应中**永不**包含凭据/密钥。

### 8.1 认证与项目
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/login` | 登录，返回用户+令牌 |
| GET | `/me` | 当前用户与权限上下文 |
| GET/POST | `/projects` | 项目列表/新建 |
| GET | `/projects/{id}` | 驾驶舱聚合（批次/看板/成员/活动） |

### 8.2 方案与实验
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/templates` | 方案库（Factory 发现 + template_metadata） |
| GET | `/templates/{id}/form-schema` | ProcessSpec→UI schema |
| POST | `/experiments/preflight` | 预检（完整性/可用性/兼容性/配额/重复） |
| POST | `/experiments` | 创建并提交（幂等键）→ 返回 batch id |
| GET | `/batches/{id}` | 批次聚合 |
| GET | `/batches/{id}/runs` | 批次内运行（游标分页） |
| GET | `/batches/{id}/events` | SSE 实时状态 |
| GET | `/runs/{id}` | 运行详情（时间线/输入输出/诊断） |
| POST | `/runs/{id}/control` | pause/kill |
| POST | `/runs/{id}/clone` | 克隆重跑 |

### 8.3 数据
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/data/catalog` | 资产目录（游标分页） |
| POST | `/data/search` | 受控 DSL→QueryBuilder |
| GET | `/data-types` | Data entry points + UI 能力 |
| GET | `/data/{short_id}` | 聚合详情 |
| GET | `/data/{short_id}/lineage` | 折叠/展开来源与影响 |
| GET | `/data/{short_id}/repository` | 文件树+manifest |
| GET | `/data/{short_id}/similar` | 同 hash/同系列/可比较 |
| POST | `/data/{short_id}/revisions` | 创建未存储修订草稿 |
| POST | `/data/compare` | 多对象比较 |
| GET/POST | `/data/{short_id}/comments` | comments（AiiDA 原生） |
| PUT | `/data/{short_id}/quality` | 质量状态（extras + 审计） |

### 8.4 数据集
| 方法 | 路径 | 说明 |
|---|---|---|
| GET/POST | `/datasets` | Group + 业务元数据 |
| POST | `/datasets/{id}/releases` | 发布快照 |

### 8.5 导入 / 导出 / dump / 删除
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/imports` | 启动导入（operation_id） |
| POST | `/exports/archive/plan` | archive test-run |
| POST | `/exports/archive/execute` | archive 执行 |
| POST | `/dumps/plan` | dump 预演 |
| POST | `/dumps/execute` | dump 执行 |
| POST | `/deletions/plan` | delete_nodes dry-run |
| POST | `/deletions/execute` | 令牌确认删除 |

### 8.6 资源（只读）
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/computers` | Computer 列表 + 连通性/负载 |
| GET | `/codes` | Code 列表 + 验证状态 |
| GET | `/plugins` | entry points + 能力 |

### 8.7 任务中心
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/tasks` | 我的长任务 |
| GET | `/tasks/{id}/events` | SSE 进度 |

---

## 9. 数据联动矩阵（关键流）

### 9.1 创建并运行实验（上 §5.1）

```
方案库 → 选模板 → 设计器(form-schema) → 选数据资产/Code/Computer
  → 参数矩阵 → 预检 → 提交(幂等) → 业务后端构造 ProcessBuilder + submit
  → 父 WorkChainNode + 批次 Group → 批次监控(SSE)
```
联动对象：模板、数据资产、Code、Computer、运行、批次 Group。

### 9.2 监控与异常处置（上 §5.2）

```
批次监控 → 失败诊断卡(exit code→人类文案) → 技术详情(折叠)
  → 终止/克隆 → 克隆保留两次运行关系
```

### 9.3 结果判读与对比（上 §5.3 / §5.4）

```
运行成功 → 结果页(专用预览+指标卡) → 判读(可用/存疑/排除)
  → 多运行对比 → 选中形成数据集/Group → 作下一实验输入
```

### 9.4 数据进入与追溯（下 §6 + 上 §5.4）

```
导入向导 → 类型识别确认 → 来源补充 → 重复检测 → 入库
  → 详情七页签 → 来源因果链 → provenance 图
```

### 9.5 归档与删除（下 §11 / §12）

```
选结果/批次/数据集 → archive test-run → 执行 → 报告
删除申请 → delete_nodes dry-run → 影响汇总 → 令牌确认 → 执行
```

---

## 10. AiiDA 能力覆盖映射（对照上 §7）

| AiiDA 能力 | MVP 入口 | 实现 |
|---|---|---|
| `orm.Node`/`Data`/`ProcessNode` | 数据资产、运行详情 | 详情/筛选/状态/attributes·extras |
| Links / provenance DAG | 来源因果链、影响、克隆关系 | incoming/outgoing + QueryBuilder |
| `Group` | 项目、批次、数据集、发布快照 | typed Group + 业务元数据 |
| `QueryBuilder` | 全局搜索、筛选、血缘 | 业务 DSL→安全 QueryBuilder |
| `ProcessSpec`/`ProcessBuilder` | 无代码设计器 | spec→UI schema，表单→builder |
| `run`/`submit` | 运行实验 | 统一提交服务 |
| `CalcJob`/`WorkChain`/functions | 实验运行与流程 | 模板+执行节点 |
| process control | 监控处置 | 状态/终止/重试/克隆（暂停·恢复后续） |
| daemon / broker | 系统健康 | 管理端健康（资源页只读） |
| `Computer`/`Transport` | 资源中心（只读） | 列表+连通性+负载（配置后续） |
| `Scheduler` | 队列选择 | 队列参数+调度状态（深度后续） |
| `Code` | 计算方法 | 软件版本+资源兼容 |
| Factory / entry points | 方案库、插件中心、数据类型 | 动态发现 |
| Parser / exit codes | 结果与诊断 | 结构化输出+质量指标+人类化错误 |
| repository | 数据文件 | 浏览/预览/下载/manifest |
| archive export | 导出/共享 | provenance 子图归档+校验（导入后续） |
| profile / storage | 管理端 | 数据源状态（不暴露普通用户） |
| delete_nodes | 删除预演 | dry-run+令牌确认 |

---

## 11. 非功能要求（上 §10 / 下 §15）

- provenance 查询默认限制深度与节点数；大图服务端聚合 + 增量展开。
- 列表游标分页；批次统计由聚合接口返回。
- 所有改变运行状态/资源配置/权限的动作写审计。
- 表单草稿自动保存；提交幂等键。
- 实时状态断线自动恢复，最终状态以 AiiDA storage 为准。
- 文件预览隔离；凭据/密钥/机密永不返回前端。
- 中英文/时区/单位/有效数字可配置。
- 项目权限覆盖列表、图谱、文件、导出、后台任务；无 UUID 越权入口。

---

## 12. 插件化前端契约（上 §9 / 下 §5）

业务层定义可选扩展（无扩展走通用降级）：

- `form_schema`：输入字段、分组、单位、帮助文本、条件显示、校验。
- `result_schema`：关键输出、单位、推荐图表、对比维度。
- `data_renderer`：Structure/Bands/Trajectory/Array/Singlefile 预览器。
- `diagnostic_rules`：exit code → 原因/建议/可重试性。
- `template_metadata`：业务名称、适用场景、预计成本、前置条件、示例。

---

## 13. MVP 验收场景（上 §12 金丝雀流程）

> "结构弛豫 → 能带计算"金丝雀流程，**完成全部 7 步才算 MVP 通过**（对应 E2E）：

1. 研究成员在项目选模板，上传/选择结构，无代码完成参数填写。
2. 创建 3 组参数扫描，预检后提交到指定 Computer/Code。
3. 批次页实时显示排队/运行/完成；一项失败被解释为可行动原因。
4. 克隆失败项、只改一个参数重跑，系统保留两次运行关系。
5. 并排比较成功结果，两项标"可用"、一项标"排除"。
6. 从任一能带结果看到完整输入、流程、软件版本、计算资源、上游结构。
7. 将可用结果加入项目数据集并导出 archive，另一成员可据此发起复现。

**数据管理阶段一验收闭环**（下 §17）：
> 导入结构文件 → 自动识别并确认类型 → 补充来源 → 检测重复 → 加入项目数据集 → 用作实验输入 → 查看派生结果 → 比较 → 发布集合 → 导出 archive 和普通目录 → 删除前看到完整影响。

---

## 14. 设计文档 → PRD 覆盖对照表

### 14.1 上篇（FRONTEND_PRODUCT_DESIGN.md）

| 设计章节 | PRD 落点 | 覆盖 |
|---|---|---|
| §1 产品定位 | §1.1 / §2 | ✅ |
| §2 核心产品模型 | §3.3 | ✅ |
| §2.1 三层名称 | §3.1 | ✅ |
| §3 角色权限 | §4 | ✅ |
| §4 信息架构/搜索 | §5.1 / §6 导航 | ✅ |
| §5.1 创建运行 | §6.6 / §9.1 | ✅ |
| §5.2 监控处置 | §6.7 / §6.8 / §9.2 | ✅ |
| §5.3 结果判读对比 | §6.13 / §9.3 | ✅ |
| §5.4 追溯复现 | §6.10(页签3) / §9.4 | ✅（复现环境体检后续） |
| §6.1 工作台 | §6.2 | ✅ |
| §6.2 项目驾驶舱 | §6.4 | ✅ |
| §6.3 无代码设计器 | §6.6 | ✅ |
| §6.4 批次监控 | §6.7 | ✅ |
| §6.5 数据资产详情 | §6.10 | ✅ |
| §6.6 资源中心 | §6.14 | ✅（配置后续） |
| §7 能力覆盖矩阵 | §10 | ✅ |
| §7.1 REST 边界/业务后端 | §2.2 | ✅ |
| §8 易用性（文案/状态/渐进披露） | §0 / §7 / 全局 | ✅ |
| §9 插件化契约 | §12 | ✅ |
| §10 非功能 | §11 | ✅ |
| §11 MVP | §1.1 / §6 | ✅ |
| §12 验收场景 | §13 步骤 1–7 | ✅ |

### 14.2 下篇（FRONTEND_PRODUCT_DESIGN_STEP2.md，阶段一）

| 设计章节 | PRD 落点 | 覆盖 |
|---|---|---|
| §2 原则（事实源/不可变/关系分离） | §2 / §3 / §11 | ✅ |
| §3 信息架构（数据首页/二级入口） | §6.9 / §6.11 / §6.12 | ✅ |
| §4 能力映射 | §10 | ✅ |
| §5 类型中心/通用降级 | §6.10(页签2) / §12 | ✅ |
| §6 数据进入/导入 | §6.12 | ✅ |
| §7 资产目录与详情/比较 | §6.9 / §6.10 / §6.13 | ✅ |
| §8 数据集/发布快照 | §6.11 | ✅ |
| §9 缓存复用 | §1.2（后续阶段） | ⏭ |
| §10 repository/远程/生命周期 | §6.10(页签4)（远程后续） | ◐ |
| §11 交换/归档/dump | §6.15 / §6.16 | ✅（导入后续） |
| §12 安全删除 | §6.17 | ✅ |
| §13 元数据/质量/治理 | §7.3 / §6.10(页签6) | ✅ |
| §14 搜索/保存查询 | §5.1（保存查询后续） | ◐ |
| §15 权限边界 | §4 / §11 | ✅ |
| §16 业务后端接口分层 | §8 | ✅ |
| §17 阶段一闭环 | §13 数据闭环 | ✅ |
| §18 总体验收 | §13 | ✅ |

> ✅ 覆盖 ◐ 部分覆盖（其余标注后续阶段）⏭ 整体后续阶段。所有阶段一要求均 ✅。

---

## 15. 实现优先级（驱动 TDD 顺序）

1. **底座**：认证、短编号、aiida_client 边界层、健康检查。
2. **资源只读**：computers/codes/plugins（为实验提交依赖）。
3. **方案库 + form-schema 生成**（设计器依赖）。
4. **数据进入**：导入向导 + 类型识别 + 重复检测（实验需要输入数据）。
5. **数据资产目录 + 详情七页签**。
6. **无代码设计器 + 预检 + 提交**。
7. **批次监控 + 运行详情 + 控制 + 克隆**（SSE）。
8. **结果对比 + 判读 + 数据集**。
9. **archive 导出 + dump + 删除预演**。
10. **E2E 金丝雀流程串联**。
