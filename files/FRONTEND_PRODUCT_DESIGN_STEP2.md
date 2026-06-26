# AiiDA 实验室科研工作台——数据管理平台设计

> 版本：v1.0  
> 日期：2026-06-27  
> 上篇：[`FRONTEND_PRODUCT_DESIGN.md`](./FRONTEND_PRODUCT_DESIGN.md)  
> 定位：上篇负责“无代码开展实验”，本篇负责“完整管理实验产生和使用的数据”。两篇共同构成同一个 AiiDA 实验室科研工作台。

## 1. 延续关系与设计目标

本篇不建立新的数据模型代替 AiiDA，也不考虑独立的 `provenance/` 子系统。AiiDA storage、ORM、repository、provenance graph、Group、QueryBuilder、archive 和插件体系仍是唯一科研数据底座。

上篇的业务链为：

> 项目 → 实验方案 → 实验批次 → 实验运行 → 结果判读 → 复现与共享

本篇在其中增加贯穿全链路的数据管理闭环：

> 数据进入 → 类型识别与校验 → 编目 → 使用 → 派生 → 比较与复用 → 发布 → 归档 → 保留或安全删除

### 1.1 目标

- 充分使用 AiiDA 原生 Data 类型、repository、metadata、Group、QueryBuilder、caching、archive、dump、RemoteData 和 provenance 能力。
- 让实验室成员以名称、预览和业务关系管理数据，无需理解 UUID、PK、entry point 或 repository 实现。
- 保证科学数据不可静默修改；所有内容变化形成新节点，重要派生关系进入 provenance graph。
- 同时管理本地仓库数据、远程计算数据、外部来源数据和可交换的 AiiDA archive。
- 在删除、迁移、共享和复用前给出确定的影响范围与风险。

### 1.2 非目标

- 不把 AiiDA 改造成通用对象存储或全文搜索引擎。
- 不允许直接编辑已经存储的 Data attributes 或 repository 内容。
- 不使用 extras 伪造科学 provenance。
- 不承诺由 AiiDA 原生提供项目 RBAC、审批、数据分级、全文索引或业务审计；这些由业务后端扩展。

## 2. 数据管理原则

### 2.1 AiiDA 是事实源

- Data 节点、Process 节点、links、attributes 和 repository 内容以 AiiDA storage 为准。
- 业务数据库只保存短编号、权限、审批、收藏、通知、全文索引和展示配置等增强信息。
- 业务索引可重建，不得成为恢复科学数据所必需的唯一信息源。

### 2.2 科学内容不可变

| 信息 | 存储位置 | 存储后是否可改 | 产品规则 |
|---|---|---:|---|
| 科学参数、结构、数组等 | node attributes | 否 | 修改时创建新 Data 节点 |
| 节点文件 | node repository | 否 | 替换文件时创建新 Data 节点 |
| 名称、说明 | label / description | 是 | 记录业务审计 |
| 标签、质量、业务编号 | extras | 是 | 允许受控修改并记录审计 |
| 讨论 | node comments | 是 | 使用 AiiDA 原生 comments |
| 数据来源 | Data source | 存储后随节点冻结 | 导入时填写并校验 |
| 运行输入输出关系 | provenance links | 否 | 只由 AiiDA 合法过程创建 |

“新版本”不是对旧节点覆盖保存，而是：

1. 复制旧数据为一个未存储的新 Data；
2. 用户修改并校验；
3. 通过受 provenance 记录的转换过程生成并存储；
4. 业务层用 `series_id`、版本标签和变更说明聚合展示；
5. 页面始终保留旧版本及其使用记录。

如果仅通过上传形成新节点、没有计算派生关系，系统只能称其为“同系列修订”，不能声称 AiiDA 已证明两者存在科学派生关系。

### 2.3 业务关系和科学关系分离

- “属于项目、被收藏、待审核”属于业务关系，可用 typed `Group`、extras 或业务数据库表示。
- “由某过程生成、被某计算使用”属于科学 provenance，必须使用合法的 AiiDA links。
- 页面用不同线型和说明区分二者，不能把 Group membership 画成计算血缘。

## 3. 产品信息架构扩展

沿用上篇主导航，将“数据”扩展为数据管理平台，不增加第二套顶级导航。

### 3.1 数据首页

