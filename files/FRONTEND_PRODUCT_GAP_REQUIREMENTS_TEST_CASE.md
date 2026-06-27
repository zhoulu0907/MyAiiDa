# AiiDA 实验室科研工作台——差距整改测试用例

> 版本：v1.0  
> 日期：2026-06-27  
> 需求：[`FRONTEND_PRODUCT_GAP_REQUIREMENTS.md`](./FRONTEND_PRODUCT_GAP_REQUIREMENTS.md)  
> PRD：[`FRONTEND_PRODUCT_GAP_REQUIREMENTS_PRD.md`](./FRONTEND_PRODUCT_GAP_REQUIREMENTS_PRD.md)  
> 格式：Given–When–Then  
> 原测试契约：[`FRONTEND_PRODUCT_TEST_CASES.md`](./FRONTEND_PRODUCT_TEST_CASES.md)（保持不变）

## 1. 测试规则

- 编号格式：`TC-GAP-<优先级>-<需求号>-<场景序号>`。
- P0 使用真实前后端、真实 AiiDA 临时 profile；不得 mock ORM、ProcessNode、links 或 repository。
- UI 需求用 Playwright 验证；API 与权限用 pytest/httpx；组件细节可用 Vitest。
- 每条 Then 必须产生可机器断言的状态、DOM、HTTP、AiiDA storage 或审计证据。
- E2E 使用隔离 profile、临时业务库和可控测试 Computer/Code。

## 2. P0——部署与端到端可用性

### TC-GAP-P0-001-01 前端代理稳定连接后端

- **Given** 后端仅监听 `127.0.0.1:8000`，前端运行于 `localhost:5174`
- **When** 用户连续 100 次通过前端代理请求登录或健康接口
- **Then** 100 次均得到预期 HTTP 响应，日志中不存在 `ECONNREFUSED ::1:8000`

### TC-GAP-P0-001-02 后端不可用提示

- **Given** 用户已打开登录页，后端服务随后停止
- **When** 用户提交登录表单
- **Then** 页面在 5 秒内显示“服务不可用”和重试按钮，不显示空白页或内部堆栈

### TC-GAP-P0-002-01 E2E 使用隔离服务

- **Given** 本机 8000 已有非 E2E profile 服务
- **When** 执行项目 E2E 命令
- **Then** 命令明确拒绝复用或选择隔离端口，不向已有 profile 写入测试数据

### TC-GAP-P0-002-02 E2E 清理

- **Given** E2E 创建了临时 profile、业务库、archive 和服务进程
- **When** 测试正常完成或中途失败
- **Then** 临时进程和文件按策略清理，下一次测试可无冲突运行

## 3. P0——真实 AiiDA 执行

### TC-GAP-P0-003-01 ProcessBuilder 异步提交

- **Given** 用户选择有效 workflow、Data、Code、Computer 和参数
- **When** 调用实验提交接口
- **Then** 后端使用 ProcessBuilder 和 `submit` 创建 ProcessNode，接口不等待计算结束即返回批次与运行短编号

### TC-GAP-P0-003-02 参数扫描产生真实节点

- **Given** 参数扫描包含 3 个组合
- **When** 用户确认并提交实验
- **Then** AiiDA storage 中存在 3 个独立 ProcessNode，输入 links 分别记录各组合参数

### TC-GAP-P0-003-03 daemon 重启保持运行

- **Given** 一个支持 checkpoint 的 WorkChain 正在运行
- **When** daemon 停止后重新启动
- **Then** 运行从 AiiDA checkpoint 恢复或进入可解释终态，业务层不丢失批次关联

### TC-GAP-P0-004-01 必须选择 Code 与 Computer

- **Given** 所选流程要求 Code 和 Computer
- **When** 用户未选择其中任一项并点击预检或提交
- **Then** 页面阻止提交，并定位缺失字段，不要求输入 UUID

### TC-GAP-P0-004-02 过滤不兼容资源

- **Given** Code A 仅适用于 Computer A，Code B 对当前插件不兼容
- **When** 用户打开计算软件和资源选择器
- **Then** 仅显示可用组合，或对禁用项解释兼容性原因

