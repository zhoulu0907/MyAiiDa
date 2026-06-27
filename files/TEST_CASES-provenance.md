# 科研流程追溯 Provenance 服务 — 测试用例（Given-When-Then）

> 版本：v1.0 ｜ 日期：2026-06-26 ｜ 依据：`files/Provenance.md` + `files/PRD.md`
> 格式：每条用例严格采用 **Given / When / Then**。覆盖一期 MVP 全部功能点与验收标准。

---

## 0. 测试策略

**金字塔模型：**
- **单元测试（Unit）**：服务层纯逻辑（事件解析、哈希、质量规则、边生成规则）。最快、最多。
- **集成测试（Integration）**：API → 服务 → PostgreSQL（真实 DB，docker-compose 起 PG）。覆盖幂等、CRUD、查询、图谱组装。
- **E2E（端到端）**：完整业务场景（事件接入 → 图谱 → 追溯 → 复现包），含前端 Playwright（阶段4）。

**技术栈：** 后端 pytest + pytest-asyncio + httpx（ASGI Transport）；前端 Vitest（组件）+ Playwright（E2E）。

**DB 策略：** 集成测试用独立 schema/库，每用例事务回滚或 fixture 重建；不依赖外部对象存储/时序库（用 mock/stub）。

---

## 1. 编号规则与优先级

| 前缀 | 模块 | 示例 |
|------|------|------|
| `TC-EVT` | 事件接入 | TC-EVT-001 |
| `TC-MDL` | 数据模型 / CRUD | TC-MDL-001 |
| `TC-GRP` | 图谱生成规则 | TC-GRP-001 |
| `TC-QRY` | 追溯查询 | TC-QRY-001 |
| `TC-REP` | 复现包 | TC-REP-001 |
| `TC-PAR` | 参数集 / 配置快照 | TC-PAR-001 |
| `TC-AUT` | 权限 / 审计 | TC-AUT-001 |
| `TC-QLT` | 数据质量 / 可信度 | TC-QLT-001 |
| `TC-UI` | 前端页面 | TC-UI-001 |
| `TC-E2E` | 端到端关键场景 | TC-E2E-001 |

**优先级：** `P0`（必须通过，核心）/ `P1`（重要）/ `P2`（增强）。

**字段约定：** 每条含「需求来源」「优先级」「类型」「Given/When/Then」。

---

## 2. 用例覆盖汇总（与 PRD §11 验收矩阵对齐）

| PRD 覆盖项 | 用例前缀 | 数量 | 关键 P0 |
|-----------|---------|------|---------|
| §7.2 事件接入幂等/批量/异步/重放 | TC-EVT | 12 | 001/002/006/009 |
| §7.3 数据产物注册/删除 | TC-MDL | 9 | 001/007 |
| §7.6 图谱生成12规则 | TC-GRP | 12 | 全部 |
| §7.8/7.9 上下游追溯/实验/状态影响 | TC-QRY | 10 | 001/003/005/007 |
| §7.10 复现包 | TC-REP | 5 | 001 |
| §7.4 参数/配置 hash/对比 | TC-PAR | 6 | 001/002 |
| §10 权限审计 | TC-AUT | 7 | 001/005 |
| §11 质量可信度 | TC-QLT | 6 | 001/003 |
| §9 前端5页面 | TC-UI | 12 | 001/004/007 |
| §20 + §7.x E2E | TC-E2E | 9 | 001–006 |

---

## 3. 事件接入（TC-EVT）

### TC-EVT-001 单条事件接入并落库（P0 / 集成）
- **需求来源**：§7.2 验收①⑤、§13.1
- **Given** 数据库为空，PG/服务已启动
- **When** 以唯一 `event_id` POST `/api/provenance/events` 一条 `NODE_FINISHED` 事件
- **Then** 返回 `200`，`status=accepted`，`processing_status=processed`；RawEvent 表存在该 `event_id` 且 `raw_payload` 为完整原始报文；对应 ExecutionNode 与 DataArtifact 已创建。

### TC-EVT-002 幂等：重复 event_id 不重复生成（P0 / 集成）
- **需求来源**：§7.2 验收①②
- **Given** `event_id=evt_dup` 已成功处理一次
- **When** 以**相同** `event_id` 再次提交
- **Then** 返回 `200` 且 `duplicated=true`；ExecutionNode/Artifact/Edge 计数不变（无重复节点或边）。

