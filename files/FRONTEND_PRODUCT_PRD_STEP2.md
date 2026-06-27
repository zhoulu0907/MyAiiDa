# AiiDA 实验室科研工作台——数据管理平台 PRD（STEP2）

> 版本：v1.0  
> 日期：2026-06-27  
> 唯一设计基线：[`FRONTEND_PRODUCT_DESIGN_STEP2.md`](./FRONTEND_PRODUCT_DESIGN_STEP2.md)  
> 上篇产品：[`FRONTEND_PRODUCT_DESIGN.md`](./FRONTEND_PRODUCT_DESIGN.md)  
> 测试契约：[`FRONTEND_PRODUCT_TEST_CASES_STEP2.md`](./FRONTEND_PRODUCT_TEST_CASES_STEP2.md)  
> 实现范围：`workbench/`；AiiDA 是科研事实源，不使用独立 `provenance/` 子系统

## 0. 文档说明

本 PRD 将 STEP2 的完整数据管理设计工程化，定义页面、字段、状态、数据联动、接口、权限、审计和两阶段实施边界。它与上篇工作台共用登录、项目、短编号、对象引用、任务中心和业务后端，不建设第二套产品。

本 PRD 覆盖设计文档全部 18 节。阶段一、阶段二只是实施顺序，不影响最终产品设计完整性。

## 1. 产品目标和边界

### 1.1 业务闭环

> 数据进入 → 类型识别与校验 → 编目 → 使用 → 派生 → 比较与复用 → 发布 → 归档 → 保留或安全删除

### 1.2 核心原则

1. AiiDA storage 是 Data、Process、links、attributes 和 repository 的唯一科学事实源。
2. 业务库只保存短编号、权限、审批、收藏、通知、搜索索引、任务和展示配置。
3. 已存储 Data 的 attributes 和 repository 不可编辑；内容变化必须创建新节点。
4. Group membership、收藏和审批是业务关系；INPUT/CREATE/RETURN/CALL 是科学关系，UI 必须区分。
5. 普通页面显示名称和短编号；UUID/PK 只在技术信息中出现。
6. QueryBuilder 不承担 repository 文件全文检索；文件索引由业务服务提供。
7. 所有高风险操作先预演、再确认、后执行，并写不可篡改业务审计。

### 1.3 非目标

- 不提供通用对象存储、任意 SQL/QueryBuilder 或 Python 执行入口。
- 不用 extras 伪造科学派生关系。
- 不把 AiiDA 描述为原生 RBAC、审批、全文搜索或业务审计系统。
- 不允许 mounted archive 直接参与生产实验提交。

## 2. 角色与权限

| 角色 | 默认数据入口 | 主要权限 |
|---|---|---|
| 研究成员 | 数据首页 | 导入、查看、比较、评论、创建工作数据集、使用数据 |
| 实验负责人 | 项目数据 | 审核发布、批准重要删除、共享与归档 |
| 数据管理员 | 数据治理 | 元数据规则、质量、生命周期、删除、跨项目治理 |
| 资源管理员 | 存储与生命周期 | RemoteData、Computer 可用性、stash、storage 健康 |
| 访客/评审 | 被授权集合 | 只读查看、受控下载 |

权限范围：实验室 → 项目 → 对象。列表、搜索、图谱、文件、下载、archive、dump、任务事件均执行同一授权策略。UUID、PK、短编号和下载令牌都不能绕过权限。

## 3. 信息架构和页面总数

沿用主导航“数据”，展开六个二级入口，共定义 **24 个页面或独立页面态**。