- 我的数据：最近创建、最近使用、待补充信息、待判读。
- 项目数据：按项目、实验、数据集和负责人聚合。
- 数据类型：结构、参数、曲线、数组、轨迹、文件、目录、远程数据及插件类型。
- 数据健康：远程失联、缺少来源、归档失败、缓存失效、待清理。
- 快捷操作：导入数据、挂载 archive、创建数据集、查找可复用结果。

### 3.2 二级入口

1. **资产目录**：跨项目查找 Data 和相关 Process。
2. **数据集与集合**：Group 管理、批量操作和发布集合。
3. **导入中心**：文件、目录、archive、远程路径和外部数据库。
4. **交换与归档**：导出、导入、挂载浏览、普通目录 dump。
5. **存储与生命周期**：repository、RemoteData、stash、清理和删除。
6. **数据治理**：元数据规则、质量、来源、权限、审计和统计。

普通成员默认只看到前三项；高风险生命周期操作只对数据管理员开放。

## 4. AiiDA 数据能力完整映射

| AiiDA 能力 | 平台功能 | 用户看到的概念 |
|---|---|---|
| `DataFactory` / `aiida.data` entry points | 动态发现数据类型 | 可导入和使用的数据种类 |
| `Data` attributes | 类型化科学元数据 | 参数、结构、数组维度、单位等 |
| `Data` source | 外部来源登记 | 数据库、URI、许可证、引用信息 |
| node label / description | 人类化说明 | 名称、摘要 |
| node extras | 可变业务元数据 | 短编号、标签、质量、判读状态 |
| node comments | 讨论和记录 | 评论、问题、处理说明 |
| node repository | 文件与目录管理 | 文件浏览、预览、下载、清单 |
| repository hash / node hash | 相同内容识别 | 重复数据提示、完整性验证 |
| `Group` / typed Group | 项目、数据集、发布集合 | 数据集合 |
| `QueryBuilder` | 条件、图关系和聚合查询 | 高级筛选与血缘搜索 |
| incoming / outgoing links | 来源和影响分析 | 谁产生、谁使用 |
| calculation caching | 等价计算复用 | 已有结果、避免重复计算 |
| `RemoteData` | 远程目录引用 | 集群上的数据 |
| retrieve / transfer | 远程文件取回 | 保存到本地数据仓库 |
| stash / unstash | 远程长期保存与恢复 | 暂存、恢复 |
| `Data.export` / export formats | 单数据格式导出 | 导出 CIF、XYZ 等可用格式 |
| archive create/import/migrate | 完整 provenance 交换 | 科研数据包 |
| archive profile | 不导入直接浏览 | 挂载数据包 |
| process/group/profile dump | 普通目录交付 | 给非 AiiDA 用户的数据目录 |
| `delete_nodes` traversal | 安全删除预演 | 删除影响分析 |
| storage maintenance | 管理端健康检查 | 容量、完整性、维护状态 |

## 5. 数据类型中心

### 5.1 类型发现

后端扫描已安装的 `aiida.data` entry points，返回：

- entry point、Python 类型和插件发行包版本；
- attributes schema / constructor schema（类型支持时）；
- 支持的导入格式、导出格式和可视化方式；
- 是否支持比较、摘要、缩略图和全文提取；
- 是否有平台 UI 扩展。

新安装的数据插件无需修改主导航即可被资产选择器、导入中心和详情页发现。

### 5.2 核心类型体验

| 数据族 | 代表类型 | 导入/创建 | 默认展示 | 比较方式 |
|---|---|---|---|---|
| 基础参数 | Int、Float、Str、Bool、List、Dict、EnumData、JsonableData | 表单或 JSON | 可折叠结构、单位 | 值差异 |
| 数组与曲线 | ArrayData、XyData | CSV/TSV/NPY/表单 | 表格、曲线、统计摘要 | 维度、列和曲线叠加 |
| 结构 | StructureData、CifData | CIF/XYZ/POSCAR/构建器 | 3D 结构、组成、晶胞 | 组成、晶格、位点变化 |
| 采样 | KpointsData | 文件或可视化生成 | 路径/网格摘要 | 网格、路径差异 |
| 能带 | BandsData | 过程输出为主 | 能带图、费米能级 | 曲线叠加、关键指标 |
| 轨迹 | TrajectoryData | 文件或过程输出 | 帧播放、时间序列 | 帧数、PBC、统计量 |
| 文件 | SinglefileData | 上传 | 安全预览、元数据 | hash、大小、文本差异 |
| 目录 | FolderData | 目录上传 | 文件树、manifest | 文件树和 hash 差异 |
| 远程数据 | RemoteData / RemoteStashData | 选择 Computer 和路径 | 可访问性、位置、保留状态 | 路径、内容清单（可获取时） |
| 领域插件 | UpfData 及第三方 Data | 插件定义 | 插件 renderer 或通用视图 | 插件 comparator 或元数据差异 |

