# AiiDA 实验室科研工作台——测试用例（Given-When-Then）

> 版本：v1.0
> 日期：2026-06-27
> 依据：[`FRONTEND_PRODUCT_DESIGN.md`](./FRONTEND_PRODUCT_DESIGN.md)、[`FRONTEND_PRODUCT_DESIGN_STEP2.md`](./FRONTEND_PRODUCT_DESIGN_STEP2.md)、[`FRONTEND_PRODUCT_PRD.md`](./FRONTEND_PRODUCT_PRD.md)
> 用途：TDD 的测试契约。每条用例可直接落地为 pytest（后端 API/单元）/ vitest（前端组件）/ Playwright（E2E）。
> 覆盖：PRD §1.1 MVP 全部能力域；末尾 §16 给出"MVP 验收场景 → 用例"追溯，确保完整验证。

---

## 1. 测试策略与工具

| 层 | 工具 | 位置 | 说明 |
|---|---|---|---|
| 后端单元/API | pytest + pytest-asyncio + httpx | `workbench/backend/tests/` | 用临时 SQLite profile + disk-objectstore，真实 AiiDA，不 mock ORM |
| 前端组件 | vitest + @testing-library/react + jsdom | `workbench/frontend/src/**/*.test.tsx` | API 用 msw/手写 mock |
| E2E | @playwright/test | `workbench/frontend/e2e/` | 启动真实后端+前端，跑金丝雀流程 |

**共享测试夹具**：`conftest.py` 提供临时 AiiDA profile（`aiida.storage.sqlite_temp`）、种子用户/项目/Computer/Code、示例 StructureData/BandsData。

**Given-When-Then 约定**：每条用例固定三段；`Then` 必须是可断言的观测（HTTP 状态/响应字段/DOM/DB/审计记录）。

**命名**：`TC-<域>-<序号>`；域：AUTH/SHORTID/AIIDA/PROJ/TPL/DATA/IMP/CAT/EXP/BAT/RUN/CMP/JUDGE/GRP/ARC/DMP/DEL/RES/TASK/SEC/E2E。

**优先级**：P0（必须，金丝雀路径）/ P1（必须，MVP）/ P2（健壮性）。

---

## 2. 认证与权限（AUTH）

### TC-AUTH-01 登录成功（P0）
- **Given** 用户 `researcher1` 已存在于业务库，密码正确
- **When** `POST /api/workbench/auth/login` `{username, password}`
- **Then** 返回 200，含 `user`（角色研究员）与 `token`；`Set-Cookie` 或响应体携带会话

### TC-AUTH-02 登录失败（P1）
- **Given** 用户存在但密码错误
- **When** 登录
- **Then** 返回 401，错误码 `AUTH_INVALID_CREDENTIALS`，**不**提示用户是否存在

### TC-AUTH-03 未认证访问受保护接口（P0）
- **Given** 无 token
- **When** `GET /api/workbench/projects`
- **Then** 返回 401，错误码 `AUTH_REQUIRED`

### TC-AUTH-04 项目级授权-跨项目只读越权（P0）
- **Given** `researcher1` 属于项目 PRJ-A，不属于 PRJ-B；PRJ-B 内有数据资产 DAT-B
- **When** `researcher1` 请求 `GET /api/workbench/data/DAT-B`
- **Then** 返回 403，错误码 `AUTH_FORBIDDEN`；不返回任何资产内容

### TC-AUTH-05 角色权限-研究员不可删除（P1）
- **Given** `researcher1`（研究员）
- **When** `POST /api/workbench/deletions/execute`
- **Then** 返回 403，错误码 `AUTH_ROLE_FORBIDDEN`

---

## 3. 短编号（SHORTID）

### TC-SHORTID-01 生成格式与唯一（P0）
- **Given** 业务库为空
- **When** 连续创建 3 个数据资产
- **Then** 短编号形如 `DAT-YYYYMMDD-001/002/003`，同日序号递增且唯一

### TC-SHORTID-02 解析短编号到 AiiDA PK（P0）
- **Given** 资产 `DAT-20260627-001` 对应 AiiDA PK 42
- **When** `GET /api/workbench/data/DAT-20260627-001`
- **Then** 200，返回该节点聚合详情，`pk=42`

### TC-SHORTID-03 短编号不存在（P1）
- **Given** 无此短编号
- **When** `GET /api/workbench/data/DAT-20260627-999`
- **Then** 404，错误码 `SHORTID_NOT_FOUND`

