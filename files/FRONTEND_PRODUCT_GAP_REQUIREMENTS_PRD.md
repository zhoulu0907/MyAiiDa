# AiiDA 实验室科研工作台——差距整改 PRD

> 版本：v1.0  
> 日期：2026-06-27  
> 需求基线：[`FRONTEND_PRODUCT_GAP_REQUIREMENTS.md`](./FRONTEND_PRODUCT_GAP_REQUIREMENTS.md)  
> 原产品 PRD：[`FRONTEND_PRODUCT_PRD.md`](./FRONTEND_PRODUCT_PRD.md)（保持不变）  
> 测试契约：[`FRONTEND_PRODUCT_GAP_REQUIREMENTS_TEST_CASE.md`](./FRONTEND_PRODUCT_GAP_REQUIREMENTS_TEST_CASE.md)  
> 实现范围：`workbench/`；不使用独立 `provenance/` 子系统

## 1. 产品目标与发布范围

本 PRD 将 GAP 需求转换为页面、业务流程、API 和工程交付要求。目标是把当前“功能原型”升级为可供实验室团队实际使用的 AiiDA 科研工作台。

本次发布分为三个门槛：

| 发布层级 | 范围 | 结论 |
|---|---|---|
| Gate A | GAP-P0-001～010 | 内部安全试用前必须全部通过 |
| Gate B | GAP-P1-001～019 | MVP 正式验收前必须全部通过 |
| Gate C | GAP-P2-001～005 | 稳定发布前完成；不得新增技术债 |

## 2. 统一架构约束

### 2.1 科学事实源

- AiiDA storage 是 Data、Process、links、attributes、repository 和运行状态的事实源。
- 业务数据库仅保存账号、项目权限、短编号、审计、草稿、幂等、审批和任务状态。
- 前端不得直接访问 AiiDA、数据库、repository 物理目录或远程凭据。

### 2.2 统一授权链

每次请求按以下顺序处理：

> 身份认证 → 解析业务短编号 → 确定对象所属项目 → 校验动作权限 → 调用 AiiDA → 写业务审计 → 返回白名单响应

列表、搜索、图谱、文件、导出和后台任务不得绕过此链路。

### 2.3 统一长任务模型

实验提交、导入、archive、dump、批量控制和删除均返回 `operation_id`。任务中心统一展示：

- 类型、发起人、项目、目标对象；
- queued/running/success/failed/cancelled；
- 进度、阶段、日志摘要；
- 结果对象或下载地址；
- 失败原因与重试方式。

## 3. 部署与运行 PRD

### 3.1 本地及测试启动（GAP-P0-001、002）

提供以下项目命令，命令名称可按仓库惯例调整，但行为必须一致：

| 命令 | 行为 |
|---|---|
| `uv run ... workbench dev` | 启动隔离可开发的后端与 5174 前端 |
| `uv run ... workbench check` | 检查 profile、业务库、端口和前后端连通性 |
| `npm run e2e` | 启动隔离 E2E profile，执行全部金丝雀测试并清理 |

配置要求：

- 开发代理明确使用 `127.0.0.1` 或与监听地址匹配的地址族。
- API 基地址、CORS、profile、业务库、broker 由环境配置注入。
- E2E 不允许静默复用未知的 8000 服务。
- `/healthz` 表示进程存活；`/readyz` 只有在 AiiDA profile、storage 和业务库均可用时返回 2xx。

前端新增“后端不可用”全局状态，包含重试按钮和诊断时间，不展示内部异常堆栈。

## 4. 实验设计与提交 PRD

### 4.1 ProcessSpec 表单（GAP-P0-003、004；GAP-P1-001～004）

页面仍使用三栏设计器：

- 左栏：模板版本和流程步骤；
- 中栏：由 ProcessSpec 和插件 UI schema 生成的输入表单；
- 右栏：完整性、参数矩阵、资源、重复计算和成本预检。

表单能力：

1. 支持必填、默认值、类型、namespace、动态 namespace、枚举、单位、帮助和条件字段。
2. Data 选择器按端口 valid type、项目权限和可访问状态过滤。
3. Code 选择器显示软件、版本、插件和验证状态。
4. Computer 选择器显示业务名称、队列、连通性和预计等待。
5. 资源参数使用结构化字段，不让用户编辑裸 scheduler JSON。
6. 高级参数默认折叠，并汇总所有修改项。
7. 草稿保存 schema 快照、插件版本和模板版本。