### 5.3 通用降级规则

未提供前端扩展的自定义 Data 仍必须可用：

- 根据 ORM fields、constructor model 或 ProcessSpec 生成基础表单；
- 显示 label、description、attributes、extras、source 和 repository；
- 提供通用 JSON、文件树和 provenance 视图；
- 不支持的编辑、预览或导出明确标记，不猜测数据含义。

## 6. 数据进入平台

### 6.1 导入向导

统一向导支持五类来源：

1. 本地单文件或多文件；
2. 本地目录；
3. 计算资源上的远程路径；
4. AiiDA archive 文件或 URL；
5. 外部数据库、DOI、URI 或插件连接器。

流程为：

> 选择来源 → 类型识别 → 用户确认 → 元数据与来源补充 → 内容预检 → 重复检测 → 权限确认 → 导入报告

### 6.2 类型识别

- 文件扩展名只能提供候选类型，不能直接决定类型。
- 插件 importer 按置信度给出候选，并显示识别依据。
- 用户必须确认科学类型；无法识别时可作为 `SinglefileData` 或 `FolderData` 导入。
- 结构化导入错误必须定位到具体字段、文件或行。

### 6.3 来源和许可

导入外部数据时支持填写：来源数据库、来源 URI、外部 ID、作者、许可证、版本、引用文献和获取时间，并映射到 Data source 或业务扩展字段。

缺少许可证或来源的数据仍可在受限项目中使用，但不能进入“可公开发布”集合。

### 6.4 重复检测

导入前计算候选内容 hash，并查询相同类型和相同内容的节点：

- 完全相同：推荐复用已有节点，可只加入当前项目 Group。
- 内容相同、来源不同：允许保留独立来源记录，但提示存储与语义影响。
- 名称相同、内容不同：提示创建同系列修订，绝不覆盖旧节点。
- hash 不适用或插件未实现：显示“无法确定”，不能宣称不存在重复。

## 7. 数据资产目录与详情

### 7.1 资产列表

默认列：名称、业务短编号、类型、项目、来源、质量、创建方式、创建时间、存储位置和可用性。

筛选维度包括：

- Data 类型及插件；
- 项目、Group、创建者、来源和时间；
- attributes/extras 中已注册的可查询字段；
- 上游过程类型、使用的 Code/Computer；
- 是否被某项目、实验、数据集或结果使用；
- 本地/远程/归档、可访问/失联/待清理；
- 内容 hash、缓存来源和质量状态。

查询由业务查询 DSL 编译为受限 `QueryBuilder`。repository 文件正文不属于 QueryBuilder 检索范围。

### 7.2 资产详情页

在上篇详情页基础上固定为七个页签：

1. **概览**：名称、类型、摘要、质量、来源、位置和关键属性。
2. **预览**：类型专用 renderer。
3. **来源与影响**：可读因果链、完整图、使用位置和影响对象。
4. **文件**：repository/remote 文件树、manifest、预览、下载和可访问性。
5. **版本与相似项**：同系列修订、相同 hash、缓存来源和差异。
6. **讨论与治理**：comments、判读、标签、审批和审计。
7. **技术信息**：UUID、PK、node type、attributes、extras、source、hash。

### 7.3 比较

- 比较前验证类型是否兼容。
- 核心类型使用专用比较器；通用类型比较 attributes、repository manifest 和 provenance 摘要。
- 比较结果注明哪些是科学内容差异、哪些只是 extras/label 差异。
- 可以从差异页选择一个版本作为新实验输入，但不能“合并覆盖”已存储节点。

## 8. 数据集与集合

数据集使用 typed `Group` 表示成员集合，业务后端补充负责人、用途、质量门槛、审批状态、发布日期和短编号。

### 8.1 集合类型

- 项目数据集：项目内持续变化的工作集合。
- 实验批次：某次参数扫描的输入或结果集合。
- 候选数据集：用于筛选和判读。
- 发布数据集：冻结成员清单，准备共享或归档。
- 参考数据集：被模板或多个项目复用。

### 8.2 发布快照