| # | 页面 | 路由建议 | 阶段 |
|---:|---|---|---|
| 1 | 数据首页 | `/data` | 一 |
| 2 | 资产目录 | `/data/catalog` | 一 |
| 3 | 数据类型中心 | `/data/types` | 一 |
| 4 | 数据类型详情 | `/data/types/:typeId` | 一 |
| 5 | 导入中心 | `/data/imports` | 一 |
| 6 | 导入向导 | `/data/imports/new` | 一 |
| 7 | 导入任务详情 | `/data/imports/:operationId` | 一 |
| 8 | 数据资产详情 | `/data/assets/:dataId` | 一 |
| 9 | 数据比较 | `/data/compare` | 一 |
| 10 | 数据集列表 | `/data/datasets` | 一 |
| 11 | 数据集详情 | `/data/datasets/:datasetId` | 一 |
| 12 | 发布快照详情 | `/data/releases/:releaseId` | 一 |
| 13 | 缓存与复用中心 | `/data/cache` | 二 |
| 14 | 存储与生命周期首页 | `/data/storage` | 二 |
| 15 | 远程数据详情 | `/data/remote/:dataId` | 二 |
| 16 | 交换与归档中心 | `/data/exchange` | 一/二 |
| 17 | Archive 导出向导 | `/data/exchange/archive/export` | 一 |
| 18 | Archive 导入向导 | `/data/exchange/archive/import` | 二 |
| 19 | Archive 挂载浏览 | `/data/exchange/archive/mounts/:mountId` | 二 |
| 20 | Dump 向导与历史 | `/data/exchange/dump` | 一/二 |
| 21 | 删除与保留中心 | `/data/lifecycle/deletions` | 一 |
| 22 | 数据治理中心 | `/data/governance` | 一/二 |
| 23 | 元数据模板详情 | `/data/governance/schemas/:schemaId` | 一/二 |
| 24 | 搜索结果与保存查询 | `/data/search` | 一/二 |

全局任务中心沿用上篇，不重复建设；STEP2 的导入、导出、dump、远程操作、删除和索引任务都进入同一任务中心。

## 4. 核心对象与字段

### 4.1 数据资产聚合视图

| 字段 | 来源 | 可变性 | 展示规则 |
|---|---|---|---|
| short_id | 业务索引 | 不变 | 主列表显示 |
| uuid / pk | AiiDA Node | 不变 | 技术信息折叠 |
| name / description | label / description | 可变 | 修改写审计 |
| data_type / entry_point | AiiDA Data | 不变 | 业务名称优先 |
| attributes | AiiDA Data | 存储后不可变 | 类型化展示 |
| repository_manifest | repository | 存储后不可变 | 文件页展示 |
| source | Data source | 随节点冻结 | 来源与许可 |
| tags / quality / judgement | namespaced extras | 可变 | 治理页展示 |
| comments | node comments | 可增删 | 可随 archive 交换 |
| project_ids / group_ids | Group + 业务库 | 可变 | 明确为业务关系 |
| creator / created_at | Node user/ctime | 不变 | 概览展示 |
| storage_location | 计算派生 | 动态 | local/remote/archive |
| availability | 检查结果 | 动态 | 带检查时间 |
| node_hash / repository_hash | AiiDA | 不变/可重算 | 相似项、完整性 |
| series_id / revision_label | 业务库 | 可变 | 不等于科学派生 |

### 4.2 发布快照

字段：release_id、dataset_id、version、member UUID/hash 清单、selection DSL、created_by、approved_by、license、version_note、created_at、archive checksum、dump checksum、status。

### 4.3 长任务

字段：operation_id、kind、project_id、target_ids、actor、status、stage、progress、started_at、finished_at、log_summary、result、error、retryable、idempotency_key。

## 5. 页面详细需求

### 5.1 数据首页（页面 1）

**角色**：所有已授权用户。  
**目标**：从工作决策出发进入数据，而不是直接面对 Node 列表。

**功能**：

- 我的数据：最近创建、最近使用、待补信息、待判读。
- 项目数据：按项目、实验、数据集和负责人聚合。
- 类型分布：结构、参数、曲线、数组、轨迹、文件、目录、远程和插件类型。
- 数据健康：远程失联、缺来源、归档失败、缓存失效、待清理。
- 快捷操作：导入、创建数据集、Archive 导出、查找可复用结果。

**字段**：卡片标题、计数、变化趋势、异常级别、最近检查时间、目标路由、项目过滤器。

**数据联动**：

- 读取资产、项目、质量、任务、RemoteData 检查和缓存聚合。
- 点击卡片进入带确定筛选条件的目录/治理/任务页面。
- 权限在聚合查询阶段过滤，不返回不可见对象计数。

### 5.2 资产目录（页面 2）

**字段/列**：名称、短编号、类型、项目、来源、质量、创建方式、创建者、创建时间、存储位置、可用性、标签。

