# AiiDA 实验室科研工作台——数据管理平台测试用例（STEP2）

> 版本：v1.0  
> 日期：2026-06-27  
> 设计：[`FRONTEND_PRODUCT_DESIGN_STEP2.md`](./FRONTEND_PRODUCT_DESIGN_STEP2.md)  
> PRD：[`FRONTEND_PRODUCT_PRD_STEP2.md`](./FRONTEND_PRODUCT_PRD_STEP2.md)  
> 格式：Given–When–Then

## 1. 测试策略

| 层 | 工具 | 证明内容 |
|---|---|---|
| AiiDA/服务单元 | pytest | hash、不可变、links、Group、cache、archive、delete traversal |
| API 集成 | pytest + httpx + 临时 profile | 权限、接口、任务、审计、状态和错误 |
| 前端组件 | Vitest + Testing Library | renderer、比较器、表单、状态、危险预览 |
| E2E | Playwright + 真实临时 AiiDA profile | 24 页面关键链路和两阶段闭环 |
| 运维/安全 | pytest + 集成环境 | RemoteData、SSRF、文件安全、storage health |

约束：

- 不 mock AiiDA ORM、repository、QueryBuilder、links、Group、archive 和 delete traversal。
- RemoteData 用隔离测试 Computer/Transport；不能连接外部生产资源。
- 每条 Then 必须断言 HTTP/DOM/AiiDA storage/文件/审计之一。
- 编号：`TC-S2-<域>-NNN`；P0 为阶段门槛，P1 为完整业务，P2 为健壮性。

## 2. 事实源、不可变与关系边界（CORE）

### TC-S2-CORE-001 已存储 attributes 不可修改（P0）
- **Given** StructureData 已存储并作为运行输入
- **When** 用户尝试通过修订界面修改晶胞
- **Then** 原节点 attributes 不变，系统创建新 Data 草稿/节点

### TC-S2-CORE-002 Repository 不可覆盖（P0）
- **Given** SinglefileData 已存储且文件 hash 为 H1
- **When** 用户上传替换文件
- **Then** 原 repository 和 H1 不变，新内容进入新节点

### TC-S2-CORE-003 科学派生使用合法 links（P0）
- **Given** 转换过程从 Data A 产生 Data B
- **When** 查询 AiiDA provenance
- **Then** 存在 Process 和合法 INPUT/CREATE links，不以 extras 代替派生关系

### TC-S2-CORE-004 业务关系不冒充 provenance（P1）
- **Given** Data A 被加入项目 Group 和收藏
- **When** 打开来源图
- **Then** Group/收藏使用业务样式或独立区域，不显示为计算输入输出边

### TC-S2-CORE-005 业务索引可重建（P1）
- **Given** AiiDA 节点完整但短编号读模型丢失
- **When** 管理员执行索引重建
- **Then** 科学数据无需业务库即可恢复，重建后对象重新可检索

## 3. 数据首页与权限聚合（DASH）

### TC-S2-DASH-001 首页卡片完整（P1）
- **Given** 用户有最近数据、待补信息、待判读和健康异常
- **When** 打开数据首页
- **Then** 对应计数、趋势、异常级别和快捷动作全部显示

### TC-S2-DASH-002 卡片联动筛选（P1）
- **Given** “远程失联”计数为 3
- **When** 点击该卡片
- **Then** 跳转目录/生命周期页并显示等价筛选条件和 3 条结果

### TC-S2-DASH-003 聚合权限隔离（P0）
- **Given** 用户只属于项目 A，项目 B 有 20 条异常数据
- **When** 请求首页聚合
- **Then** 计数和趋势均不包含项目 B

## 4. 数据类型中心（TYPE）

### TC-S2-TYPE-001 动态发现 entry points（P0）
- **Given** 安装 core Data 与第三方自定义 Data 插件
- **When** 刷新类型中心
- **Then** 返回 entry point、类、发行包版本和能力，主导航无需改动