### TC-EVT-003 批量事件接入（P1 / 集成）
- **需求来源**：§7.2、§15.1
- **Given** 一批含 5 条不同 `event_id` 的事件（数组）
- **When** POST `/events`（数组体）
- **Then** 返回每条结果；5 条全部 `processed`。

### TC-EVT-004 批量中部分失败隔离（P1 / 集成）
- **需求来源**：§13.2
- **Given** 批量含 1 条非法 payload + 2 条合法
- **When** 提交
- **Then** 合合法 2 条 `processed`；非法 1 条 `failed` 且 `error` 非空、保留原始报文；不影响其他。

### TC-EVT-005 缺失字段校验（P1 / 集成）
- **需求来源**：§4.1
- **Given** 事件体缺 `event_type` 或 `event_id`
- **When** 提交
- **Then** 返回 `422`，不落 RawEvent。

### TC-EVT-006 NODE_FINISHED 自动生成 USED/GENERATED/DERIVED_FROM 边（P0 / 集成）
- **需求来源**：§7.2 验收③、§6.3
- **Given** 节点 `node_001` 的 NODE_STARTED 已存在，输入 `raw_001` 已注册
- **When** 提交 NODE_FINISHED（payload.inputs=[raw_001]，outputs=[processed_001]，derived_from=raw_001）
- **Then** 生成边：`node_001 USED raw_001`、`node_001 GENERATED processed_001`、`processed_001 DERIVED_FROM raw_001`；processed_001.created_by_node_id=node_001。

### TC-EVT-007 缺失上游创建 placeholder（P1 / 集成）
- **需求来源**：§13.2、§6.4
- **Given** inputs 引用不存在的 `raw_999`
- **When** NODE_FINISHED
- **Then** 自动创建 placeholder DataArtifact（`quality_status=incomplete`，`metadata.placeholder=true`）；建 USED 边；后续注册 `raw_999` 时自动补全。

### TC-EVT-008 TASK/PHASE/NODE 联动建 CONTAINS 链（P0 / 集成）
- **需求来源**：§7.6 规则1–3
- **Given** 空 DB
- **When** 依次提交 TASK_CREATED → PHASE_STARTED → NODE_STARTED（task/phase/node 依次引用）
- **Then** 生成 `task CONTAINS phase`、`phase CONTAINS node`；node.task_id/phase_id 正确回填。

### TC-EVT-009 失败事件可重放（P0 / 集成）
- **需求来源**：§7.2 验收④、§13.2
- **Given** 一条事件因依赖缺失 `processing_status=failed`
- **When** 补齐依赖后 POST `/events/{event_id}/replay`
- **Then** 重新处理成功，`processing_status=processed`，节点/边生成。

### TC-EVT-010 状态窗口对齐建 ALIGNED_WITH（P1 / 集成）
- **需求来源**：§7.5、§7.6 规则9
- **Given** 实验/节点已存在
- **When** 提交 STATE_WINDOW_ALIGNED（target=node_001，含 abnormal_flags）
- **Then** 创建 StateTimeWindow；建 `node_001 ALIGNED_WITH state_window`；若 abnormal 则关联实验 `quality_status` 降为 `warning`。

### TC-EVT-011 二期事件入库但不建模（P2 / 集成）
- **需求来源**：§0.2、§4.1
- **Given** 任意
- **When** 提交 MODEL_TRAINED / INFERENCE_FINISHED / DATASET_CREATED
- **Then** RawEvent 落库 `processed`，但**不**生成 Model/Dataset 节点或 TRAINED_BY/INCLUDED_IN 边（二期）。

### TC-EVT-012 同步处理不阻塞幂等响应（P2 / 集成）
- **需求来源**：§15.1 性能
- **Given** RabbitMQ worker 通道
- **When** 提交事件
- **Then** 接口快速返回 accepted；后台 worker 完成建模后 RawEvent.processing_status 更新为 processed（允许短暂时窗）。

---

## 4. 数据模型 / CRUD（TC-MDL）

### TC-MDL-001 注册数据产物并建 GENERATED 边（P0 / 集成）
- **需求来源**：§7.3 验收①③
- **Given** 节点 `node_001` 存在
- **When** POST `/artifacts`（含 `created_by_node_id=node_001`）
- **Then** 创建 DataArtifact；生成 `node_001 GENERATED artifact` 边。