Group membership 本身可以变化，因此“发布数据集”必须生成不可歧义的发布快照：

- 固定成员 UUID 清单及每个节点 hash；
- 固定选择条件和生成时间；
- 记录创建人、批准人、许可和版本说明；
- 生成 archive 或 dump 后保存校验信息；
- 后续增删成员必须创建新发布版本。

## 9. 缓存与数据复用

### 9.1 提交前复用决策

实验预检增加“已有结果”步骤：

- 根据流程、输入内容和相关运行配置判断是否存在等价可缓存计算；
- 显示缓存来源运行、完成时间、Code/Computer、结果质量和判读状态；
- 用户可选择“复用已有结果”或“仍然重新计算”；
- 失败、未完成、插件不可加载或标记为无效缓存的节点不能作为缓存来源。

### 9.2 缓存治理

- 数据管理员可将可疑运行标记为不可作为缓存来源。
- 详情页显示 `cached_from`，但对普通用户解释为“复用了哪次已验证计算”。
- 缓存节省的是计算，不保证减少 provenance 节点或存储空间；统计中分开计算“节省计算量”和“新增数据量”。
- 任何缓存命中都不能跳过结果质量和权限检查。

## 10. Repository、远程数据与存储生命周期

### 10.1 三种位置状态

| 状态 | 含义 | 允许操作 |
|---|---|---|
| 本地保存 | 内容在 AiiDA repository | 预览、下载、导出、归档 |
| 远程引用 | `RemoteData` 指向 Computer 路径 | 检查、浏览、取回、暂存、清理 |
| 归档挂载 | 内容位于 archive profile | 只读浏览、选择导入 |

同一运行可能同时存在远程工作目录和本地 retrieved 数据，页面必须分别显示，不能合并成一个“文件”状态。

### 10.2 远程可用性

- 定期检查 Computer 是否启用、认证是否可用、路径是否存在。
- 远程检查结果带检查时间；未知不能显示为可用。
- 失联分为：资源不可连接、认证失败、路径不存在和权限不足。
- 依赖远程数据的新实验提交前必须再次检查。

### 10.3 取回、暂存与恢复

- 取回：通过 TransferCalculation 等受追溯过程将远程内容变为本地 `FolderData`。
- 暂存：使用 AiiDA stash 能力将指定文件保存到持久远程位置。
- 恢复：从 stash 恢复到目标资源，记录来源、目标和执行状态。
- 用户以文件选择器配置，不接触复制列表的底层元组格式。

### 10.4 保留与清理

每个项目定义默认策略：远程工作目录保留天数、必须取回的文件、必须 stash 的文件、允许自动清理的条件。

清理前展示：

- 哪些文件仅存在于远程；
- 是否已经取回或 stash；
- 哪些运行可能依赖该 RemoteData；
- 清理后哪些调试、重启或复现能力会失去。

## 11. 数据交换、归档和普通目录交付

### 11.1 Archive 导出

用户选择最终结果、实验批次或发布数据集后，系统先执行 test-run，展示：节点数、Group、Computer、用户、comments、logs、repository 大小和图遍历范围。

导出策略提供：

- 完整复现：包含默认完整 provenance。
- 结果共享：保留结果及必要来源，减少无关内容。
- 自定义：仅数据管理员可修改 traversal rules，并显示一致性风险。

### 11.2 Archive 导入

导入流程：

> 上传/URL → 校验文件 → 查看 archive 信息 → 版本迁移预览 → import test-run → 重复与合并策略 → 正式导入 → 导入报告

必须显示：

- archive 版本和创建信息；
- 节点、链接、Group、用户、Computer、日志、comments 和 repository 统计；
- UUID 已存在对象；
- extras/comments 的合并模式；
- 将新增、更新和跳过的对象数量。

### 11.3 挂载浏览

对大型或不确定的 archive，管理员可以建立只读 archive profile：

- 在不写入主 profile 的情况下浏览和查询；
- 将其来源明确标为“外部归档”；
- 选择少量对象后再执行受控导入；
- 挂载 profile 不参与生产实验提交。

### 11.4 普通目录 Dump

为不使用 AiiDA 的协作者提供：

- process dump：按工作流层级导出输入、输出和元数据；
- group dump：导出项目或发布数据集；
- profile dump：管理员执行完整或筛选后的镜像；
- 增量 dump：显示上次时间、新增、变化、缺失和清理计划。