**筛选**：类型/插件、项目/Group、创建者、来源、时间、attributes/extras 注册字段、上游过程、Code/Computer、使用关系、位置、可用性、hash、cache source、质量。

**功能**：

- 游标分页、排序、列配置和批量选择。
- 保存为动态查询或固定 Group 数据集。
- 批量加入数据集、导出、判读；物理删除仅跳转删除中心。
- 搜索结果显示命中字段和索引时间。

**联动**：结构化条件编译为受限 QueryBuilder；文件名/manifest 查询走业务索引；正文检索走独立全文索引。

### 5.3 数据类型中心与详情（页面 3～4）

**列表字段**：业务名称、entry point、Python 类、插件包/版本、类别、可导入格式、导出格式、renderer、comparator、schema、状态。

**详情功能**：

- 展示 constructor/attributes schema、字段、类型、必填、默认值、单位、校验。
- 展示 importer/exporter/renderer/comparator 能力和示例。
- 预览通用降级效果。
- 管理员查看插件兼容性和加载错误；普通成员不看 Python 堆栈。

**联动**：后端动态扫描 `aiida.data` entry points；安装/升级插件后刷新能力注册表，资产选择器和导入向导自动生效。

### 5.4 导入中心、向导和任务（页面 5～7）

**入口类型**：单/多文件、目录、RemoteData 路径、Archive 文件/URL、外部数据库/DOI/URI/连接器。

**向导步骤与字段**：

| 步骤 | 字段 |
|---|---|
| 来源 | source_type、文件/目录、Computer、remote_path、URL、connector |
| 类型识别 | candidates、confidence、evidence、confirmed_type |
| 科学元数据 | 类型 schema 字段、单位、结构化错误 |
| 来源许可 | database、uri、external_id、authors、license、version、citation、retrieved_at |
| 重复检测 | candidate_hash、same_hash、same_name、same_series、decision |
| 项目权限 | project、Group、visibility、owner |
| 确认 | 摘要、风险、预计文件数/大小、幂等键 |

**规则**：

- 扩展名只生成候选，用户确认科学类型。
- 不可识别时可降级 SinglefileData/FolderData。
- 完全相同推荐复用；相同内容不同来源允许独立来源记录；同名不同内容形成修订；hash 不可用显示未知。
- 导入失败定位文件、行、字段和原因。
- 缺来源/许可可在受限项目使用，但不能进入公开发布集合。

**联动**：导入创建 AiiDA Data、repository、source、短编号和项目 Group membership；任务中心接收进度，成功跳转资产详情。

### 5.5 数据资产详情（页面 8）

固定七页签：

1. **概览**：名称、短编号、类型、摘要、质量五维状态、来源、项目、位置、可用性、创建者/时间、关键属性。
2. **预览**：核心类型 renderer；未知插件使用 JSON/文件通用视图。
3. **来源与影响**：业务可读链、完整 provenance 图、incoming/outgoing、使用位置、影响对象；科学边与业务关系不同样式。
4. **文件**：local repository、remote、mounted archive 分区；文件树、manifest、MIME、大小、hash、预览、授权下载和检查时间。
5. **版本与相似项**：same hash、series revision、cache source、same name、科学/业务差异。
6. **讨论与治理**：comments、附件、质量、判读、审批、标签和审计历史。
7. **技术信息**：UUID、PK、node type、attributes、extras、source、hash、repository metadata。

**动作**：使用为实验输入、比较、加入数据集、创建修订、导出、dump、远程操作、发起删除。

### 5.6 数据比较（页面 9）

**字段**：对象选择、类型、比较器、基准对象、差异分类、显示单位、容差、provenance 摘要。

**核心比较器**：基础值、Array/Xy、Structure/Cif、Kpoints、Bands、Trajectory、Singlefile/Folder；插件可注册 comparator。

**规则**：

- 先判断兼容性；不兼容不比较。
- 科学内容、repository 文件、extras/label 差异分区展示。
- 允许选择对象进入新实验，但不允许合并覆盖已存节点。

### 5.7 数据集、详情和发布快照（页面 10～12）

**数据集类型**：项目、实验批次、候选、发布、参考。