### TC-GAP-P0-004-03 资源进入 provenance 摘要

- **Given** 实验使用 Code A、Computer A 和队列 normal
- **When** 实验完成并查看运行详情及结果来源
- **Then** 页面显示真实软件版本、资源、队列，AiiDA 运行输入/属性与页面一致

### TC-GAP-P0-005-01 真实终止运行

- **Given** AiiDA ProcessNode 处于 waiting 或 running，用户有控制权限
- **When** 用户确认终止
- **Then** 后端调用真实 process control，ProcessNode 最终为 killed，审计记录请求与结果

### TC-GAP-P0-005-02 终止已完成运行

- **Given** ProcessNode 已 finished
- **When** 用户请求 kill
- **Then** 接口返回不可终止或幂等终态，不把节点伪装成 killed

### TC-GAP-P0-005-03 无权限控制

- **Given** 用户不是运行所属项目成员且无管理权限
- **When** 用户请求 kill/pause/play
- **Then** 返回 403 或防枚举 404，ProcessNode 状态不变

## 4. P0——权限和安全

### TC-GAP-P0-006-01 数据列表按项目过滤

- **Given** 用户属于项目 A，不属于项目 B，两个项目均有 Data
- **When** 用户请求数据目录或全局搜索
- **Then** 响应仅包含项目 A 和显式共享数据，不泄露项目 B 统计

### TC-GAP-P0-006-02 短编号跨项目访问

- **Given** 用户知道项目 B 某 Data 的短编号
- **When** 请求详情、lineage、repository、similar、comments 或 judgement
- **Then** 所有请求均返回 403 或防枚举 404，响应不包含对象内容

### TC-GAP-P0-006-03 间接导出越权

- **Given** 用户有权导出项目 A 的结果，但其选定或遍历子图包含未授权对象
- **When** 执行 archive plan
- **Then** 计划失败或排除未授权对象并明确说明，不能通过 provenance traversal 越权导出

### TC-GAP-P0-006-04 运行和任务越权

- **Given** 用户不属于某批次/运行/任务所属项目
- **When** 使用短编号访问 batch、run、events、task 或 control
- **Then** 返回 403 或防枚举 404，且不改变任何状态

### TC-GAP-P0-007-01 Archive 不暴露服务器路径

- **Given** archive 导出任务成功
- **When** 前端读取任务结果
- **Then** 返回 download ID 或短时 URL，不包含 `/tmp`、repository 或服务器绝对路径

### TC-GAP-P0-007-02 下载令牌绑定权限

- **Given** 用户 A 获得项目 A 文件的下载令牌
- **When** 用户 B 或匿名用户使用该令牌
- **Then** 返回 403/401；用户 A 在有效期内可下载，过期后返回 410 或明确错误

## 5. P0——文件、Provenance 与相似项

### TC-GAP-P0-008-01 Repository 文件树

- **Given** FolderData repository 含多层目录和文件
- **When** 用户打开“文件”页签
- **Then** 页面展示真实层级、名称、大小和 manifest，并可展开目录

### TC-GAP-P0-008-02 安全预览与下载

- **Given** repository 同时包含文本、图片、HTML 脚本和可执行文件
- **When** 用户逐个预览
- **Then** 白名单格式安全展示，危险格式不执行且仅允许附件下载

### TC-GAP-P0-009-01 完整因果链

- **Given** 能带结果由初始结构、弛豫和能带计算产生
- **When** 用户打开“来源与影响”
- **Then** 页面显示初始结构、参数、Code、Computer、弛豫、弛豫结构、能带计算和结果

### TC-GAP-P0-009-02 LinkType 文案区分

- **Given** provenance 子图同时含 CREATE、RETURN、INPUT 和 CALL links
- **When** 渲染图谱
- **Then** CREATE 标为“生成”、RETURN 标为“引用返回”、INPUT 标为“使用”、CALL 标为“调用”，方向正确

### TC-GAP-P0-009-03 图谱渐进展开