### TC-MDL-002 必填字段校验（P1 / 集成）
- **需求来源**：§7.3 必填9项、§3.5
- **Given** 注册请求缺 `storage_uri` 或 `artifact_type`
- **When** 提交
- **Then** 返回 `422`，列出缺失必填项。

### TC-MDL-003 数据产物列表筛选分页（P1 / 集成）
- **需求来源**：§4.8
- **Given** 多条不同 type/owner/quality 的产物
- **When** GET `/artifacts?artifact_type=raw_data&quality_status=valid&page=1&size=10`
- **Then** 仅返回匹配项，分页元信息正确。

### TC-MDL-004 数据产物详情含上下游入口（P1 / 集成）
- **需求来源**：§4.8、§5.4
- **Given** 产物已注册且有上下游
- **When** GET `/artifacts/{id}`
- **Then** 返回完整字段 + created_by_node_id + 版本信息。

### TC-MDL-005 版本链 VERSION_OF（P1 / 集成）
- **需求来源**：§3.5 version、§7.1 VERSION_OF
- **Given** 产物 v1 存在
- **When** 注册同名同 schema 的新版本并声明 lineage
- **Then** 生成 `v2 VERSION_OF v1` 边；v2.version 递增。

### TC-MDL-006 不同存储类型注册（P2 / 集成）
- **需求来源**：§3.5 storage_type、§7.3 验收②
- **Given** —
- **When** 分别注册 `storage_type=object/relational/timeseries/external`
- **Then** 均成功落库，type 字段正确。

### TC-MDL-007 删除仅删注册关系不删物理数据（P0 / 集成）
- **需求来源**：§7.3 验收④
- **Given** 产物已注册，操作者角色为 `data_manager`
- **When** DELETE `/artifacts/{id}`
- **Then** 产物标记 `metadata.deleted=true`（注册关系移除），不触碰 storage_uri 指向的物理对象；记录审计 `delete_or_archive`。

### TC-MDL-008 无权限不可删除（P1 / 集成）
- **需求来源**：§8.1
- **Given** 操作者角色为 `researcher`
- **When** DELETE `/artifacts/{id}`
- **Then** 返回 `403`，不修改数据。

### TC-MDL-009 ExperimentRun 扩展信息（P1 / 集成）
- **需求来源**：§3.4
- **Given** node_type=experiment 的节点
- **When** NODE_STARTED 触发
- **Then** 创建 ExperimentRun（一对一经 node_id 关联），quality_status 默认 unknown。

---

## 5. 图谱生成规则（TC-GRP，对应 §7.6 的 12 条规则）

### TC-GRP-001 规则1：任务创建生成 Task 节点（P0）
- **Given** 空 DB ｜ **When** TASK_CREATED ｜ **Then** 图谱含 Task 节点。

### TC-GRP-002 规则2：Task CONTAINS Phase（P0）
- **Given** Task 存在 ｜ **When** PHASE_STARTED ｜ **Then** 生成 Task→Phase 的 CONTAINS 边。

### TC-GRP-003 规则3：Phase CONTAINS ExecutionNode（P0）
- **Given** Phase 存在 ｜ **When** NODE_STARTED ｜ **Then** 生成 Phase→Node 的 CONTAINS 边。

### TC-GRP-004 规则4：Node USED DataArtifact（P0）
- **Given** 节点与产物存在 ｜ **When** NODE_FINISHED.inputs ｜ **Then** 生成 USED 边。

### TC-GRP-005 规则5：Node GENERATED DataArtifact（P0）
- **Given** — ｜ **When** NODE_FINISHED.outputs ｜ **Then** 生成 GENERATED 边。

### TC-GRP-006 规则6：Artifact DERIVED_FROM Artifact（P0）
- **Given** 节点同时有 input/output 或显式 derived_from ｜ **When** NODE_FINISHED ｜ **Then** 生成 DERIVED_FROM 边。

### TC-GRP-007 规则7：Node USED ParameterSet（P1）
- **Given** — ｜ **When** NODE_FINISHED.parameters / PARAMETER_USED ｜ **Then** 生成 Node→Parameter 的 USED 边。

### TC-GRP-008 规则8：Node USED ConfigSnapshot（P1）
- **Given** — ｜ **When** CONFIG_SNAPSHOT_CREATED 绑定 node ｜ **Then** 生成 USED 边 + Config SNAPSHOT_OF experiment。