**列表字段**：名称、短编号、类型、项目、成员数、负责人、质量门槛、审批状态、最新发布、更新时间。

**详情字段/功能**：用途、描述、成员表、动态查询条件、成员变更历史、质量统计、批量操作、发布记录。

**发布向导字段**：成员 UUID/hash 清单、selection DSL、版本、版本说明、许可、创建人、审批人、archive/dump 选项。

**规则**：发布快照不可变；Group 后续增删不影响旧快照；任何新成员清单产生新版本。

### 5.8 缓存与复用中心（页面 13）

**字段**：候选流程、input hashes、配置摘要、source run、完成时间、Code/Computer、质量、判读、cache validity、节省计算量、新增数据量。

**功能**：

- 提交预检展示等价运行，选择复用或重算。
- 管理员将可疑节点标为 invalid cache，并记录原因。
- 解释缓存未命中原因；不向普通用户暴露内部 hash 细节。
- 缓存命中仍执行权限、质量和可访问性检查。

### 5.9 存储与生命周期首页、远程详情（页面 14～15）

**存储首页字段**：位置类型、资产数、大小、可用/失联、待取回、已 stash、待清理、策略、最近检查。

**远程详情字段**：Computer、remote path、来源运行、可用性、检查时间、失败类型、remote/retrieved/stash 文件清单、保留截止、依赖运行、风险。

**动作**：check、retrieve、transfer、stash、restore、clean。

**规则**：

- 可用性分资源不可连接、认证失败、路径不存在、权限不足、未知。
- retrieve/transfer 创建有 provenance 的过程和本地 FolderData。
- 清理前列出仅远程文件、取回/stash 状态、依赖运行和将失去的能力。
- 项目策略定义保留天数、必须取回/stash 文件和自动清理条件。

### 5.10 交换与归档中心（页面 16）

卡片：Archive 导出、Archive 导入、挂载浏览、Dump、最近任务和交付记录。明确 Archive 可恢复 provenance，Dump 是普通目录交付物。

### 5.11 Archive 导出（页面 17）

**选择**：最终结果、运行/批次、数据集/发布快照。  
**策略**：完整复现、结果共享、管理员自定义 traversal rules。

**预演字段**：节点、links、Groups、Computers、users、comments、logs、repository 大小、遍历规则、敏感项、许可、预计文件大小。

**执行结果**：operation_id、archive 文件、SHA-256、大小、创建时间、人类清单、授权下载。

### 5.12 Archive 导入（页面 18）

步骤：上传/URL → 校验 → archive info → 迁移预览 → import test-run → 冲突策略 → 执行 → 报告。

**字段**：archive/version/AiiDA version、创建信息、实体统计、UUID 冲突、extras/comments merge mode、新增/更新/跳过、迁移说明、目标项目。

**规则**：执行前必须 test-run；旧版本临时迁移；用户明确选择 extras/comments 合并模式；导入报告可追踪每类对象。

### 5.13 Archive 挂载浏览（页面 19）

**字段**：mount ID、archive 来源、版本、大小、状态、只读 profile、实体统计、挂载时间、过期时间。

**功能**：只读目录/详情/QueryBuilder 搜索、选择对象、生成导入计划、卸载。mounted 对象标识“外部归档”，不能直接作为生产输入。

### 5.14 Dump（页面 20）

**类型**：process、group、profile、incremental。  
**字段**：目标、目录层级、inputs/outputs、time filter、group filter、是否含 ungrouped、last dump、delete missing、symlink、预计大小。

结果包含目录交付物、tracking log、变更统计、checksum 和下载；UI 明示 Dump 不等于 Archive。

### 5.15 删除与保留中心（页面 21）

**列表字段**：申请 ID、目标、项目、申请人、直接对象、连带对象、大小、备份状态、审批状态、创建/过期时间。

**流程**：选择对象 → `delete_nodes(..., dry_run=True)` → 展示直接/连带/失去来源对象 → 项目/类型/运行/大小汇总 → Archive 建议 → 审批 → 一次性令牌 → 重新校验图指纹 → 执行。

**规则**：普通成员只能从 Group 移除或标记状态；物理删除不可恢复；图变化使令牌失效；软状态不等于物理删除。