### TC-SHORTID-04 表格主列不显示长 UUID（P1，前端）
- **Given** 数据资产目录含若干资产
- **When** 渲染列表
- **Then** 主列显示 `名称 + 类型 + 状态 + 短编号`；UUID 仅出现在"技术信息"折叠区或复制按钮

---

## 4. AiiDA 边界层（AIIDA）

### TC-AIIDA-01 健康检查（P0）
- **Given** 后端已加载 profile
- **When** `GET /healthz` 与 `GET /readyz`
- **Then** 均返回 200，`readyz` 反映 profile 已加载、storage 可用

### TC-AIIDA-02 profile 加载失败明确报错（P1）
- **Given** profile 配置错误
- **When** 启动 `create_app()`
- **Then** 启动期抛出明确异常（不静默），`readyz` 返回非就绪

### TC-AIIDA-03 不向后端外部暴露密钥（P0，安全）
- **Given** Computer 含 transport 凭据
- **When** `GET /api/workbench/computers`
- **Then** 响应中**无** `transport` 密钥/密码/环境机密字段（白名单序列化）

---

## 5. 项目（PROJ）

### TC-PROJ-01 项目列表按权限过滤（P0）
- **Given** `researcher1` 属于 PRJ-A，PRJ-B 不可见
- **When** `GET /api/workbench/projects`
- **Then** 仅返回 PRJ-A

### TC-PROJ-02 新建项目（P1，负责人）
- **Given** `lead1`（实验负责人）
- **When** `POST /api/workbench/projects` `{name, goal}`
- **Then** 201，返回新项目含短编号 `PRJ-...`，并在 AiiDA 创建对应 typed `Group`

### TC-PROJ-03 驾驶舱聚合（P1）
- **Given** 项目 PRJ-A 含 2 个批次、若干运行（含 1 失败）
- **When** `GET /api/workbench/projects/PRJ-A`
- **Then** 返回批次列表（非 ProcessNode 裸列表）、判读看板分栏计数、成员、近期活动

### TC-PROJ-04 驾驶舱结果看板按判读状态分栏（P1，前端）
- **Given** 运行有判读状态 待判读/可用/存疑/排除
- **When** 渲染驾驶舱看板
- **Then** 四栏分别聚合对应判读状态的运行

---

## 6. 方案库与表单 schema（TPL）

### TC-TPL-01 方案库动态发现（P0）
- **Given** 已注册若干 workflow entry points + template_metadata
- **When** `GET /api/workbench/templates`
- **Then** 返回业务名称、流程类型、版本、适用场景、预计成本、前置条件、来源

### TC-TPL-02 由 ProcessSpec 生成表单 schema（P0）
- **Given** 模板"结构弛豫"有 ProcessSpec 含必填端口 `structure`、可选 `parameters`
- **When** `GET /api/workbench/templates/{id}/form-schema`
- **Then** 返回字段列表：`structure`（required=true，类型数据资产选择器）、`parameters`（分组折叠）；含单位/帮助/校验

### TC-TPL-03 模板版本固定（P1）
- **Given** 模板 v1 已被实验引用
- **When** 模板升级到 v2
- **Then** 已有实验仍指向 v1 的 schema 快照（不静默改变）

---

## 7. 数据进入 / 导入（IMP）

### TC-IMP-01 文件导入并识别 StructureData（P0）
- **Given** 上传一个 `.cif` 文件
- **When** `POST /api/workbench/imports` 来源=本地文件
- **Then** 返回 `operation_id`；任务完成后资产类型=StructureData，存于 AiiDA，短编号 `DAT-...`，来源记录可填

### TC-IMP-02 类型识别给候选+置信度+需用户确认（P1）
- **Given** 文件扩展名歧义（如 `.xyz` 也可能是别的）
- **When** 类型识别
- **Then** 返回候选类型列表含置信度与依据；**不**直接决定类型；最终类型由用户确认

### TC-IMP-03 无法识别降级为 SinglefileData（P1）
- **Given** 未知格式文件
- **When** 用户确认无法识别
- **Then** 作为 SinglefileData 导入，详情页标记"类型待补充"

### TC-IMP-04 重复检测-完全相同（P0）
- **Given** 已存在内容 hash 相同的 StructureData
- **When** 再次导入相同内容
- **Then** 检测结果=完全相同，推荐复用已有节点（不创建新节点，仅加入当前项目 Group）