### TC-GRP-009 规则9：Node ALIGNED_WITH StateTimeWindow（P1）
- **Given** — ｜ **When** STATE_WINDOW_ALIGNED ｜ **Then** 生成 ALIGNED_WITH 边。

### TC-GRP-010 规则10：Dataset INCLUDED_IN（P2，二期跳过）
- **Given** — ｜ **When** DATASET_CREATED ｜ **Then** 一期仅审计，不建 INCLUDED_IN（断言不生成）。

### TC-GRP-011 规则11/12：模型生成/推理（P2，二期跳过）
- **Given** — ｜ **When** MODEL_TRAINED/INFERENCE_FINISHED ｜ **Then** 一期不建 TRAINED_BY/INFERRED_BY（断言不生成）。

### TC-GRP-012 重复边去重（P1）
- **Given** 同一对 source/target/edge_type 边已存在 ｜ **When** 再次触发相同关系 ｜ **Then** 不产生重复边（唯一约束）。

---

## 6. 追溯查询（TC-QRY）

### TC-QRY-001 任务完整图谱（P0 / 集成）
- **需求来源**：§4.2、§7.6 验收③
- **Given** 任务含 2 阶段 4 节点若干产物
- **When** GET `/tasks/{id}/graph?depth=3&include_artifacts=true`
- **Then** 返回 nodes+edges 完整图；含 Task/Phase/Node/Artifact 及其边。

### TC-QRY-002 only_actual_path 仅实际执行路径（P1）
- **需求来源**：§4.2、§7.7 验收②
- **Given** 模板含未执行节点（status=pending/skipped）
- **When** `only_actual_path=true`
- **Then** 仅返回 status∈{running,success,failed} 的节点及其边。

### TC-QRY-003 数据产物上游反查（P0 / 集成）
- **需求来源**：§4.3、§7.8
- **Given** processed_001 由 node_001 生成，node_001 使用 raw_001 + 参数 + 配置
- **When** GET `/artifacts/processed_001/upstream`
- **Then** 返回生成节点、输入数据、参数集、配置快照、所属任务/实验、状态窗口、上游原始数据。

### TC-QRY-004 数据产物下游影响（P0 / 集成）
- **需求来源**：§4.4、§7.9
- **Given** raw_001 被多节点使用并派生多个产物
- **When** GET `/artifacts/raw_001/downstream`
- **Then** 返回所有使用节点、派生产物、受影响报告。

### TC-QRY-005 下游筛选（P1）
- **需求来源**：§7.9 验收④
- **Given** 下游含多类型
- **When** `?impact_type=report&owner=user_001`
- **Then** 仅返回匹配项。

### TC-QRY-006 实验追溯聚合（P0 / 集成）
- **需求来源**：§4.5、§7.8
- **Given** 实验 exp_001 关联任务/参数/配置/状态/日志/报告
- **When** GET `/experiments/exp_001`
- **Then** 返回聚合视图（元信息+任务归属+IO+参数+配置+状态窗口+日志+报告）。

### TC-QRY-007 状态窗口影响范围（P0 / 集成）
- **需求来源**：§4.6、§7.5 验收④、§7.9 验收③
- **Given** 状态窗口 sw_001 时间段内有多实验/节点运行且部分产物
- **When** GET `/state-windows/sw_001/affected-targets`
- **Then** 返回受影响实验、任务节点、数据产物。

### TC-QRY-008 查询深度限制（P1）
- **需求来源**：§4.2 depth、§15.1
- **Given** 深层图谱
- **When** `depth=1`
- **Then** 仅返回直接相邻层；`depth>5` 返回提示（一期同步上限）。

### TC-QRY-009 图谱导出 JSON（P1）
- **需求来源**：§7.6 验收⑤
- **Given** 任意任务图谱
- **When** 请求导出
- **Then** 返回合法 JSON（nodes/edges 可序列化）。

### TC-QRY-010 不存在对象 404（P2）
- **Given** id 不存在 ｜ **When** 查询 ｜ **Then** 返回 `404` 含明确错误。

---

## 7. 复现包（TC-REP）

### TC-REP-001 生成实验复现包含全部13项（P0 / 集成）
- **需求来源**：§4.7、§7.10
- **Given** 实验 exp_001 有完整溯源
- **When** POST `/reproducibility-packages`（target_type=experiment，include_logs=true，include_state_summary=true，format=json）
- **Then** 返回 JSON 含：实验元信息、阶段节点结构、参数集、配置快照、输入输出引用、脚本/代码版本、软件环境、设备信息、状态摘要、执行日志、质量标记、过程图谱 JSON。