### 5.16 数据治理和元数据模板（页面 22～23）

**治理中心**：质量看板、缺失来源、许可问题、待审批、审计、高风险操作、schema 覆盖率。

**元数据模板字段**：名称、适用 Data 类型/项目、版本、字段 key、业务名称、数据类型、单位、必填、枚举、格式、来源/许可要求、质量规则、状态、生效时间。

**质量五维**：插件校验、自动规则、人工判读、provenance 完整性、可访问性。不得合并成一个不透明总分。

**审计**：label/description/extras/Group membership/质量/发布/权限/高风险动作记录 actor、before、after、time、reason；审计不存于可由操作者修改的 extras。

### 5.17 搜索与保存查询（页面 24）

**结构化搜索**：Node/attributes/extras/Group/graph；**文件元数据搜索**：name/path/size/MIME/manifest；**全文搜索**：仅授权且允许索引的文本、报告、日志。

**字段**：query text、解析 DSL、搜索域、项目、类型、索引时间、命中字段、排序、保存名称、schema version。

**规则**：

- 保存查询存 DSL 和 schema version，不保存未经验证的 QueryBuilder JSON。
- 动态查询不是 Group；只有“保存为数据集”才固定成员。
- 全文索引不可用不影响结构化搜索；结果标明索引新鲜度。

## 6. 数据联动总览

### 6.1 导入到实验

`导入向导 → Data/Repository/Source → 短编号/项目 Group → 资产详情 → 数据集 → 实验资产选择器 → Process INPUT link`

### 6.2 派生到发布

`Process CREATE/RETURN → 结果详情/质量/判读 → 类型比较 → 候选数据集 → 发布快照 → Archive/Dump`

### 6.3 远程到本地

`RemoteData → 可用性检查 → retrieve/TransferCalculation → FolderData → provenance → stash/restore → 清理预演`

### 6.4 查询到集合

`业务 DSL → QueryBuilder/文件索引/全文索引 → 动态结果 → 保存查询 或 固定 Group → 发布快照`

### 6.5 删除闭环

`资产/集合 → 删除申请 → dry-run traversal → 影响/备份/审批 → token → 图指纹复核 → delete_nodes → 审计`

## 7. API 契约

前缀：`/api/workbench`。所有接口执行认证、项目授权、白名单序列化；写接口支持幂等键，长任务返回 operation_id。

| 域 | 主要接口 |
|---|---|
| 首页 | `GET /data/dashboard` |
| 目录/搜索 | `POST /data/search`、`GET /data/catalog`、`POST /saved-searches` |
| 类型 | `GET /data-types`、`GET /data-types/{id}` |
| 导入 | `POST /imports/identify`、`POST /imports/plan`、`POST /imports/execute` |
| 资产 | `GET /data/{id}`、`GET /lineage`、`GET /repository`、`GET /similar` |
| 修订 | `POST /data/{id}/revisions`、`POST /revisions/{id}/store` |
| 下载/导出 | `POST /data/{id}/downloads`、`POST /data/{id}/exports` |
| 评论治理 | `GET/POST /comments`、`PUT /quality`、`POST /approvals`、`GET /audit` |
| 比较 | `POST /data/compare/plan`、`POST /data/compare` |
| 数据集 | `GET/POST /datasets`、`PUT /members`、`POST /releases` |
| 缓存 | `POST /cache/equivalent`、`PUT /cache/{runId}/validity` |
| 远程 | `POST /remote/{id}/check|retrieve|stash|restore|clean` |
| Archive | `POST /archives/export/plan|execute`、`POST /archives/import/plan|execute` |
| 挂载 | `POST /archive-mounts`、`GET /archive-mounts/{id}`、`DELETE /archive-mounts/{id}` |
| Dump | `POST /dumps/plan|execute` |
| 删除 | `POST /deletions/plan|approve|execute` |
| Schema | `GET/POST /metadata-schemas`、`POST /metadata-schemas/{id}/versions` |
| 任务 | `GET /tasks`、`GET /tasks/{id}`、`GET /tasks/{id}/events` |
| 下载 | `GET /downloads/{token}` |
| 运维 | `GET /storage/health`、`POST /storage/verify` |