### TC-IMP-05 重复检测-名称相同内容不同（P1）
- **Given** 已存在同名但内容不同的节点
- **When** 导入新内容
- **Then** 提示创建"同系列修订"，**绝不覆盖**旧节点（旧节点及其使用记录保留）

### TC-IMP-06 不可变修订流程（P1）
- **Given** 已存储 StructureData DAT-X
- **When** `POST /api/workbench/data/DAT-X/revisions`
- **Then** 创建**未存储**的修订草稿；修改后经 provenance 记录的转换过程生成**新**节点；DAT-X 保留

### TC-IMP-07 来源与许可证填写（P1）
- **Given** 外部来源导入
- **When** 填写来源（数据库/URI/作者/许可证/版本/引用）
- **Then** 映射到 Data source 或业务扩展字段并持久化

### TC-IMP-08 导入错误定位到字段（P2）
- **Given** 结构化导入错误
- **When** 导入失败
- **Then** 错误定位到具体字段/文件/行（非笼统失败）

---

## 8. 数据资产目录与详情（CAT）

### TC-CAT-01 目录游标分页（P0）
- **Given** 资产数 > 页大小
- **When** `GET /api/workbench/data/catalog?cursor=...&limit=20`
- **Then** 返回本页 + `next_cursor`；不一次性遍历全部

### TC-CAT-02 目录默认列齐全（P1，前端）
- **Given** 资产目录
- **When** 渲染表格
- **Then** 列含：名称、短编号、类型、项目、来源、质量、创建方式、创建时间、存储位置、可用性

### TC-CAT-03 受控 DSL 搜索（P0）
- **Given** 资产含不同类型/项目/创建者
- **When** `POST /api/workbench/data/search` `{type:"StructureData", project:"PRJ-A"}`
- **Then** 仅返回匹配项；响应含**已解析条件**（非黑盒）；编译为受限 QueryBuilder

### TC-CAT-04 详情七页签（P0）
- **Given** 任一数据资产
- **When** `GET /api/workbench/data/{short_id}`
- **Then** 返回概览/预览信息；可分别取 `/lineage` `/repository` `/similar` 填充其余页签

### TC-CAT-05 provenance 因果链可读（P1）
- **Given** BandsData 由弛豫结构经能带计算生成
- **When** `GET /api/workbench/data/{bands_id}/lineage`
- **Then** 返回可读因果链：初始结构 → 参数 → 资源/软件 → 弛豫 → 弛豫结构 → 能带 → 结果

### TC-CAT-06 provenance 图折叠与 CREATE/RETURN 区分（P1，前端）
- **Given** lineage 含内部过程
- **When** 渲染 @antv/g6 图
- **Then** 默认折叠内部过程，只显关键输入/工作流/计算/结果；CREATE 边标注"生成"，RETURN 边标注"引用返回"，不混为普通箭头

### TC-CAT-07 文件树/manifest/下载（P1）
- **Given** 资产含 repository 文件
- **When** `GET /api/workbench/data/{short_id}/repository`
- **Then** 返回文件树 + manifest；下载走短时授权 URL，不暴露底层路径

### TC-CAT-08 相同 hash 与同系列（P1）
- **Given** 资产 DAT-X 存在内容相同节点与同系列修订
- **When** `GET /api/workbench/data/DAT-X/similar`
- **Then** 分别返回 same_hash 与 series 列表

### TC-CAT-09 文件预览隔离危险格式（P2）
- **Given** repository 含可执行/危险格式
- **When** 预览
- **Then** 不直接执行；仅安全预览或提示下载

---

## 9. 实验提交（EXP）

### TC-EXP-01 预检通过（P0）
- **Given** 表单完整、Code/Computer 可用、插件兼容、配额充足、无重复
- **When** `POST /api/workbench/experiments/preflight`
- **Then** 返回 `pass=true`、预计运行数、资源成本、业务摘要

### TC-EXP-02 预检失败-Code 不可用（P1）
- **Given** 所选 Code 验证失败
- **When** 预检
- **Then** `pass=false`，原因码 `PREFLIGHT_CODE_UNAVAILABLE`，含建议动作

### TC-EXP-03 预检重复计算提示（P1）
- **Given** 存在等价历史运行
- **When** 预检
- **Then** 提示可能重复（缓存命中细节为后续阶段，MVP 仅提示）

### TC-EXP-04 参数扫描矩阵生成（P0）
- **Given** 参数 `ecutwfc` 设为范围 `[20,30,40]`，`kpts` 单值
- **When** 提交设计器表单
- **Then** 预检/提交时矩阵展开为 3 个组合，预计运行数=3，展示于右栏