### 4.2 参数扫描

参数支持：单值、列表、起止步长、离散集合。右栏展示：

- 笛卡尔积总数；
- 组合预览；
- 排除组合；
- 单项与总资源成本；
- 超过项目阈值的警告或审批要求。

### 4.3 预检

`POST /experiments/preflight` 返回：

```json
{
  "can_submit": true,
  "checks": [
    {"code": "INPUT_TYPE", "status": "pass", "message": "输入类型兼容"}
  ],
  "matrix": [],
  "estimated_runs": 3,
  "estimated_cost": {},
  "equivalent_runs": [],
  "submission_summary": {}
}
```

检查项至少包括输入、Code、Computer、transport、scheduler、插件版本、资源、配额和重复计算。失败阻止提交，警告要求确认。

### 4.4 真实提交

`POST /experiments` 必须：

1. 重新执行关键预检，避免预检后状态变化；
2. 使用 ProcessSpec 构造 ProcessBuilder；
3. 将 Data、Code、Computer、metadata.options 和参数放入 builder；
4. 调用 `aiida.engine.submit`；
5. 创建批次 Group/父流程及短编号；
6. 写入项目关系和审计；
7. 返回 `operation_id`、批次短编号和运行短编号。

幂等键持久化，作用域包含用户和接口。相同 key 不同请求体返回 409。

## 5. 批次监控与运行控制 PRD

### 5.1 批次监控（GAP-P1-005、006）

页面布局：

- 顶部：等待资源、运行中、已完成、需关注、已停止漏斗；
- 中部：可筛选运行表格和阶段分组；
- 右侧：失败聚类、资源异常和建议动作。

筛选支持样本、参数、Code、Computer、队列、状态和负责人。失败按 exit status、日志指纹和输入特征归并。

实时接口：`GET /batches/{id}/events`。事件具备 event ID、对象 ID、时间和状态；前端断线后携带 last event ID 重连并重新读取 storage 快照。

### 5.2 运行详情（GAP-P1-007）

必须展示：

- 提交、排队、启动、关键步骤、结束时间；
- 实际 Process 状态、耗时和最近进展；
- Code、Computer、队列、scheduler job ID 和资源；
- 输入输出业务引用；
- 失败阶段、证据、可能原因、影响和建议；
- 折叠的日志、scheduler 输出、exit status 和原始错误。

### 5.3 运行控制（GAP-P0-005）

`POST /runs/{id}/control` 接受 `kill/pause/play`，但仅对当前状态和流程支持的动作开放。后端调用真实 AiiDA process control，并将最终确认结果写入审计。

批量控制接口返回每个运行的独立结果；前端确认框显示影响数量和状态。

## 6. 权限与安全 PRD

### 6.1 对象授权（GAP-P0-006）

业务后端提供统一 `authorize_object(user, object, action)` 服务。动作至少包括：

- read、search、download；
- submit、judge、comment；
- control、export、dump；
- delete_plan、delete_execute；
- manage_members、manage_resources。

短编号索引必须记录 `project_id`；没有项目归属的共享参考数据使用显式共享策略，不能默认全员可见。

### 6.2 文件下载（GAP-P0-007、008）

新增：

- `GET /data/{id}/repository`：授权后的虚拟文件树；
- `POST /data/{id}/downloads`：创建短时下载令牌；
- `GET /downloads/{token}`：流式下载并再次校验令牌。

响应不包含本机路径。危险文件使用附件下载；白名单文本/图片可在隔离预览环境展示。

### 6.3 Archive/Dump 下载

导出任务完成后返回 download ID。下载地址与用户、项目、对象和过期时间绑定，不返回服务器临时路径。

## 7. 数据详情与 provenance PRD

### 7.1 七页签（GAP-P0-008～010）

| 页签 | 必须功能 |
|---|---|
| 概览 | 名称、短编号、类型、质量、判读、来源、项目、创建信息 |
| 预览 | 类型专用 renderer；无插件时通用降级 |
| 来源与影响 | 因果链、交互图、上下游和链接类型 |
| 文件 | repository 文件树、manifest、预览和下载 |
| 版本与相似项 | same hash、series、cache source、同名不同内容 |
| 讨论与治理 | comments、判读、质量、历史和审计摘要 |
| 技术信息 | UUID/PK、node type、attributes、extras、source、hash |