### TC-S2-TYPE-002 Schema 能力展示（P1）
- **Given** Data 类型提供 constructor/attributes schema
- **When** 打开类型详情
- **Then** 展示字段、类型、必填、默认值、单位和校验规则

### TC-S2-TYPE-003 核心类型 renderer 注册（P0）
- **Given** 存在 Dict、Array、Xy、Structure、Kpoints、Bands、Trajectory、Singlefile、Folder
- **When** 分别打开预览
- **Then** 每种类型使用约定 renderer 且无类型错误

### TC-S2-TYPE-004 未知插件通用降级（P0）
- **Given** 自定义 Data 没有 UI 扩展
- **When** 打开创建/详情/选择器
- **Then** 可用通用 schema、JSON、文件和 provenance 视图完成基本操作

### TC-S2-TYPE-005 插件加载失败（P2）
- **Given** entry point 存在但 Python 类无法加载
- **When** 类型注册表刷新
- **Then** 管理员看到兼容错误，普通用户只看到类型暂不可用且系统其他类型正常

## 5. 数据导入（IMP）

### TC-S2-IMP-001 五类来源入口（P0）
- **Given** 用户有导入权限
- **When** 打开导入向导
- **Then** 显示文件/目录、远程路径、Archive、外部数据库/URI 五类来源及权限状态

### TC-S2-IMP-002 扩展名仅作为候选（P0）
- **Given** 上传扩展名为 `.xyz` 的歧义文件
- **When** 运行类型识别
- **Then** 返回带置信度和依据的候选，未经确认不存储节点

### TC-S2-IMP-003 无法识别降级（P1）
- **Given** 文件没有可用 importer
- **When** 用户确认降级导入
- **Then** 创建 SinglefileData；目录创建 FolderData；报告标记未识别

### TC-S2-IMP-004 结构化错误定位（P1）
- **Given** CIF 第 18 行晶胞字段非法
- **When** 执行预检
- **Then** 返回文件、行、字段和原因，不产生 AiiDA 节点

### TC-S2-IMP-005 来源与许可（P0）
- **Given** 外部数据包含 URI、外部 ID、作者、许可证、版本和引用
- **When** 导入成功
- **Then** Data source/业务扩展保存对应字段，详情正确展示

### TC-S2-IMP-006 缺许可限制发布（P0）
- **Given** 数据缺少来源或许可证
- **When** 在受限项目使用并尝试加入公开发布集合
- **Then** 项目内使用允许，公开发布被阻断并给出补充要求

### TC-S2-IMP-007 完全相同推荐复用（P0）
- **Given** 项目可访问相同类型、相同内容 hash 的已有节点
- **When** 再次导入
- **Then** 推荐复用已有节点并仅加入项目 Group，不创建重复节点

### TC-S2-IMP-008 相同内容不同来源（P1）
- **Given** 内容 hash 相同但来源/许可不同
- **When** 用户选择保留独立来源记录
- **Then** 创建或关联独立来源语义并提示存储影响，不声称来源相同

### TC-S2-IMP-009 同名不同内容（P0）
- **Given** 已存在名称相同、内容 hash 不同的数据
- **When** 导入新内容
- **Then** 创建同系列修订，不覆盖旧节点和旧使用记录

### TC-S2-IMP-010 Hash 不可用（P1）
- **Given** 插件类型无法计算稳定 hash
- **When** 执行重复检测
- **Then** 显示“无法确定”，不显示“无重复”

### TC-S2-IMP-011 幂等导入与任务（P0）
- **Given** 相同用户用同一幂等键提交同一文件两次
- **When** 两次请求完成
- **Then** 返回同一 operation/result，不创建两个 Data 节点

## 6. 资产目录、搜索和保存查询（CAT）

### TC-S2-CAT-001 默认字段（P1）
- **Given** 目录中存在本地、远程和归档资产
- **When** 渲染资产列表
- **Then** 显示名称、短编号、类型、项目、来源、质量、创建、位置和可用性