### TC-EXP-05 提交幂等（P0）
- **Given** 同一 `Idempotency-Key`
- **When** 重复 `POST /api/workbench/experiments`
- **Then** 第二次返回首次结果（不创建重复批次）

### TC-EXP-06 提交构造 builder 并 submit（P0）
- **Given** 预检通过的设计器表单
- **When** `POST /api/workbench/experiments`
- **Then** 后端构造 `ProcessBuilder`、`submit`；创建父 WorkChainNode + 批次 Group；返回 `batch_id`；原始输入被 AiiDA 记录

### TC-EXP-07 输入不要求 UUID（P1，前端）
- **Given** 设计器表单
- **When** 选择输入数据/代码/资源
- **Then** 用资产选择器/软件版本/队列，UI 中**不出现** UUID 输入框

### TC-EXP-08 草稿自动保存（P1，前端）
- **Given** 用户填写表单中途
- **When** 字段变更
- **Then** 自动保存草稿（localStorage 或后端），刷新后恢复

---

## 10. 批次监控与运行（BAT/RUN）

### TC-BAT-01 批次状态漏斗聚合（P0）
- **Given** 批次含排队/运行/成功/失败运行各若干
- **When** `GET /api/workbench/batches/{id}`
- **Then** 返回各状态计数（聚合接口，非前端遍历）

### TC-BAT-02 SSE 实时状态推送（P0）
- **Given** 批次运行中
- **When** `GET /api/workbench/batches/{id}/events`（SSE）
- **Then** 运行状态变化时推送事件；最终状态以 AiiDA storage 为准

### TC-BAT-03 失败聚合归并（P1）
- **Given** 多个运行同 exit status + 相似日志指纹
- **When** 批次监控
- **Then** 归并为一个告警组（避免告警风暴）

### TC-BAT-04 批量终止二次确认（P1，前端）
- **Given** 选中多个运行
- **When** 点击终止
- **Then** 弹窗显示影响数量与权限校验，需二次确认才调用 `control`

### TC-BAT-05 运行详情时间线（P0）
- **Given** 运行 RUN-X
- **When** `GET /api/workbench/runs/RUN-X`
- **Then** 返回时间线（当前步骤/耗时/进展/资源/预计状态）+ 输入输出引用

### TC-BAT-06 失败诊断卡面向人（P1）
- **Given** 运行失败 exit status 307
- **When** `GET /api/workbench/runs/RUN-X`
- **Then** 返回诊断卡：失败阶段、人类化原因、影响对象、建议动作；堆栈仅在技术详情折叠

### TC-BAT-07 终止运行（P0）
- **Given** 运行中 RUN-X，用户有权限
- **When** `POST /api/workbench/runs/RUN-X/control {action:"kill"}`
- **Then** 调用 process control 终止；运行状态→已停止；写审计

### TC-BAT-08 克隆并重跑保留关系（P0）
- **Given** 失败运行 RUN-X
- **When** `POST /api/workbench/runs/RUN-X/clone` 仅改一个参数
- **Then** 创建新运行 RUN-X'，provenance/extras 记录二者克隆关系；两次运行可关联

---

## 11. 结果对比与判读（CMP/JUDGE）

### TC-CMP-01 比较类型兼容校验（P1）
- **Given** 选中 StructureData 与 BandsData
- **When** `POST /api/workbench/data/compare`
- **Then** 返回类型不兼容提示，不强行比较

### TC-CMP-02 多结果并排比较（P0）
- **Given** 3 个成功能带结果（同类型）
- **When** 比较
- **Then** 返回曲线/指标/结构对比；差异注明科学内容差异 vs extras/label 差异

### TC-CMP-03 从差异页选版本作新输入不可合并覆盖（P1，前端）
- **Given** 比较页选中某版本
- **When** 用作新实验输入
- **Then** 仅引用该节点；**无**"合并覆盖"已存储节点的操作

### TC-JUDGE-01 设置判读状态（P0）
- **Given** 成功运行结果 RUN-Y
- **When** 标记为"可用"
- **Then** extras 判读状态=可用，记录判读人/时间；写审计；"已完成"与"可用"分离

### TC-JUDGE-02 判读四态流转（P1）
- **Given** 结果初始"待判读"
- **When** 依次设为 可用/存疑/排除
- **Then** 状态正确流转并落审计

---