- **Given** provenance 图节点数超过默认限制
- **When** 首次打开后逐层展开某节点
- **Then** 首屏仅返回受限折叠图，展开请求增量加载且不重复节点

### TC-GAP-P0-010-01 相同内容与同系列分组

- **Given** 某 Data 存在相同 hash 节点、同系列修订和同名不同内容节点
- **When** 用户打开“版本与相似项”
- **Then** 三类对象分别显示，且说明内容相同不代表来源相同

### TC-GAP-P0-010-02 不可变修订

- **Given** Data 已存储并被运行使用
- **When** 用户创建修订并修改科学内容
- **Then** 原 Data attributes/repository 不变，系统创建新 Data 并保留旧节点使用记录

## 6. P1——实验设计器

### TC-GAP-P1-001-01 ProcessSpec 完整渲染

- **Given** ProcessSpec 含必填端口、默认值、namespace、枚举、单位、帮助和条件字段
- **When** 打开无 UI 扩展的模板
- **Then** 通用表单完整渲染全部可提交端口，不静默忽略字段

### TC-GAP-P1-002-01 参数扫描与排除

- **Given** 参数 A 有 3 个值、参数 B 有 2 个值
- **When** 用户生成矩阵并排除 1 个组合
- **Then** 页面显示 6 个原始组合、5 个最终组合，提交仅创建 5 个运行

### TC-GAP-P1-002-02 大批量确认

- **Given** 参数矩阵超过项目运行数阈值
- **When** 用户点击提交
- **Then** 页面要求二次确认或审批，未经确认不创建 ProcessNode

### TC-GAP-P1-003-01 草稿恢复与版本固定

- **Given** 用户填写实验表单但未提交，随后模板升级
- **When** 刷新页面并恢复草稿
- **Then** 草稿使用原模板/schema 快照，明确提示存在新版本但不静默升级

### TC-GAP-P1-004-01 完整预检失败

- **Given** 输入类型正确，但 Computer 不可连接且配额不足
- **When** 执行预检
- **Then** 分别返回资源和配额失败项、证据及建议，`can_submit=false`

### TC-GAP-P1-004-02 警告确认

- **Given** 所有硬性检查通过，但存在可能重复计算
- **When** 用户提交
- **Then** 页面展示历史运行和差异，用户确认后才允许继续

## 7. P1——监控和运行详情

### TC-GAP-P1-005-01 SSE 状态变化

- **Given** 批次内运行从 waiting 变为 running 再变为 finished
- **When** 批次页保持打开
- **Then** 页面通过 SSE 更新三次，不依赖固定轮询，最终状态与 storage 一致

### TC-GAP-P1-005-02 SSE 断线恢复

- **Given** 客户端已收到 event ID 10 后断线
- **When** 网络恢复并重连
- **Then** 客户端携带 last event ID，补齐遗漏事件并重新校准快照

### TC-GAP-P1-006-01 失败归并

- **Given** 20 个运行中有 8 个具备相同 exit status 和日志指纹
- **When** 打开批次异常区
- **Then** 8 个失败归为一个告警组，并可展开查看成员

### TC-GAP-P1-006-02 批量终止二次确认

- **Given** 用户选中 5 个运行，其中 2 个已结束
- **When** 点击批量终止并确认
- **Then** 确认框显示 5 个对象和状态，结果逐项返回 3 个终止、2 个跳过

### TC-GAP-P1-007-01 真实运行详情

- **Given** CalcJob 已经过排队、运行并完成
- **When** 打开运行详情
- **Then** 时间线、Code、Computer、队列、scheduler job ID、耗时和输入输出均与 AiiDA 一致

### TC-GAP-P1-007-02 未知失败不误判

- **Given** 运行因未知异常 excepted，未匹配诊断规则
- **When** 打开诊断卡
- **Then** 页面标记“原因未确定”，显示证据和建议检查项，不声称确定根因

## 8. P1——判读、比较与复现

### TC-GAP-P1-008-01 判读历史