### 7.2 Provenance 图（GAP-P0-009）

接口支持 `direction`、`depth`、`max_nodes`、`collapse_workflows`。节点返回名称、短编号、类型和状态；边返回 AiiDA LinkType 和用户文案。

图中必须区分：

| LinkType | 用户文案 |
|---|---|
| INPUT_CALC / INPUT_WORK | 使用 |
| CREATE | 生成 |
| RETURN | 引用返回 |
| CALL_CALC / CALL_WORK | 调用 |

### 7.3 修订与相似项（GAP-P0-010）

相似项接口按 `same_hash`、`series`、`cache_source`、`same_name` 分组。修订流程创建新 Data，不修改已存储 attributes/repository。科学派生通过可追溯转换过程生成。

## 8. 判读、比较与复现 PRD

### 8.1 判读（GAP-P1-008）

判读记录包括状态、结论、标签、备注、附件、人员和时间。每次变更形成历史记录。批量判读返回逐项成功/失败。

### 8.2 比较（GAP-P1-009）

比较器注册表支持 Structure、Bands、Array/Xy、Trajectory、Singlefile/Folder 和通用数据。页面明确区分科学内容、文件和业务元数据差异。

### 8.3 复现（GAP-P1-010）

新增 `POST /runs/{id}/reproduce/preflight`，检查输入、插件、Code、Computer、队列和环境差异。用户选择严格复现或迁移复现，再提交新运行；差异进入新运行 metadata 和审计。

## 9. 工作台与项目 PRD

### 9.1 工作台（GAP-P1-011）

增加本周实验、有效结果率、资源使用、主要阻塞和快捷动作。统计卡可跳转到已过滤列表。

### 9.2 项目驾驶舱（GAP-P1-012）

项目页以实验批次为主要工作单元，包含目标、里程碑、成员、批次、判读看板、数据集、结论、可复现实验和共享记录。

### 9.3 全局搜索（GAP-P1-013）

顶部搜索解析受控 DSL，展示解析后的项目、类型、状态、人员、时间及 provenance 条件。结果在后端 QueryBuilder 阶段完成权限过滤。

### 9.4 任务中心（GAP-P1-014）

主导航增加任务中心。展示全部长任务，支持 SSE、刷新恢复、失败重试和下载结果。数据短编号不得兼任 operation ID。

## 10. Archive 与 Dump PRD

### 10.1 Archive 预演（GAP-P1-015）

`POST /exports/archive/plan` 调用真实 AiiDA archive test-run，并返回完整遍历统计、预计大小、敏感项和许可检查。支持完整复现、结果共享、管理员自定义策略。

### 10.2 Archive 执行（GAP-P1-016）

执行生成标准 `.aiida` 文件和可选人类清单，计算真实 SHA-256，注册下载任务并写审计。下载后可验证 archive 信息和 hash。

### 10.3 Dump（GAP-P1-017）

使用当前 aiida-core 的 process/group/profile dump 能力，保留目录层级、输入输出、元数据和 tracking log。若使用兼容降级，UI 与报告明确缺失能力。

## 11. 测试与质量 PRD

### 11.1 测试追踪（GAP-P1-018、019）

- `FRONTEND_PRODUCT_TEST_CASES.md` 原 87 条与本文件新增 GAP 用例分别建立映射。
- CI 输出 TC ID、测试位置、状态和证据。
- 7 条金丝雀流程主要步骤通过 UI 操作，不用 API 代替被验收交互。
- 失败保留截图、trace、网络响应和后端日志。

### 11.2 AiiDA API 与警告（GAP-P2-001、002）

- 替换将在 AiiDA 3 移除的旧 attributes/extras/links/caching API。
- 修复 pytest asyncio 配置、SQLAlchemy session warning 和 jsdom API 警告。
- 固定受支持的 Node、npm、Python 和依赖版本。

### 11.3 性能、幂等与 readiness（GAP-P2-003～005）

- 路由懒加载，列表服务端游标分页，大图增量加载。
- 幂等、删除计划、长任务状态持久化并支持多实例。
- readiness 依赖失败时返回非 2xx，响应不泄露内部机密。

## 12. API 增补与调整