Dump 是可读交付物，不等价于可完整恢复 provenance 的 archive。页面必须说明两者区别。

## 12. 安全删除与保留策略

### 12.1 默认行为

- 普通成员不能物理删除已存储节点，只能从项目/数据集移除或标记不再使用。
- 数据管理员可以发起删除申请；重要项目需要负责人批准。
- 删除前建议先归档；没有备份时显示不可恢复警告。

### 12.2 删除预演

所有删除必须先调用 `delete_nodes(..., dry_run=True)`：

1. 展示将直接删除的对象；
2. 展示因 provenance 一致性连带删除的对象；
3. 展示会失去来源信息但可能保留的数据；
4. 按项目、类型、运行和存储大小汇总影响；
5. 要求用户确认 traversal 规则和最终数量。

正式删除使用预演生成的一次性确认令牌；如果图已变化，令牌失效并重新预演。

### 12.3 软状态与物理删除

“排除、无效、过期、隐藏”均使用 extras 或业务状态，不等于物理删除。只有明确释放 storage 且接受 provenance 影响时才使用物理删除。

## 13. 元数据、质量与数据治理

### 13.1 元数据模板

按 Data 类型和项目定义：必填字段、单位、枚举、格式、来源要求、许可要求和质量规则。

- 科学内容写入 Data attributes，并在存储前完成校验。
- 可变治理信息写入命名空间化 extras，例如 `lab.quality.status`。
- 不修改第三方插件拥有的 attributes/extras 键。
- schema 升级不回写历史科学内容；通过视图兼容或生成新节点迁移。

### 13.2 质量状态

数据质量使用：`未检查 / 自动检查通过 / 待人工确认 / 可用 / 存疑 / 排除`。

质量页必须区分：

- 插件校验：数据结构是否合法；
- 自动质量规则：是否满足实验室阈值；
- 人工判读：科研人员的结论；
- provenance 完整性：来源是否完整；
- 可访问性：文件或远程路径是否可读取。

这些状态互不替代，避免用一个“质量分”掩盖不同问题。

### 13.3 讨论、审批和审计

- 普通讨论优先使用 AiiDA node comments，随 archive 交换。
- 评论附件、审批流、权限变化和高风险操作由业务后端保存。
- 修改 label、description、extras、Group membership、质量和发布状态都记录操作者、前后值、时间和原因。
- 审计记录不可用 extras 自己实现，避免操作者同时修改内容和审计证据。

## 14. 搜索与发现

### 14.1 三类搜索

1. **结构化搜索**：由 QueryBuilder 查询实体字段、attributes、extras、Group 和图关系。
2. **文件元数据搜索**：文件名、路径、大小、MIME 和 manifest，由业务索引查询。
3. **文件内容搜索**：对允许索引的文本、报告和日志建立独立全文索引。

搜索结果标明命中的字段和索引更新时间。全文索引不可用时，不影响 AiiDA 结构化查询。

### 14.2 保存查询

- 用户可保存筛选条件为“动态集合视图”。
- 动态查询不是 Group；只有用户执行“保存为数据集”时才将当前结果写入 Group。
- 保存查询记录 DSL 和 schema 版本，不直接保存未经校验的 QueryBuilder JSON。

## 15. 权限与安全边界

AiiDA 本身不是多租户数据权限系统，因此业务后端必须在每次读取和操作时执行项目级授权。

- 列表、搜索、图查询、文件下载、archive 和 dump 都必须应用同一授权策略。
- 禁止通过 UUID 猜测绕过项目权限。
- repository 文件采用短时授权下载，不暴露底层文件系统路径。
- Computer 认证信息、transport 密钥和远程环境变量永不返回前端。
- archive 导出前执行敏感字段、日志、文件和许可证检查。
- 自然语言搜索只生成受限业务 DSL，不能直接执行任意 QueryBuilder 或 Python。

## 16. 业务后端接口分层

### 16.1 读接口

- `GET /data/catalog`：资产目录与游标分页。
- `GET /data/{short_id}`：聚合详情。
- `GET /data/{short_id}/lineage`：折叠或展开的来源与影响。
- `GET /data/{short_id}/repository`：文件树与 manifest。
- `GET /data/{short_id}/similar`：同 hash、同系列和可比较对象。
- `POST /data/search`：受控业务查询 DSL。
- `GET /data-types`：Data entry points 与 UI 能力。
- `GET /datasets/{short_id}`：Group + 发布元数据。