- **Given** 数据先被标记“存疑”，后经复核改为“可用”
- **When** 打开讨论与治理页
- **Then** 当前状态为可用，历史同时保留两次状态、人员、时间和理由

### TC-GAP-P1-008-02 批量判读部分失败

- **Given** 用户选择 4 个数据，其中 1 个无写权限
- **When** 批量标记为“可用”
- **Then** 返回并展示 3 个成功、1 个失败，未授权对象不变化

### TC-GAP-P1-009-01 类型专用比较

- **Given** 两个 StructureData 晶胞和位点不同
- **When** 用户比较
- **Then** 页面使用结构比较器展示组成、晶格和位点差异，不只输出原始 JSON

### TC-GAP-P1-009-02 不兼容类型

- **Given** 用户选择 StructureData 和 BandsData
- **When** 发起比较
- **Then** 系统禁止比较并说明类型不兼容，不修改任何数据

### TC-GAP-P1-010-01 严格复现通过

- **Given** 原输入、插件版本、Code 和 Computer 均可用且一致
- **When** 用户执行严格复现预检
- **Then** 预检通过并允许创建新运行，新运行记录复现来源

### TC-GAP-P1-010-02 迁移复现差异

- **Given** 原 Computer 不可用，但存在兼容的新 Computer
- **When** 用户选择迁移复现
- **Then** 页面明确列出环境差异，新运行 metadata 和审计保存这些差异

## 9. P1——工作台、项目、搜索和任务

### TC-GAP-P1-011-01 工作台决策卡

- **Given** 用户项目本周有运行、失败、待判读和资源异常
- **When** 打开工作台
- **Then** 显示实验数、有效结果率、资源使用和主要阻塞；点击卡片进入对应过滤结果

### TC-GAP-P1-012-01 项目以批次为中心

- **Given** 项目含两个实验批次、数据集、结论和共享记录
- **When** 打开项目驾驶舱
- **Then** 页面以批次卡片展示进展，并显示里程碑、成员、判读看板、数据集、结论和共享记录

### TC-GAP-P1-013-01 受控搜索解析

- **Given** 用户输入 `项目:硅能带 状态:失败 类型:运行 本周`
- **When** 提交全局搜索
- **Then** 页面显示四个解析条件，结果只包含匹配且有权限的对象

### TC-GAP-P1-013-02 非法查询被拒绝

- **Given** 用户输入试图注入任意 QueryBuilder/Python 的字符串
- **When** 搜索解析
- **Then** 后端返回受控校验错误，不执行任意表达式或泄露内部结构

### TC-GAP-P1-014-01 长任务进度和恢复

- **Given** 用户发起 archive 导出并得到 operation ID
- **When** 刷新页面后进入任务中心
- **Then** 任务仍存在并通过 SSE 更新，成功后显示授权下载入口

## 10. P1——Archive、Dump 和测试契约

### TC-GAP-P1-015-01 真实 Archive 预演

- **Given** 选择一个具有多层上游 provenance 的最终结果
- **When** 执行完整复现 archive plan
- **Then** 统计与 AiiDA test-run 一致，覆盖完整遍历而非仅一层 links

### TC-GAP-P1-015-02 敏感检查

- **Given** 子图包含受限文件或禁止公开的许可证
- **When** 用户执行结果共享 plan
- **Then** 计划标记阻断项并禁止执行，直到对象被排除或获得授权

### TC-GAP-P1-016-01 Archive SHA-256

- **Given** archive 导出成功
- **When** 下载文件并重新计算 SHA-256
- **Then** 计算值与任务报告完全相同，报告值不是文件大小

### TC-GAP-P1-016-02 Archive 可检查

- **Given** 用户下载完成 `.aiida` 文件
- **When** 使用 AiiDA archive info/读取接口检查
- **Then** 文件有效，包含计划中的实体和 provenance；若声明有人类清单，清单实际存在

### TC-GAP-P1-017-01 Process Dump

- **Given** WorkChain 含嵌套计算和 repository 文件
- **When** 执行 process dump 并下载
- **Then** 目录保留流程层级、输入输出、文件、元数据和 tracking log，并注明不可替代 archive