### TC-S2-CAT-002 游标分页（P0）
- **Given** 用户可见 10,000 条资产
- **When** 请求每页 50 条并翻页
- **Then** 后端只返回窗口和 next cursor，无重复/遗漏，前端不全量拉取

### TC-S2-CAT-003 QueryBuilder 结构化筛选（P0）
- **Given** 数据具有不同 attributes、extras、Group 和上游 Code
- **When** 提交组合筛选
- **Then** 受限 DSL 编译为 QueryBuilder 并仅返回匹配授权对象

### TC-S2-CAT-004 文件元数据搜索（P1）
- **Given** manifest 索引包含文件名、路径、大小和 MIME
- **When** 搜索路径/文件名
- **Then** 返回命中字段及索引时间，不把 repository 正文当数据库字段查询

### TC-S2-CAT-005 全文搜索边界（P1）
- **Given** 仅部分报告允许全文索引
- **When** 搜索正文关键词
- **Then** 只返回授权且可索引内容，并标明索引新鲜度

### TC-S2-CAT-006 保存动态查询（P1）
- **Given** 用户完成复杂筛选
- **When** 保存查询
- **Then** 保存受控 DSL 和 schema version，不创建 Group、不保存任意 QueryBuilder JSON

### TC-S2-CAT-007 固定为数据集（P1）
- **Given** 动态查询当前返回 12 个对象
- **When** 用户选择“保存为数据集”
- **Then** 创建 typed Group 并固定当前成员，后续查询变化不自动改成员

## 7. 数据详情七页签与文件（DETAIL）

### TC-S2-DETAIL-001 七页签完整（P0）
- **Given** 任意授权 Data
- **When** 打开详情
- **Then** 概览、预览、来源与影响、文件、版本与相似项、讨论与治理、技术信息均可用

### TC-S2-DETAIL-002 技术标识渐进披露（P1）
- **Given** 用户打开概览
- **When** 未展开技术信息
- **Then** 主页面仅显示名称和短编号；UUID/PK 只在技术页出现

### TC-S2-DETAIL-003 完整 provenance 与边语义（P0）
- **Given** 图中存在 INPUT_CALC、INPUT_WORK、CREATE、RETURN、CALL_CALC、CALL_WORK
- **When** 查看来源与影响
- **Then** 方向和“使用/生成/引用返回/调用”文案正确，业务 Group 关系不混入科学边

### TC-S2-DETAIL-004 大图增量展开（P1）
- **Given** 上游子图超过节点限制
- **When** 首次打开并展开一个折叠节点
- **Then** 首屏聚合，展开只加载新分支且页面保持可交互

### TC-S2-DETAIL-005 Repository 文件树（P0）
- **Given** FolderData 含嵌套文件
- **When** 打开文件页
- **Then** 显示层级、manifest、MIME、大小和 hash，可下载授权文件

### TC-S2-DETAIL-006 危险预览隔离（P0）
- **Given** repository 包含 HTML/脚本/可执行文件
- **When** 用户点击预览
- **Then** 文件不在同源执行，仅提供安全摘要或附件下载

### TC-S2-DETAIL-007 三种位置分区（P1）
- **Given** 同一运行有 RemoteData、retrieved FolderData 和 mounted archive 引用
- **When** 查看文件页
- **Then** 三者分别显示位置、可用性和允许操作，不合并状态

### TC-S2-DETAIL-008 相似项分类（P1）
- **Given** 存在 same hash、series、cache source 和 same name 对象
- **When** 打开版本与相似项
- **Then** 四类分别展示并可比较

### TC-S2-DETAIL-009 Comments 与审计（P1）
- **Given** 用户添加评论并修改质量标签
- **When** 刷新治理页
- **Then** 评论存在于 AiiDA comments，质量在 namespaced extras，业务审计记录前后值

## 8. 比较（CMP）