## 8. 状态模型

### 8.1 长任务

`queued → running → success | failed | cancelled`，失败可标 retryable。

### 8.2 数据可用性

`unknown / available / computer_unreachable / auth_failed / path_missing / forbidden / archived / cleaning`。

### 8.3 质量五维

- validation：unknown/pass/fail
- automatic_rules：unknown/pass/warning/fail
- judgement：待判读/可用/存疑/排除
- provenance：complete/incomplete/unknown
- accessibility：available/unavailable/unknown

### 8.4 发布与删除

- 发布：draft → pending_approval → approved → published → superseded
- 删除：draft → planned → pending_approval → approved → executing → completed/failed/expired

## 9. 安全、审计与非功能要求

- 文件流式处理；上传、预览、解压防路径穿越、压缩炸弹和脚本执行。
- 凭据、transport secrets、服务器路径和环境变量不返回前端。
- Archive URL 导入限制协议、大小、重定向和内网访问，防 SSRF。
- 列表游标分页；大图增量展开；长任务异步执行。
- repository 正文不直接进入数据库；索引记录来源、权限和更新时间。
- 下载令牌绑定用户、项目、对象、用途和过期时间。
- 所有时间存 UTC、按用户时区显示；单位和有效数字可配置。
- 操作失败不得留下“成功”业务状态；最终科学状态以 AiiDA storage 为准。

## 10. 两阶段实施

### 10.1 阶段一：数据管理基础闭环

页面：1～12、16～17、20（process/group）、21～24 的基础能力。

交付：类型发现、核心类型导入、来源/许可、重复检测、目录、七页签、repository、Group 数据集、发布快照、比较、Archive 导出、process/group dump、删除 dry-run、comments/extras/审计、结构化搜索。

### 10.2 阶段二：高级治理与规模化

页面：13～15、18～19、20 的 profile/incremental、22～24 的高级能力。

交付：RemoteData/retrieve/stash/restore/clean、缓存治理、Archive 导入/迁移/挂载、全文索引、跨项目发现、保留自动化、发布审批/敏感检查、storage 健康。

## 11. 设计文档严格覆盖矩阵

| 设计章节 | PRD 落点 | 覆盖内容 | 状态 |
|---|---|---|---|
| §1 延续关系与目标 | §0～1 | 同一工作台、完整闭环、非目标 | 完整 |
| §2 数据管理原则 | §1.2、§4 | 事实源、不可变、关系分离 | 完整 |
| §3 信息架构 | §3、§5.1 | 首页、六入口、角色可见性 | 完整 |
| §4 AiiDA 能力映射 | §4～7 | DataFactory 到 storage maintenance | 完整 |
| §5 数据类型中心 | §5.3、§5.5～5.6 | 发现、核心类型、降级 | 完整 |
| §6 数据进入 | §5.4、§6.1 | 五来源、识别、许可、去重 | 完整 |
| §7 目录与详情 | §5.2、§5.5～5.6 | 筛选、七页签、比较 | 完整 |
| §8 数据集 | §5.7 | 五类集合、发布快照 | 完整 |
| §9 缓存复用 | §5.8 | 决策、失效、统计、权限 | 完整 |
| §10 存储生命周期 | §5.9、§6.3 | 三位置、检查、取回、stash、清理 | 完整 |
| §11 交换归档 | §5.10～5.14 | 导出、导入、挂载、dump | 完整 |
| §12 删除保留 | §5.15、§6.5 | dry-run、token、软硬删除 | 完整 |
| §13 元数据质量治理 | §5.16、§8.3 | schema、质量五维、comments、审计 | 完整 |
| §14 搜索发现 | §5.17 | 三类搜索、保存查询 | 完整 |
| §15 权限安全 | §2、§7、§9 | 全链授权、下载、机密 | 完整 |
| §16 后端接口 | §7 | 读写接口、operation ID | 完整 |
| §17 两阶段计划 | §10 | 阶段一/二及闭环 | 完整 |
| §18 验收标准 | §12 | 10 项终验 | 完整 |

### 11.1 子章节逐项核对