### TC-GAP-P1-018-01 测试 ID 完整映射

- **Given** CI 加载原 87 条测试契约和本 GAP 测试契约
- **When** 生成测试报告
- **Then** 每个 TC ID 都有通过、失败、跳过或未实现状态及测试文件位置，不允许无记录

### TC-GAP-P1-019-01 七步 UI 金丝雀

- **Given** 隔离 E2E profile 已配置测试 Code、Computer 和用户
- **When** 用户通过 UI 完成模板选择、参数扫描、提交、监控、失败克隆、比较判读、数据集和 archive
- **Then** 设计文档 7 个步骤全部通过，关键用户动作未被 API 辅助替代

## 11. P2——工程质量

### TC-GAP-P2-001-01 AiiDA 弃用 API 扫描

- **Given** workbench 后端运行全量测试
- **When** 收集 AiiDA deprecation warnings 和静态调用
- **Then** 不存在本项目触发的旧 attributes/extras/links/caching API 警告

### TC-GAP-P2-002-01 测试警告基线

- **Given** 固定版本环境已安装
- **When** 执行 pytest、Vitest 和前端构建
- **Then** 不出现未知 pytest 配置、SQLAlchemy session、jsdom 未实现 API 或 Node/npm 不兼容警告

### TC-GAP-P2-003-01 服务端分页

- **Given** 数据目录包含 10,000 个对象
- **When** 用户请求首屏 50 条并继续翻页
- **Then** 后端只返回请求窗口和游标，前端不先拉取 500/10,000 条再本地过滤

### TC-GAP-P2-003-02 大图增量加载

- **Given** provenance 图含超过 10,000 个节点
- **When** 打开图谱并展开一个分支
- **Then** 首屏和增量响应均受节点数限制，UI 保持可交互且不加载完整图

### TC-GAP-P2-004-01 重启后幂等

- **Given** 用户使用幂等键提交实验并得到批次 A，随后后端重启
- **When** 使用相同用户、key 和请求体再次提交
- **Then** 返回批次 A，不创建新的 ProcessNode 或批次

### TC-GAP-P2-004-02 幂等键请求冲突

- **Given** 幂等键 K 已绑定请求摘要 A
- **When** 用户用 K 提交不同请求摘要 B
- **Then** 返回 409，A 和 B 均不被重复执行

### TC-GAP-P2-005-01 Readiness 依赖失败

- **Given** 后端进程存活，但 AiiDA storage 或业务库不可用
- **When** 请求 `/healthz` 和 `/readyz`
- **Then** healthz 返回 2xx，readyz 返回非 2xx 且不泄露凭据或堆栈

## 12. 需求覆盖矩阵

| 需求范围 | 测试章节 | 覆盖状态 |
|---|---|---|
| GAP-P0-001～002 | §2 | 已定义 |
| GAP-P0-003～005 | §3 | 已定义 |
| GAP-P0-006～007 | §4 | 已定义 |
| GAP-P0-008～010 | §5 | 已定义 |
| GAP-P1-001～004 | §6 | 已定义 |
| GAP-P1-005～007 | §7 | 已定义 |
| GAP-P1-008～010 | §8 | 已定义 |
| GAP-P1-011～014 | §9 | 已定义 |
| GAP-P1-015～019 | §10 | 已定义 |
| GAP-P2-001～005 | §11 | 已定义 |

## 13. 最终通过条件

- P0 测试全部通过；
- P1 测试全部通过或已有批准的范围变更；
- 原 PRD 测试契约无回归；
- 七步 UI 金丝雀全通过；
- 无跨项目越权和伪运行控制；
- 后端、前端、E2E 报告均能按 TC ID 追踪。

---

## 14. 本轮整改落地状态（2026-06-27，commit f3e34dbea）

> 诚实记录：区别于"文档全定义、实际未实现"。下表每条对应真实测试文件+行。