### TC-REP-002 大文件仅引用（P1）
- **需求来源**：§7.10 验收③、§22
- **Given** `include_files=false`
- **When** 生成复现包
- **Then** 产物以 storage_uri 引用出现，不内联文件内容。

### TC-REP-003 复现包生成记录（P1）
- **需求来源**：§7.10 验收④
- **Given** — ｜ **When** 生成 ｜ **Then** 记录含生成时间、生成者、版本；可查询历史。

### TC-REP-004 支持任务/节点为对象（P1）
- **Given** — ｜ **When** target_type=task/node ｜ **Then** 正确生成对应范围复现包。

### TC-REP-005 复现包生成鉴权审计（P1）
- **需求来源**：§8、§10.2
- **Given** 角色为 researcher ｜ **When** 生成 ｜ **Then** 成功并记审计 `generate_reproducibility_package`。

---

## 8. 参数集 / 配置快照（TC-PAR）

### TC-PAR-001 相同参数内容生成相同 hash（P0 / 单元）
- **需求来源**：§7.4 验收①、§3.6
- **Given** 两份键顺序不同但内容相同的 parameters
- **When** 创建 ParameterSet
- **Then** hash 相同；不产生重复记录（按 hash 去重）。

### TC-PAR-002 内容变化生成新版本（P0 / 单元）
- **需求来源**：§7.4 验收②
- **Given** 参数集 v1
- **When** 修改参数内容后创建
- **Then** 生成新 hash、新 version（VERSION_OF 链）。

### TC-PAR-003 参数集对比（P1 / 集成）
- **需求来源**：§7.4 验收④
- **Given** 两个参数集
- **When** GET `/parameter-sets/compare?left=&right=`
- **Then** 返回 JSON diff 摘要（新增/删除/修改键）。

### TC-PAR-004 配置快照哈希与对比（P1 / 集成）
- **需求来源**：§3.7、§7.4 验收④
- **Given** 两个配置快照 ｜ **When** 对比 ｜ **Then** 返回 hardware/software/control/device/environment 差异。

### TC-PAR-005 从实验反查配置（P1 / 集成）
- **需求来源**：§7.4 验收⑤
- **Given** 实验绑定配置快照 ｜ **When** 查实验详情 ｜ **Then** 可见硬件拓扑、软件版本、控制参数。

### TC-PAR-006 哈希确定性（P2 / 单元）
- **Given** 含 unicode/嵌套 dict 的 parameters ｜ **When** 计算哈希 ｜ **Then** 结果稳定可复现。

---

## 9. 权限 / 审计（TC-AUT）

### TC-AUT-001 角色级权限：researcher 可查不可删（P0 / 集成）
- **需求来源**：§8.1
- **Given** X-Role=researcher ｜ **When** 查询图谱 / 删除产物 ｜ **Then** 查询 200，删除 403。

### TC-AUT-002 data_manager 可删除（P1 / 集成）
- **Given** X-Role=data_manager ｜ **When** DELETE 产物 ｜ **Then** 204/200 成功。

### TC-AUT-003 人工补录标记 manual（P0 / 集成）
- **需求来源**：§10.2 验收②、§9.2
- **Given** engineer 人工补录一条关系
- **When** 提交 ｜ **Then** 边 `metadata.source=manual`，`confidence≤0.6`。

### TC-AUT-004 关系修改记录前后值（P0 / 集成）
- **需求来源**：§10.2 验收①
- **Given** 一条已存在边
- **When** admin 修改其 confidence ｜ **Then** AuditLog 记录 `before_value` 与 `after_value`。

### TC-AUT-005 审计事件覆盖10类（P1 / 集成）
- **需求来源**：§10.2
- **Given** 触发各类操作 ｜ **When** 查 GET `/audit-logs` ｜ **Then** 出现对应 action（view_experiment/view_task/query_graph/download_data/generate_reproducibility_package/modify_relation/manual_record/agent_call_tool/agent_generate_report/delete_or_archive）。

### TC-AUT-006 自动 vs 人工可区分（P1 / 集成）
- **需求来源**：§10.2 验收③
- **Given** 图谱含自动采集边与人工补录边 ｜ **When** 查询 ｜ **Then** 可按 source/confidence 区分。