| 设计小节 | PRD 落点 | 测试域 | 状态 |
|---|---|---|---|
| §1.1 目标 | §1.1～1.2 | CORE、E2E | 完整 |
| §1.2 非目标 | §1.3 | CORE、SEC | 完整 |
| §2.1 AiiDA 事实源 | §1.2、§4 | CORE | 完整 |
| §2.2 科学内容不可变 | §1.2、§4.1、§5.5 | CORE、IMP、DETAIL | 完整 |
| §2.3 业务/科学关系分离 | §1.2、§5.5 | CORE、DETAIL | 完整 |
| §3.1 数据首页 | §5.1 | DASH | 完整 |
| §3.2 二级入口 | §3、§5 | 全页面域 | 完整 |
| §5.1 类型发现 | §5.3 | TYPE | 完整 |
| §5.2 核心类型体验 | §5.3、§5.5～5.6 | TYPE、CMP | 完整 |
| §5.3 通用降级 | §5.3、§5.5 | TYPE | 完整 |
| §6.1 导入向导 | §5.4 | IMP | 完整 |
| §6.2 类型识别 | §5.4 | IMP | 完整 |
| §6.3 来源许可 | §5.4 | IMP、GOV | 完整 |
| §6.4 重复检测 | §5.4 | IMP | 完整 |
| §7.1 资产列表 | §5.2 | CAT | 完整 |
| §7.2 资产详情 | §5.5 | DETAIL | 完整 |
| §7.3 比较 | §5.6 | CMP | 完整 |
| §8.1 集合类型 | §5.7 | SET | 完整 |
| §8.2 发布快照 | §4.2、§5.7 | SET | 完整 |
| §9.1 复用决策 | §5.8 | CACHE | 完整 |
| §9.2 缓存治理 | §5.8 | CACHE | 完整 |
| §10.1 三种位置 | §5.5、§5.9 | DETAIL、REMOTE | 完整 |
| §10.2 远程可用性 | §5.9、§8.2 | REMOTE | 完整 |
| §10.3 取回/暂存/恢复 | §5.9、§6.3 | REMOTE | 完整 |
| §10.4 保留与清理 | §5.9 | REMOTE、DEL | 完整 |
| §11.1 Archive 导出 | §5.11 | XCHG | 完整 |
| §11.2 Archive 导入 | §5.12 | XCHG | 完整 |
| §11.3 挂载浏览 | §5.13 | XCHG | 完整 |
| §11.4 Dump | §5.14 | XCHG | 完整 |
| §12.1 删除默认行为 | §5.15 | DEL | 完整 |
| §12.2 删除预演 | §5.15、§6.5 | DEL | 完整 |
| §12.3 软/物理删除 | §5.15、§8.4 | DEL | 完整 |
| §13.1 元数据模板 | §5.16 | GOV | 完整 |
| §13.2 质量状态 | §5.16、§8.3 | GOV | 完整 |
| §13.3 讨论审批审计 | §5.16 | DETAIL、GOV | 完整 |
| §14.1 三类搜索 | §5.17 | CAT、SEC | 完整 |
| §14.2 保存查询 | §5.17、§6.4 | CAT | 完整 |
| §16.1 读接口 | §7 | 各 API 测试域 | 完整 |
| §16.2 写接口 | §7 | 各 API 测试域 | 完整 |
| §17 阶段一 | §10.1 | E2E-001 | 完整 |
| §17 阶段二 | §10.2 | E2E-002 | 完整 |

## 12. 最终验收标准

1. 已安装 Data 插件全部可发现，至少可通用查看和选择。
2. UI 无法静默修改已存储科学内容。
3. 任一资产能说明内容、来源、过程、使用、位置和可用性。
4. 相同数据和等价计算可识别，复用透明、授权且可审计。
5. local、RemoteData、stash、mounted archive 状态清楚。
6. Archive 导入导出和删除均先预演再执行并形成报告。
7. AiiDA 用户获得可恢复 archive，非 AiiDA 用户获得可读 dump。
8. QueryBuilder、文件元数据索引和全文搜索边界明确。
9. 权限覆盖列表、搜索、图谱、文件、导出、下载和任务。
10. 与上篇共用项目、短编号、详情、任务中心和交互语言。

只有两阶段对应范围的测试全部通过，才能声明 STEP2 完整实现。