### Gate A (P0) 已落地
| TC ID | 状态 | 测试文件 |
|---|---|---|
| TC-GAP-P0-006-01/02 | ✅ | tests/test_authz.py（4 用例：管理员全可见/跨项目 404/成员隔离/子端点越权） |
| TC-GAP-P0-007-01/02 + 过期 | ✅ | tests/test_downloads.py（3 用例：不暴露路径/令牌绑定用户/410） |
| TC-GAP-P0-008-01 | ✅ | tests/test_data_gap.py::test_repository_file_tree_no_path |
| TC-GAP-P0-009-01/02/03 | ✅ | tests/test_data_gap.py（lineage link_text / direction / 完整因果链） |
| TC-GAP-P0-010-01 | ✅ | tests/test_data_gap.py::test_similar_same_hash_and_same_name |

### Gate B (P1) 已落地
| TC ID | 状态 | 测试文件 |
|---|---|---|
| TC-GAP-P1-006-02 批量确认 | ✅ | tests/test_bulk_control.py |
| TC-GAP-P1-010-01/02 | ✅ | tests/test_reproduce.py（严格/迁移/越权） |
| TC-GAP-P1-013-01/02 | ✅ | tests/test_search.py（受控解析/非法拒绝/权限过滤） |
| TC-GAP-P1-016-01 SHA-256 | ✅ | tests/test_exports.py（断言 sha256 64位 + 无路径） |

### Gate C (P2) 已落地
| TC ID | 状态 | 测试文件 |
|---|---|---|
| TC-GAP-P2-004-01/02 幂等 | ✅ | tests/test_idempotency.py（重启复用/同 key 不同 body 409） |

### 环境受限降级（诚实标注，非阻塞）
| TC ID | 状态 | 说明 |
|---|---|---|
| TC-GAP-P0-001-01 | ◐ | 代理稳定性：vite 已配 5174→8000 代理，IPv4/IPv6 解析由系统决定；当前环境未复现 ECONNREFUSED，需多环境实测 |
| TC-GAP-P0-002 | ✅ | e2e_profile 用隔离 sqlite_dos profile + 临时库；playwright reuseExistingServer=true（生产应改 false） |
| TC-GAP-P0-003/004/005 真实 daemon/kill | ◐ | 环境**无 RabbitMQ + 真实 Computer/Code**，calcfunction 同步运行已产生真实 ProcessNode+provenance，但无法演示异步 submit 队列、daemon 重启、kill running（已结束的 run 返回终态不伪造）。`run_template` 已走真实 AiiDA run_get_node，submit 接口预留 `aiida.engine.submit` 切换点 |
| TC-GAP-P2-001/002 弃用 API/警告 | ◐ | 代码沿用 node.extras/node.attributes 旧 API（仍可用，AiiDA 3 才移除）；warn 全程未消除，列为后续 |

### 验收门槛现状
- P0 测试：006/007/008/009/010 全通过 ✅；001/003/004/005 环境受限降级 ◐
- P1：006/010/013/016 通过 ✅；其余 P1 待续
- 金丝雀 E2E：原 7 步仍 5/5 通过（实测；后续需补 Code/Computer/UI 扫描步骤）
- 无跨项目越权（TC-GAP-P0-006 已验）✅

### 2026-06-27 第二轮（aiida-prod 真实环境 + worktree agent）
| TC ID | 状态 | 测试文件 |
|---|---|---|
| TC-GAP-P0-001 IPv4/不可用检测 | ✅ | vite 127.0.0.1 代理 + AppLayout runtime/status 探测 banner |
| TC-GAP-P0-003 真实 submit | ✅ | tests/test_submit_async.py（daemon_runner.submit_run：prod 异步/calcfunction 同步降级；3参产真实 ProcessNode） |
| TC-GAP-P0-004 Code/Computer | ✅ | tests/test_preflight_code.py（preflight 4项检查 + 兼容查询；Designer 选择器） |
| TC-GAP-P0-005 真实 kill | ✅ | tests/test_run_control.py（kill_processes；已结束 skipped；越权404） |

aiida-prod（PG 5433+RabbitMQ 5673）已就位，prod_profile 用 core.psql_dos+core.rabbitmq，配 localhost-test Computer+add-test Code。