### TC-S2-CMP-001 类型兼容校验（P0）
- **Given** 选择 StructureData 与 BandsData
- **When** 发起比较
- **Then** 系统拒绝并解释不兼容，不修改对象

### TC-S2-CMP-002 Structure 专用比较（P1）
- **Given** 两个结构在晶胞和位点上不同
- **When** 比较
- **Then** 展示组成、晶格、位点差异和 3D 对照

### TC-S2-CMP-003 Bands/Xy/Array 比较（P1）
- **Given** 同类型曲线或数组具有不同维度/值
- **When** 比较
- **Then** 展示维度、列、单位、统计和曲线叠加

### TC-S2-CMP-004 科学与业务差异分离（P0）
- **Given** 两节点科学内容相同但 label/extras 不同
- **When** 比较
- **Then** 科学内容显示相同，业务元数据差异单独列出

### TC-S2-CMP-005 不可合并覆盖（P0）
- **Given** 用户从差异页选择一个版本作为新输入
- **When** 发起实验
- **Then** 引用所选既有节点，不提供覆盖或合并原节点动作

## 9. 数据集与发布（SET）

### TC-S2-SET-001 五类集合（P1）
- **Given** 用户创建项目、批次、候选、发布和参考数据集
- **When** 查看数据集列表
- **Then** 类型、项目、用途和允许动作符合各集合定义

### TC-S2-SET-002 发布快照冻结（P0）
- **Given** Group 有 5 个成员
- **When** 创建发布 v1
- **Then** 保存 5 个 UUID/hash、selection、创建/审批/许可和版本说明

### TC-S2-SET-003 Group 变化不修改旧发布（P0）
- **Given** 发布 v1 后 Group 增加一个成员
- **When** 查看 v1 并再次发布
- **Then** v1 仍为 5 个成员，新发布 v2 为 6 个成员

### TC-S2-SET-004 质量门槛（P1）
- **Given** 数据集要求所有成员质量可用，其中一项存疑
- **When** 发起发布
- **Then** 发布被阻断并定位问题成员

### TC-S2-SET-005 发布交付校验（P1）
- **Given** 发布同时生成 archive 和 dump
- **When** 任务完成
- **Then** 发布记录保存两类 checksum、任务和下载信息

## 10. 缓存与复用（CACHE）

### TC-S2-CACHE-001 等价计算候选（P0）
- **Given** 流程、输入内容和相关运行配置完全等价
- **When** 实验预检
- **Then** 返回缓存来源、时间、Code/Computer、质量和判读

### TC-S2-CACHE-002 无效来源排除（P0）
- **Given** 候选运行失败、未完成、插件不可加载或 invalid cache
- **When** 查询缓存候选
- **Then** 该运行不作为可复用来源并显示排除原因

### TC-S2-CACHE-003 权限和质量不因缓存跳过（P0）
- **Given** 等价结果属于未授权项目或质量为排除
- **When** 当前用户预检
- **Then** 不允许复用且不泄露未授权对象

### TC-S2-CACHE-004 复用来源透明（P1）
- **Given** 用户选择复用有效缓存
- **When** 新运行生成
- **Then** 详情显示业务化 cache source，provenance 独立且可追踪

### TC-S2-CACHE-005 节省统计分离（P1）
- **Given** 缓存节省计算但产生新 provenance 节点
- **When** 查看统计
- **Then** 分别展示节省计算量和新增数据量，不声称节省相同存储

## 11. RemoteData 与生命周期（REMOTE）

### TC-S2-REMOTE-001 可用性五类错误（P0）
- **Given** 测试资源分别模拟不可连接、认证失败、路径缺失、权限不足和成功
- **When** 执行 check
- **Then** 返回对应状态、检查时间和安全建议，未知不显示可用

### TC-S2-REMOTE-002 提交前重新检查（P0）
- **Given** RemoteData 上次检查可用但当前路径已删除
- **When** 用作新实验输入
- **Then** 提交前检查失败并阻止提交