### 16.2 写接口

- `POST /imports`：启动文件、目录、远程或外部来源导入。
- `POST /imports/archive/plan`、`POST /imports/archive/execute`：归档预演和执行。
- `POST /exports/archive/plan`、`POST /exports/archive/execute`：归档预演和执行。
- `POST /dumps/plan`、`POST /dumps/execute`：普通目录交付。
- `POST /data/{short_id}/revisions`：创建未存储修订草稿。
- `POST /datasets`、`POST /datasets/{short_id}/releases`：集合与发布快照。
- `POST /remote-data/{short_id}/retrieve|stash|restore|clean`：远程生命周期操作。
- `POST /deletions/plan`、`POST /deletions/execute`：删除预演与确认。

所有长任务返回 operation ID，由统一任务中心展示进度、日志摘要、结果和失败恢复方式。所有写接口使用幂等键。

## 17. 两阶段实现计划

设计范围以上述全部章节为准，实施拆为两个阶段，不删减最终目标。

### 阶段一：数据管理基础闭环

目标：让实验室能安全地把数据放进 AiiDA、找到、理解、使用和交付。

1. DataFactory 类型发现和通用降级视图。
2. 文件/目录导入，覆盖 StructureData、CifData、Dict、ArrayData、XyData、SinglefileData、FolderData。
3. 来源信息、元数据模板、重复检测和不可变修订流程。
4. 资产目录、结构化 QueryBuilder 搜索、详情七页签。
5. repository 文件树、预览、下载和 manifest。
6. Group 数据集、发布快照和批量加入实验。
7. 专用结构/曲线/数组/文件预览与比较。
8. archive 导出 test-run、执行和报告。
9. process/group dump。
10. 删除 dry-run 和高风险确认。
11. comments、extras 质量状态和业务审计。

阶段一验收闭环：

> 导入一个结构文件 → 自动识别并确认类型 → 补充来源 → 检测重复 → 加入项目数据集 → 用作实验输入 → 查看派生结果 → 比较 → 发布集合 → 导出 archive 和普通目录 → 删除前看到完整影响

### 阶段二：高级治理与规模化

目标：管理跨资源、跨项目和大规模运行产生的数据，并显著减少重复计算。

1. RemoteData 可访问性、浏览、retrieve、transfer、stash、restore 和清理策略。
2. calculation caching 命中解释、复用决策、缓存失效治理和节省统计。
3. archive 导入、迁移、合并策略和只读 archive profile 挂载。
4. profile dump、增量 dump 和交付镜像管理。
5. 插件 Data importer/exporter/renderer/comparator 完整扩展协议。
6. 文件元数据索引和授权范围内的全文检索。
7. 动态保存查询、跨项目数据发现和规模化聚合统计。
8. 数据保留策略、远程失效告警、容量预测和生命周期自动化。
9. 发布审批、许可证检查、敏感数据检查和跨实验室共享。
10. storage 健康、repository 完整性和管理端维护面板。

阶段二验收闭环：

> 发现一次与待提交实验等价的历史计算 → 验证缓存来源和质量后复用 → 检查远程数据并取回关键文件 → 将大文件 stash → 挂载外部 archive 预览 → 选择性导入 → 发布跨项目数据集 → 按策略清理远程目录且不破坏可复现性

## 18. 总体验收标准

完成两个阶段后，平台必须满足：

1. 已安装的 AiiDA Data 插件均可被发现，至少具备通用查看和选择能力。
2. 用户无法通过界面静默修改已存储科学内容。
3. 任一数据都能说明内容、来源、创建过程、使用位置、存储位置和可访问状态。
4. 相同数据和等价计算可被识别，但复用决策透明且可审计。
5. 本地 repository、RemoteData、stash 和 archive 的差异对用户清晰可见。
6. archive 导入导出和节点删除均先预演，再执行，并产生完整报告。
7. AiiDA 用户可以获得完整 provenance archive，非 AiiDA 用户可以获得可读 dump。
8. QueryBuilder 搜索、文件索引和全文搜索边界清楚，不夸大任何一种能力。
9. 项目权限覆盖列表、图谱、文件、导出和后台任务，不存在 UUID 越权入口。
10. 数据管理与上篇实验工作台使用同一项目、短编号、数据详情、任务中心和交互语言。

达到这些标准，才表示产品不仅“用 AiiDA 跑实验”，也真正发挥了 AiiDA 的数据管理能力。