### TC-AUT-007 Agent 只读 + 调用审计（P2 / 集成）
- **需求来源**：§7.12（一期只读）、§8.1
- **Given** X-Role=agent ｜ **When** 查询图谱 ｜ **Then** 200 且记 `agent_call_tool`；尝试写操作返回 403（破坏性操作仅建议）。

---

## 10. 数据质量 / 可信度（TC-QLT）

### TC-QLT-001 自动采集默认 confidence=1.0（P0 / 单元）
- **需求来源**：§9.2
- **Given** 系统事件生成的边 ｜ **When** 建边 ｜ **Then** confidence=1.0。

### TC-QLT-002 外部同步缺校验值 confidence=0.8（P1 / 集成）
- **需求来源**：§9.2、§9.3
- **Given** 外部系统同步事件无 checksum ｜ **When** 处理 ｜ **Then** 相关边/产物 confidence=0.8。

### TC-QLT-003 缺失参数/配置/状态窗口标记 incomplete（P0 / 集成）
- **需求来源**：§9.3
- **Given** 实验缺参数或配置或状态窗口 ｜ **When** 评估 ｜ **Then** `quality_status=incomplete`。

### TC-QLT-004 状态异常标记 warning（P0 / 集成）
- **需求来源**：§9.3、§7.5 验收③
- **Given** 实验状态窗口 abnormal_flags 非空 ｜ **When** 对齐完成 ｜ **Then** 实验 `quality_status=warning`。

### TC-QLT-005 按质量筛选产物（P1 / 集成）
- **需求来源**：§11 验收③
- **Given** 混合质量产物 ｜ **When** GET `/artifacts?quality_status=valid` ｜ **Then** 仅返回 valid。

### TC-QLT-006 管理员审核提升可信度（P2 / 集成）
- **需求来源**：§9.2 规则④
- **Given** 一条人工边 confidence=0.6 ｜ **When** admin 审核通过 ｜ **Then** confidence 可提升至 ≤1.0 并记审计。

---

## 11. 前端页面（TC-UI，Vitest 组件 + 交互）

### TC-UI-001 任务追溯页渲染流程图与时间线（P0）
- **需求来源**：§5.1
- **Given** 后端返回任务 graph ｜ **When** 进入 `/tasks/:id` ｜ **Then** 渲染基本信息卡片、阶段节点流程图、执行时间线、节点状态统计。

### TC-UI-002 失败节点高亮（P0）
- **需求来源**：§7.7 验收③、§5.1
- **Given** 含 failed 节点 ｜ **When** 渲染 ｜ **Then** 失败节点红色高亮；异常节点列表可点击定位。

### TC-UI-003 only_actual_path 切换（P1）
- **Given** 含未执行节点 ｜ **When** 切换开关 ｜ **Then** 仅展示实际执行路径。

### TC-UI-004 实验详情页聚合展示（P0）
- **需求来源**：§5.2
- **Given** 实验详情数据 ｜ **When** 进入页面 ｜ **Then** 11 区均渲染；异常状态窗口显示标记。

### TC-UI-005 图谱页筛选与方向切换（P0）
- **需求来源**：§5.3
- **Given** 图谱数据 ｜ **When** 切换节点/关系类型筛选、上下游方向、深度 ｜ **Then** 图谱正确过滤/重查。

### TC-UI-006 图谱节点抽屉（P1）
- **需求来源**：§5.3 能力10
- **Given** 图谱已渲染 ｜ **When** 点击节点 ｜ **Then** Drawer 显示节点详情与直接上下游。

### TC-UI-007 图谱导出 JSON（P1）
- **需求来源**：§5.3 能力9
- **Given** 图谱 ｜ **When** 点导出 ｜ **Then** 下载/复制合法 JSON。

### TC-UI-008 数据产物详情页上下游（P0）
- **需求来源**：§5.4
- **Given** 产物详情+上下游 ｜ **When** 进入页面 ｜ **Then** 基本信息、生成来源、使用去向、关联实验/任务均渲染；版本可切换。

### TC-UI-009 复现包生成与历史（P0）
- **需求来源**：§5.5
- **Given** — ｜ **When** 选对象+勾选内容+生成 ｜ **Then** 展示复现包 JSON；记入历史列表。

### TC-UI-010 大文件引用提示（P1）
- **需求来源**：§5.5、§7.10 验收③
- **Given** include_files 未勾 ｜ **When** 生成 ｜ **Then** 提示「大文件仅保存引用」。