## 12. 数据集与发布（GRP）

### TC-GRP-01 创建数据集（P1）
- **Given** 项目 PRJ-A
- **When** `POST /api/workbench/datasets` 选若干资产
- **Then** 创建 typed Group，含负责人/用途/质量门槛/短编号

### TC-GRP-02 发布快照不可变（P0）
- **Given** 数据集 GRP-X
- **When** `POST /api/workbench/datasets/GRP-X/releases`
- **Then** 生成发布快照：固定成员 UUID 清单 + 每节点 hash + 选择条件 + 生成时间 + 创建人；生成 archive 后保存校验

### TC-GRP-03 发布后增删须新版本（P1）
- **Given** GRP-X 已发布 v1
- **When** 增删成员后再发布
- **Then** 创建 v2，v1 成员清单不变

### TC-GRP-04 批量加入实验（P1）
- **Given** 数据集 GRP-X
- **When** 用作实验输入
- **Then** 数据集成员作为该实验的输入集合

---

## 13. 归档 / Dump / 删除（ARC/DMP/DEL）

### TC-ARC-01 archive 导出 test-run（P0）
- **Given** 选中结果集
- **When** `POST /api/workbench/exports/archive/plan`
- **Then** 返回节点数/Group/Computer/用户/comments/logs/repository 大小/图遍历范围（test-run，不落盘最终文件）

### TC-ARC-02 archive 导出执行与报告（P0）
- **Given** test-run 已确认
- **When** `POST /api/workbench/exports/archive/execute`
- **Then** 生成 archive 文件 + 校验信息 + 人类可读清单；任务中心可查

### TC-ARC-03 导出前敏感检查（P1）
- **Given** 选中对象含敏感字段/日志
- **When** plan
- **Then** 提示敏感项（凭据/许可证），不导出密钥

### TC-DMP-01 process dump（P1）
- **Given** 一个运行
- **When** `POST /api/workbench/dumps/execute {type:"process"}`
- **Then** 按工作流层级导出输入/输出/元数据为普通目录；页面标注 dump≠可恢复 archive

### TC-DMP-02 group dump（P1）
- **Given** 发布数据集
- **When** group dump
- **Then** 导出为普通目录交付物

### TC-DEL-01 删除 dry-run 影响汇总（P0）
- **Given** 选中节点 DAT-Z（被其他运行依赖）
- **When** `POST /api/workbench/deletions/plan`
- **Then** 返回：将直接删除对象 + provenance 连带删除对象 + 按项目/类型/运行/大小汇总 + 一次性确认令牌

### TC-DEL-02 令牌确认删除（P0）
- **Given** 有效 dry-run 令牌
- **When** `POST /api/workbench/deletions/execute {token}`
- **Then** 执行 `delete_nodes`；写审计

### TC-DEL-03 图变化令牌失效（P1）
- **Given** dry-run 后 provenance 图已变化
- **When** 用旧令牌 execute
- **Then** 返回错误码 `DELETE_STALE_TOKEN`，要求重新 dry-run

### TC-DEL-04 无备份不可恢复警告（P1）
- **Given** 选中对象未归档
- **When** plan
- **Then** 显示不可恢复警告

---

## 14. 资源中心只读（RES）

### TC-RES-01 Computer 列表与连通性（P1）
- **Given** 已配置 Computer（含一个失联）
- **When** `GET /api/workbench/computers`
- **Then** 返回业务名称/位置/调度器/连通性/队列/负载；失联者标"不可连接"，含检查时间（未知≠可用）

### TC-RES-02 Code 列表与验证状态（P1）
- **Given** 已配置 Code
- **When** `GET /api/workbench/codes`
- **Then** 返回软件名/版本/插件/适用资源/验证状态

### TC-RES-03 插件中心（P1）
- **Given** 已安装 entry points
- **When** `GET /api/workbench/plugins`
- **Then** 返回流程/计算/数据/parser 类型 + 版本 + 兼容性 + 提供的渲染能力

### TC-RES-04 研究员不可配置（P1）
- **Given** `researcher1`
- **When** 尝试写资源接口（MVP 无此接口）
- **Then** 无可用写端点（404/403）

---

## 15. 任务中心与安全（TASK/SEC）

### TC-TASK-01 长任务返回 operation_id（P0）
- **Given** 发起导入/导出/dump/删除
- **When** 调用对应接口
- **Then** 立即返回 `{operation_id}`；任务中心可查进度/状态/日志摘要/结果