### TC-S2-REMOTE-003 Retrieve 形成 provenance（P0）
- **Given** RemoteData 路径可读取
- **When** 用户选择取回文件
- **Then** 通过 TransferCalculation 等过程生成本地 FolderData，并有合法 links

### TC-S2-REMOTE-004 Stash 与 Restore（P1）
- **Given** 运行远程目录含需长期保存文件
- **When** stash 后 restore 到目标资源
- **Then** 状态、来源、目标、文件清单和执行过程均可追踪

### TC-S2-REMOTE-005 用户不编辑底层复制元组（P1）
- **Given** 用户配置 retrieve/stash
- **When** 打开配置表单
- **Then** 使用文件选择器和业务字段，前端不要求输入 AiiDA 复制列表元组

### TC-S2-REMOTE-006 清理影响预演（P0）
- **Given** 一些文件仅远程存在且被重启流程依赖
- **When** 用户发起 clean
- **Then** 展示仅远程文件、取回/stash 状态、依赖和将失去的能力，未经确认不清理

### TC-S2-REMOTE-007 保留策略自动化（P1）
- **Given** 项目设置保留 30 天且必须取回指定输出
- **When** 目录到期但必需输出未取回
- **Then** 自动清理不执行并生成治理任务

### TC-S2-REMOTE-008 Remote 与 Retrieved 分离（P1）
- **Given** 同一 CalcJob 有 remote_folder 和 retrieved_folder
- **When** 查看存储状态
- **Then** 分别显示远程引用和本地保存，不能互相替代

## 12. Archive、挂载和 Dump（XCHG）

### TC-S2-XCHG-001 Archive 导出真实预演（P0）
- **Given** 选择具有多层 provenance 的最终结果
- **When** 执行完整复现 test-run
- **Then** 节点、links、Group、Computer、user、comments、logs、repository 统计与 AiiDA traversal 一致

### TC-S2-XCHG-002 三种导出策略（P1）
- **Given** 用户分别选择完整复现、结果共享和自定义
- **When** 预演
- **Then** 遍历规则和风险不同；非管理员不能自定义 rules

### TC-S2-XCHG-003 Archive SHA-256 和下载（P0）
- **Given** 导出任务成功
- **When** 下载并重新计算 SHA-256
- **Then** checksum 一致，API 不暴露服务器路径

### TC-S2-XCHG-004 Archive info 与迁移预览（P0）
- **Given** 上传旧版本有效 archive
- **When** 进入导入预演
- **Then** 展示版本、实体统计和迁移计划，尚未写入主 profile

### TC-S2-XCHG-005 冲突与合并模式（P1）
- **Given** archive UUID 已存在且 comments/extras 不同
- **When** 选择合并模式并执行 test-run
- **Then** 报告新增、更新、跳过及 comments/extras 处理结果

### TC-S2-XCHG-006 Archive 挂载只读（P0）
- **Given** 管理员挂载大型 archive
- **When** 浏览、查询并尝试修改/用于生产提交
- **Then** 浏览查询成功，修改和直接提交被禁止，对象标识外部归档

### TC-S2-XCHG-007 选择性导入 mounted 对象（P1）
- **Given** mounted archive 中选择 3 个结果
- **When** 生成并执行导入计划
- **Then** 只按 traversal/选择策略导入授权对象并生成报告

### TC-S2-XCHG-008 Process/Group Dump（P0）
- **Given** 流程和数据集含嵌套节点与文件
- **When** 分别 dump
- **Then** 目录层级、输入输出、文件、元数据和 tracking log 完整

### TC-S2-XCHG-009 Profile 增量 Dump（P1）
- **Given** profile 已 dump，之后新增、修改业务元数据和删除对象
- **When** 执行增量 dump
- **Then** 报告新增、变化、缺失和清理计划，不重复无变化内容