### TC-UI-011 权限不足操作禁用/提示（P1）
- **需求来源**：§8
- **Given** 角色 researcher ｜ **When** 访问删除/管理操作 ｜ **Then** 按钮禁用或提示无权限。

### TC-UI-012 状态异常徽标（P1）
- **需求来源**：§7.5 验收③、§5.1
- **Given** 任务关联状态窗口异常 ｜ **When** 渲染任务卡片 ｜ **Then** 显示异常徽标。

---

## 12. E2E 关键场景（TC-E2E，Playwright + 后端全链路）

> 对应 `Provenance.md` §20 六个关键用例 + 全链路冒烟。每条覆盖：事件接入 → 建模 → 图谱 → 追溯 → 复现。

### TC-E2E-001 用例1：从实验结果反查来源（P0）
- **需求来源**：§20 用例1、§7.8
- **Given** 一条已处理结果文件 processed_result.csv 存在于图谱
- **When** 在数据产物详情页点「查看来源」/ 调 upstream
- **Then** 展示生成该结果的处理节点、输入原始数据、参数、脚本、配置快照、所属实验、状态窗口。

### TC-E2E-002 用例2：从任务查看完整执行路径（P0）
- **需求来源**：§20 用例2、§7.7
- **Given** 任务含多阶段多节点（含一个失败节点）
- **When** 打开任务追溯页
- **Then** 展示实际执行路径、各节点状态、输入输出、失败节点高亮、执行时间线。

### TC-E2E-003 用例3：从异常状态查找影响范围（P0）
- **需求来源**：§20 用例3、§7.5、§7.9
- **Given** 某时段设备状态异常（abnormal_flags 非空）
- **When** 查询该状态窗口影响范围
- **Then** 返回该时段内运行的实验、任务节点、产生的数据产物。

### TC-E2E-004 用例4：生成实验复现包（P0）
- **需求来源**：§20 用例4、§7.10
- **Given** 选择某历史实验
- **When** 点「生成复现包」
- **Then** 导出实验元信息、参数、配置快照、输入输出、日志、状态摘要、过程图谱 JSON。

### TC-E2E-005 用例5：追溯训练集样本来源（P2，二期）
- **需求来源**：§20 用例5、§7.11
- **Given** —（数据集二期）｜ **When** — ｜ **Then** 一期标注为 skipped/xfail，二期实现。

### TC-E2E-006 用例6：Agent 回答可追溯（P2，二期 Agent 写）
- **需求来源**：§20 用例6、§7.12
- **Given** Agent 只读查询能力（一期）
- **When** Agent 查询「实验 X 为什么失败」
- **Then** 一期：返回失败节点 + 日志 + 状态异常 + 配置快照的引用数据（即可追溯上下文），并记 `agent_call_tool` 审计；完整 Agent 回答二期。

### TC-E2E-007 全链路冒烟：事件→图谱→上下游（P0）
- **Given** 空 DB
- **When** 依次提交 TASK_CREATED→PHASE_STARTED→NODE_STARTED→（注册 raw）→NODE_FINISHED（含 input/output/params）→STATE_WINDOW_ALIGNED
- **Then** 图谱含完整 CONTAINS/USED/GENERATED/DERIVED_FROM/ALIGNED_WITH 链；upstream/downstream 查询正确。

### TC-E2E-008 幂等重放全链路（P0）
- **Given** E2E-007 已完成
- **When** 重复提交全部事件 + 重放一条曾失败事件
- **Then** 无重复节点/边；失败事件重放后 processed。

### TC-E2E-009 权限贯穿（P1）
- **Given** 多角色
- **When** researcher 查询/下载、data_manager 删除、agent 查询
- **Then** 各操作按角色放行/拒绝，审计齐全。

---

## 13. 覆盖验证结论

- **功能点覆盖**：§7.1–7.12 全部功能点均有对应用例（7.11/7.12 二期项标注 xfail/skipped）。
- **验收标准覆盖**：PRD §11 矩阵每条验收 → 至少 1 条 P0/P1 用例。
- **数据联动覆盖**：§6 全部联动行为 → TC-EVT / TC-GRP 用例。
- **E2E**：§20 六大用例 + 全链路冒烟 + 幂等 + 权限贯穿。

> 后续阶段3（TDD）将以上述用例为红→绿基准；阶段4（E2E）聚焦 TC-E2E-001~009。