| 方法 | 路径 | 需求 |
|---|---|---|
| GET | `/runtime/status` | 前后端连接及依赖摘要 |
| POST | `/experiments/preflight` | 完整预检与成本 |
| POST | `/experiments` | ProcessBuilder + submit |
| GET | `/batches/{id}/events` | 可恢复 SSE |
| POST | `/runs/{id}/control` | 真实 kill/pause/play |
| POST | `/runs/bulk-control` | 批量运行控制 |
| POST | `/runs/{id}/reproduce/preflight` | 复现环境体检 |
| POST | `/runs/{id}/reproduce` | 严格/迁移复现 |
| POST | `/search` | 受控全局 DSL |
| GET | `/data/{id}/lineage` | 可展开 provenance 图 |
| GET | `/data/{id}/repository` | 文件树与 manifest |
| POST | `/data/{id}/downloads` | 创建文件下载令牌 |
| GET | `/data/{id}/similar` | 分类相似项 |
| GET/POST | `/data/{id}/judgements` | 判读历史/新增记录 |
| POST | `/data/compare` | 类型感知比较 |
| POST | `/exports/archive/plan` | 真实 archive test-run |
| POST | `/exports/archive/execute` | 长任务导出 |
| GET | `/tasks` | 任务中心 |
| GET | `/tasks/{id}/events` | 任务 SSE |
| GET | `/downloads/{token}` | 授权下载 |

## 13. GAP 需求追踪矩阵

| GAP | PRD 章节 | 主要验收 |
|---|---|---|
| GAP-P0-001 | §3.1 | 前后端稳定连接 |
| GAP-P0-002 | §3.1 | 隔离启动与清理 |
| GAP-P0-003 | §4.4 | ProcessBuilder + submit |
| GAP-P0-004 | §4.1、§4.3 | Code/Computer/队列 |
| GAP-P0-005 | §5.3 | 真实运行控制 |
| GAP-P0-006 | §6.1 | 全对象项目授权 |
| GAP-P0-007 | §6.2～6.3 | 授权下载且不暴露路径 |
| GAP-P0-008 | §6.2、§7.1 | Repository 文件页 |
| GAP-P0-009 | §7.2 | 完整 provenance 图 |
| GAP-P0-010 | §7.3 | 不可变修订与相似项 |
| GAP-P1-001 | §4.1 | ProcessSpec 完整表单 |
| GAP-P1-002 | §4.2 | 参数矩阵与排除 |
| GAP-P1-003 | §4.1 | 草稿和模板版本 |
| GAP-P1-004 | §4.3 | 完整预检 |
| GAP-P1-005 | §5.1 | 可恢复 SSE |
| GAP-P1-006 | §5.1 | 筛选、归并、批量操作 |
| GAP-P1-007 | §5.2 | 真实运行详情 |
| GAP-P1-008 | §8.1 | 判读记录与历史 |
| GAP-P1-009 | §8.2 | 类型感知比较 |
| GAP-P1-010 | §8.3 | 复现环境体检 |
| GAP-P1-011 | §9.1 | 工作台决策信息 |
| GAP-P1-012 | §9.2 | 批次中心项目驾驶舱 |
| GAP-P1-013 | §9.3 | 受控全局搜索 |
| GAP-P1-014 | §9.4 | 持久化任务中心 |
| GAP-P1-015 | §10.1 | 真实 Archive test-run |
| GAP-P1-016 | §10.2 | SHA-256 与下载交付 |
| GAP-P1-017 | §10.3 | AiiDA Dump |
| GAP-P1-018 | §11.1 | 全测试 ID 追踪 |
| GAP-P1-019 | §11.1 | 七步 UI 金丝雀 |
| GAP-P2-001 | §11.2 | AiiDA 当前公共 API |
| GAP-P2-002 | §11.2 | 测试警告清理 |
| GAP-P2-003 | §11.3 | 分页与增量加载 |
| GAP-P2-004 | §11.3 | 持久化幂等与多实例 |
| GAP-P2-005 | §3.1、§11.3 | 正确 readiness 语义 |

## 14. 完成与验收

发布前执行：

1. 后端测试；
2. 前端组件测试与生产构建；
3. GAP Given–When–Then 全量测试；
4. 原产品 7 条金丝雀 E2E；
5. 跨项目权限专项测试；
6. 真实 daemon/Computer/Code 集成测试；
7. Archive 导出、校验、下载和复现抽查。

只有 Gate A 与 Gate B 全部通过，才能将 workbench 判定为满足 `FRONTEND_PRODUCT_DESIGN.md` 的 MVP。