### TC-S2-XCHG-010 Dump 与 Archive 文案（P1）
- **Given** 用户进入交换中心
- **When** 比较两种交付方式
- **Then** 明确 Archive 可恢复 provenance，Dump 仅为可读目录

## 13. 安全删除（DEL）

### TC-S2-DEL-001 普通成员不可物理删除（P0）
- **Given** 研究成员拥有项目数据
- **When** 请求物理删除
- **Then** 返回 403；可从工作 Group 移除或标记排除

### TC-S2-DEL-002 真实 dry-run traversal（P0）
- **Given** 待删除节点具有上下游和调用关系
- **When** 创建删除计划
- **Then** 使用 delete_nodes dry-run 返回直接、连带、失去来源对象及项目/类型/大小汇总

### TC-S2-DEL-003 无备份警告与审批（P0）
- **Given** 重要项目数据无 archive 备份
- **When** 数据管理员发起删除
- **Then** 显示不可恢复警告并进入负责人审批，未批准不能执行

### TC-S2-DEL-004 图变化令牌失效（P0）
- **Given** 删除计划生成 token 后 provenance 图发生变化
- **When** 使用旧 token 执行
- **Then** 拒绝执行并要求重新预演

### TC-S2-DEL-005 一次性令牌（P1）
- **Given** 删除 token 已成功使用或过期
- **When** 再次使用
- **Then** 请求被拒绝且不会重复删除

### TC-S2-DEL-006 软状态不删除节点（P1）
- **Given** 数据被标记过期、隐藏或排除
- **When** 查询 AiiDA storage 和 provenance
- **Then** 节点和 links 仍存在，仅业务/extras 状态变化并有审计

## 14. 元数据、质量、讨论与审计（GOV）

### TC-S2-GOV-001 Schema 字段校验（P0）
- **Given** 类型模板要求单位、枚举、来源和许可证
- **When** 数据缺少字段或格式错误
- **Then** 存储/发布前定位具体字段并阻止相应动作

### TC-S2-GOV-002 Schema 升级不回写历史（P0）
- **Given** metadata schema 从 v1 升级到 v2
- **When** 查看 v1 历史数据
- **Then** 原 attributes 不变，通过兼容视图展示或显式迁移生成新节点

### TC-S2-GOV-003 第三方命名空间保护（P1）
- **Given** 插件拥有 attributes/extras 键
- **When** 平台写质量和标签
- **Then** 仅写平台命名空间，不覆盖插件键

### TC-S2-GOV-004 质量五维独立（P0）
- **Given** 插件校验通过、自动规则 warning、人工可用、provenance incomplete、文件 unavailable
- **When** 查看质量页
- **Then** 五维分别显示，不被单一总分掩盖

### TC-S2-GOV-005 Comments 随 Archive（P1）
- **Given** 节点包含 AiiDA comments
- **When** 导出并导入包含 comments 的 archive
- **Then** comments 按选择策略保留，作者和时间可追踪

### TC-S2-GOV-006 审计不可由 extras 替代（P0）
- **Given** 用户修改 label、extras、Group membership、质量和发布状态
- **When** 查询审计
- **Then** 独立业务审计记录 actor/before/after/time/reason，修改 extras 不可删除审计

### TC-S2-GOV-007 高风险权限（P0）
- **Given** 普通成员尝试修改 schema、审批、删除或 storage 维护
- **When** 调用 UI/API
- **Then** UI 不展示入口且 API 返回 403

## 15. 安全与非功能（SEC）

### TC-S2-SEC-001 UUID/PK 越权（P0）
- **Given** 用户知道未授权对象 UUID、PK 或短编号
- **When** 访问详情、图谱、文件、搜索、导出或任务
- **Then** 返回 403/防枚举 404且无元数据泄露

### TC-S2-SEC-002 下载令牌隔离（P0）
- **Given** 用户 A 获得下载令牌
- **When** 用户 B 使用或令牌过期
- **Then** 拒绝下载；有效用户只能下载绑定对象和用途