### TC-TASK-02 SSE 进度（P1）
- **Given** 运行中长任务
- **When** `GET /api/workbench/tasks/{id}/events`
- **Then** 推送进度事件直至完成

### TC-SEC-01 UUID 越权不可绕过（P0）
- **Given** `researcher1` 对 DAT-B 无权限，但知晓其 PK/UUID
- **When** 用任何携带 UUID/PK 的接口访问 DAT-B
- **Then** 仍 403；不存在 UUID 直达入口

### TC-SEC-02 写接口幂等（P0）
- **Given** 同 Idempotency-Key
- **When** 重复写请求
- **Then** 仅生效一次

### TC-SEC-03 审计落库（P0）
- **Given** 执行终止/判读/质量/删除/发布等动作
- **When** 动作完成
- **Then** 审计表记录操作者/前后值/时间/原因；审计不可被 extras 自改

---

## 16. E2E 金丝雀流程（E2E）—— 上 §12 七步

> 每步为一个 Playwright 场景；串联即 MVP 验收。对应 PRD §13。

### TC-E2E-01 无代码创建实验（对应验收 1）P0
- **Given** 研究员已登录，项目 PRJ-A，存在结构资产与"结构弛豫"模板
- **When** 进入设计器，选模板，选结构，无代码填参数
- **Then** 表单由 schema 生成，UI 无 UUID；草稿可保存

### TC-E2E-02 参数扫描提交（对应验收 2）P0
- **Given** 设计器已填基础参数
- **When** 设一个参数为 3 值范围，预检，提交到指定 Computer/Code
- **Then** 矩阵显示 3 个组合，提交成功，跳转批次监控，生成 3 个运行

### TC-E2E-03 批次实时监控与失败解释（对应验收 3）P0
- **Given** 批次运行中
- **When** 观察批次页
- **Then** 实时显示排队/运行/完成；一项失败显示可行动原因（诊断卡）

### TC-E2E-04 克隆失败项重跑（对应验收 4）P0
- **Given** 一个失败运行
- **When** 克隆、改一个参数、重跑
- **Then** 新运行创建，与原运行保留克隆关系

### TC-E2E-05 结果比较与判读（对应验收 5）P0
- **Given** 3 个成功结果
- **When** 并排比较，标记 2 可用 1 排除
- **Then** 比较视图正常，判读状态落库

### TC-E2E-06 完整追溯（对应验收 6）P0
- **Given** 任一能带结果
- **When** 查看来源
- **Then** 因果链展示 完整输入/流程/软件版本/计算资源/上游结构

### TC-E2E-07 数据集与归档复现（对应验收 7）P0
- **Given** 可用结果
- **When** 加入项目数据集，导出 archive
- **Then** 数据集含该结果；archive 生成成功含校验与清单

### TC-E2E-08 数据进入闭环（下 §17 阶段一）P1
- **Given** 一个结构文件
- **When** 导入→识别→来源→重复检测→入数据集→作实验输入→看派生→比较→发布→导出 archive+dump→删除预演
- **Then** 全流程可走通，删除预演展示完整影响

---

## 17. 覆盖验证矩阵（用例 ↔ PRD 能力域）

| PRD 能力域 | 用例 | 覆盖 |
|---|---|---|
| 认证项目 | AUTH-01..05, PROJ-01..04 | ✅ |
| 短编号 | SHORTID-01..04 | ✅ |
| AiiDA 边界 | AIIDA-01..03 | ✅ |
| 方案库/表单 | TPL-01..03 | ✅ |
| 数据进入 | IMP-01..08 | ✅ |
| 目录详情 | CAT-01..09 | ✅ |
| 实验提交 | EXP-01..08 | ✅ |
| 批次运行 | BAT-01..08 | ✅ |
| 对比判读 | CMP-01..03, JUDGE-01..02 | ✅ |
| 数据集发布 | GRP-01..04 | ✅ |
| 归档/dump/删除 | ARC-01..03, DMP-01..02, DEL-01..04 | ✅ |
| 资源只读 | RES-01..04 | ✅ |
| 任务/安全 | TASK-01..02, SEC-01..03 | ✅ |
| 金丝雀 E2E | E2E-01..08 | ✅ |

> 共 8 个 E2E + ~70 条单元/API/组件用例，覆盖 PRD §1.1 全部 MVP 能力域与 §13 两段验收闭环。后续阶段能力（缓存/远程/archive 导入/自然语言）不在此版本用例内。