### TC-S2-SEC-003 Archive URL SSRF（P0）
- **Given** 用户提交 file、内网地址、非 HTTP 协议或重定向到内网的 URL
- **When** 创建远程 Archive 导入
- **Then** 后端按 allowlist/网络策略拒绝，不访问受保护地址

### TC-S2-SEC-004 压缩炸弹与路径穿越（P0）
- **Given** Archive/目录上传包含超限压缩比或 `../` 路径
- **When** 校验导入
- **Then** 在写入 repository 前拒绝并记录安全事件

### TC-S2-SEC-005 凭据不出后端（P0）
- **Given** Computer AuthInfo 含密钥和环境配置
- **When** 查询 RemoteData、Computer、任务日志和错误
- **Then** 响应不包含密码、密钥、服务器路径或机密环境变量

### TC-S2-SEC-006 大图和大列表限制（P1）
- **Given** 查询可能返回百万节点
- **When** 请求目录或 provenance 图
- **Then** 强制游标、深度、节点数和超时限制，可增量继续

## 16. 两阶段端到端验收（E2E）

### TC-S2-E2E-001 阶段一完整闭环（P0）
- **Given** 用户、项目、核心 Data 类型和测试 workflow 已配置
- **When** 用户通过 UI 导入结构、确认类型、补来源、去重、加入数据集、用作实验输入、查看派生、比较、发布、导出 Archive/Dump 并预演删除
- **Then** 全链无代码完成，AiiDA Data/links/Group/repository 与 UI 一致，所有写操作有审计

### TC-S2-E2E-002 阶段二完整闭环（P0）
- **Given** 有等价历史计算、测试 RemoteData 和外部 Archive
- **When** 用户通过 UI 复用缓存、检查并取回远程文件、stash、挂载 Archive、选择性导入、发布跨项目数据集并清理远程目录
- **Then** 权限、质量、provenance、可访问性和清理保护全部生效，复现能力未被破坏

## 17. 设计/PRD/测试覆盖矩阵

| 设计章节 | PRD | 测试域 | 状态 |
|---|---|---|---|
| §1 目标边界 | PRD §0～1 | CORE、E2E | 完整 |
| §2 原则 | PRD §1.2、§4 | CORE | 完整 |
| §3 信息架构 | PRD §3、§5 | DASH、各页面域 | 完整 |
| §4 能力映射 | PRD §4～7 | TYPE～GOV | 完整 |
| §5 类型中心 | PRD §5.3 | TYPE | 完整 |
| §6 数据进入 | PRD §5.4 | IMP | 完整 |
| §7 目录详情 | PRD §5.2、§5.5～6 | CAT、DETAIL、CMP | 完整 |
| §8 数据集 | PRD §5.7 | SET | 完整 |
| §9 缓存 | PRD §5.8 | CACHE | 完整 |
| §10 存储生命周期 | PRD §5.9 | REMOTE | 完整 |
| §11 交换归档 | PRD §5.10～14 | XCHG | 完整 |
| §12 删除 | PRD §5.15 | DEL | 完整 |
| §13 治理 | PRD §5.16 | GOV | 完整 |
| §14 搜索 | PRD §5.17 | CAT | 完整 |
| §15 安全 | PRD §2、§9 | SEC | 完整 |
| §16 接口 | PRD §7 | 所有 API 域 | 完整 |
| §17 两阶段 | PRD §10 | E2E | 完整 |
| §18 总验收 | PRD §12 | E2E + 全域 | 完整 |

## 18. 最终通过条件

1. 阶段一发布前，对应 P0/P1 和 `TC-S2-E2E-001` 全通过。
2. 阶段二发布前，全量用例和 `TC-S2-E2E-002` 全通过。
3. 无已知科学数据静默修改、伪 provenance、跨项目越权和无预演物理删除。
4. CI 按 TC ID 输出通过、失败、跳过、未实现及证据位置。
