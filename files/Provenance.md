# 科研流程追溯 / Provenance 服务需求设计

## 1. 模块定位

科研流程追溯 / Provenance 服务用于记录、管理和查询量子通信实验及任务执行过程中产生的全链路过程信息，包括实验参数、任务阶段、执行节点、输入数据、输出数据、处理脚本、软件版本、设备状态、环境状态、配置快照、异常日志、模型训练样本和推理结果。

该模块的目标不是替代数据采集、对象存储、时序库或流处理系统，而是对这些系统中产生的数据建立统一的过程关联关系，使平台能够回答以下问题：

1. 某个实验结果是如何产生的？
2. 某个任务经历了哪些阶段和节点？
3. 某个节点使用了哪些输入数据、参数、脚本、配置和设备状态？
4. 某个输出数据、报告、训练样本或模型结果来自哪些实验和处理过程？
5. 某次实验失败时，失败发生在哪个阶段、哪个节点、哪类异常？
6. 相同实验能否在相同参数、配置、脚本、环境下复现？
7. 某个训练集或模型版本引用了哪些实验数据，是否可信、是否可追溯？

## 2. 与 AiiDA 能力的映射关系

本模块借鉴 AiiDA 的 provenance 思想，但不直接照搬 AiiDA。

| AiiDA 概念              | 本项目映射                                     | 说明                             |
| --------------------- | ----------------------------------------- | ------------------------------ |
| ProcessNode           | ProcessRun / ExecutionNode                | 表示一次实验、计算、处理、推理、任务节点执行         |
| Data Node             | DataArtifact                              | 表示输入数据、输出数据、报告、脚本、配置、模型文件等数据产物 |
| Workflow / WorkChain  | Task / WorkflowTemplate                   | 表示由多个阶段、节点组成的任务流程              |
| Calculation           | ExperimentRun / ComputeRun / InferenceRun | 表示具体执行动作                       |
| Provenance Graph      | ProvenanceGraph                           | 表示过程节点和数据节点之间的有向关系图            |
| Input Link            | USED                                      | 表示某过程使用了某数据、参数、配置              |
| Output Link           | GENERATED                                 | 表示某过程生成了某数据产物                  |
| Nested Workflow       | CONTAINS / CALLS                          | 表示任务包含阶段、阶段包含节点、节点调用子流程        |
| Metadata / Attributes | Metadata / RuntimeContext                 | 表示参数、环境、版本、执行上下文               |
| QueryBuilder          | Provenance Query API                      | 支持按图关系查询输入、输出、上下游、血缘路径         |

本项目相比 AiiDA 需要额外增强三类能力：

1. 面向真实实验设备和状态数据的时间对齐能力；
2. 面向数据中台的多源数据注册、目录、权限和 Web 查询能力；
3. 面向 AI4S 的训练样本、数据集、模型版本和推理结果追溯能力。

## 3. 模块边界

### 3.1 模块负责的内容

1. 定义实验、任务、阶段、节点、过程、数据产物的统一追溯模型。
2. 接收来自实验系统、任务编排系统、数据处理系统、模型训练系统的过程事件。
3. 记录每个过程节点的输入、输出、参数、配置、执行人、执行时间、状态和异常。
4. 记录数据产物之间的派生关系。
5. 记录实验/任务与设备状态、环境状态之间的时间对齐关系。
6. 提供从结果反查来源、从输入追踪下游、从任务回放过程的查询能力。
7. 提供过程图谱可视化能力。
8. 为 AI Agent、训练数据集构建、异常诊断、报告生成提供可信上下文。

### 3.2 模块不负责的内容

1. 不直接负责设备驱动开发。
2. 不直接负责原始数据的高吞吐实时采集。
3. 不直接负责对象存储、时序库、列式存储本身。
4. 不直接负责复杂 ETL 引擎实现。
5. 不直接负责模型训练算法实现。
6. 不直接替代任务编排系统，但需要接收任务编排系统事件。

## 4. 用户角色

| 角色       | 主要诉求                          |
| -------- | ----------------------------- |
| 科研人员     | 查看实验过程、复现实验、分析失败原因、引用实验数据     |
| 实验工程师    | 记录设备状态、配置变更、执行日志和异常           |
| 算法人员     | 查找可用训练样本、追踪训练数据来源、评估数据质量      |
| 平台管理员    | 管理模板、数据权限、审计日志、追溯规则           |
| AI Agent | 基于追溯图谱回答“数据从哪里来、是否可信、如何复现”等问题 |
| 项目负责人    | 查看任务进度、失败节点、数据产出和模型效果         |

## 5. 核心对象模型

### 5.1 Task 任务

任务表示一次完整的科研活动或实验编排活动。

字段建议：

| 字段                   | 类型       | 说明                                             |
| -------------------- | -------- | ---------------------------------------------- |
| task_id              | string   | 任务唯一标识                                         |
| task_name            | string   | 任务名称                                           |
| task_type            | enum     | 标定校准、算法验证、混合计算、模型训练、其他                         |
| objective            | text     | 任务目标                                           |
| owner_id             | string   | 负责人                                            |
| status               | enum     | draft / running / success / failed / cancelled |
| start_time           | datetime | 开始时间                                           |
| end_time             | datetime | 结束时间                                           |
| workflow_template_id | string   | 关联任务模板                                         |
| parent_task_id       | string   | 上级任务，可为空                                       |
| metadata             | json     | 扩展元数据                                          |
| created_at           | datetime | 创建时间                                           |
| updated_at           | datetime | 更新时间                                           |

### 5.2 Phase 阶段

阶段表示任务中的一个逻辑阶段。

字段建议：

| 字段             | 类型       | 说明                                             |
| -------------- | -------- | ---------------------------------------------- |
| phase_id       | string   | 阶段唯一标识                                         |
| task_id        | string   | 所属任务                                           |
| phase_name     | string   | 阶段名称                                           |
| phase_order    | int      | 顺序                                             |
| condition_expr | text     | 执行条件，可为空                                       |
| status         | enum     | pending / running / success / failed / skipped |
| start_time     | datetime | 开始时间                                           |
| end_time       | datetime | 结束时间                                           |
| metadata       | json     | 扩展信息                                           |

### 5.3 ExecutionNode 执行节点

执行节点是流程追溯的核心。一次实验、一次计算、一次脚本处理、一次决策判断、一次模型推理都应抽象为执行节点。

字段建议：

| 字段              | 类型       | 说明                                                                       |
| --------------- | -------- | ------------------------------------------------------------------------ |
| node_id         | string   | 节点唯一标识                                                                   |
| task_id         | string   | 所属任务，可为空                                                                 |
| phase_id        | string   | 所属阶段，可为空                                                                 |
| node_type       | enum     | experiment / compute / decision / inference / data_process / manual_step |
| node_name       | string   | 节点名称                                                                     |
| status          | enum     | pending / running / success / failed / cancelled                         |
| operator_id     | string   | 执行人或系统账号                                                                 |
| trigger_type    | enum     | manual / schedule / api / workflow / agent                               |
| start_time      | datetime | 开始时间                                                                     |
| end_time        | datetime | 结束时间                                                                     |
| runtime_seconds | number   | 执行耗时                                                                     |
| retry_count     | int      | 重试次数                                                                     |
| error_code      | string   | 错误码                                                                      |
| error_message   | text     | 错误信息                                                                     |
| metadata        | json     | 扩展上下文                                                                    |

### 5.4 ExperimentRun 实验执行

实验执行是 ExecutionNode 的一种特殊类型，用于记录真实实验。

字段建议：

| 字段                    | 类型     | 说明                                  |
| --------------------- | ------ | ----------------------------------- |
| experiment_id         | string | 实验唯一标识                              |
| node_id               | string | 对应执行节点                              |
| experiment_type       | string | 实验类型                                |
| purpose               | text   | 实验目的                                |
| device_group_id       | string | 设备组                                 |
| parameter_set_id      | string | 参数集                                 |
| acquisition_config_id | string | 采集配置                                |
| config_snapshot_id    | string | 配置快照                                |
| state_window_id       | string | 状态时间窗口                              |
| quality_status        | enum   | unknown / valid / invalid / warning |
| quality_score         | number | 数据质量评分                              |
| remark                | text   | 备注                                  |

### 5.5 DataArtifact 数据产物

数据产物表示所有可被引用、可被追溯的数据对象。

字段建议：

| 字段                 | 类型       | 说明                                                                                                                |
| ------------------ | -------- | ----------------------------------------------------------------------------------------------------------------- |
| artifact_id        | string   | 数据产物唯一标识                                                                                                          |
| artifact_name      | string   | 名称                                                                                                                |
| artifact_type      | enum     | raw_data / processed_data / log / report / image / script / config / feature / dataset / model / inference_result |
| storage_type       | enum     | object / relational / timeseries / vector / graph / external                                                      |
| storage_uri        | string   | 存储地址                                                                                                              |
| schema_id          | string   | 数据结构定义，可为空                                                                                                        |
| checksum           | string   | 文件或数据校验值                                                                                                          |
| size_bytes         | long     | 数据大小                                                                                                              |
| version            | string   | 数据版本                                                                                                              |
| owner_id           | string   | 负责人                                                                                                               |
| created_by_node_id | string   | 由哪个执行节点生成                                                                                                         |
| created_at         | datetime | 创建时间                                                                                                              |
| metadata           | json     | 扩展元数据                                                                                                             |
| quality_status     | enum     | unknown / valid / invalid / warning                                                                               |
| quality_score      | number   | 质量评分                                                                                                              |

### 5.6 ParameterSet 参数集

字段建议：

| 字段               | 类型       | 说明      |
| ---------------- | -------- | ------- |
| parameter_set_id | string   | 参数集唯一标识 |
| name             | string   | 参数集名称   |
| version          | string   | 参数版本    |
| parameters       | json     | 参数内容    |
| hash             | string   | 参数内容哈希  |
| created_by       | string   | 创建人     |
| created_at       | datetime | 创建时间    |

### 5.7 ConfigSnapshot 配置快照

配置快照用于记录实验或任务执行时刻的系统配置。

字段建议：

| 字段                 | 类型       | 说明     |
| ------------------ | -------- | ------ |
| config_snapshot_id | string   | 快照唯一标识 |
| snapshot_time      | datetime | 快照时间   |
| hardware_topology  | json     | 硬件拓扑   |
| software_versions  | json     | 软件版本   |
| control_parameters | json     | 控制参数   |
| device_configs     | json     | 设备配置   |
| environment_config | json     | 环境配置   |
| hash               | string   | 快照哈希   |
| created_by         | string   | 创建人或系统 |
| created_at         | datetime | 创建时间   |

### 5.8 StateTimeWindow 状态时间窗口

用于将实验/任务与状态数据按时间范围关联。

字段建议：

| 字段                | 类型       | 说明                               |
| ----------------- | -------- | -------------------------------- |
| state_window_id   | string   | 状态窗口唯一标识                         |
| target_type       | enum     | task / phase / node / experiment |
| target_id         | string   | 关联对象 ID                          |
| start_time        | datetime | 窗口开始时间                           |
| end_time          | datetime | 窗口结束时间                           |
| time_precision_ms | int      | 时间精度                             |
| timeseries_query  | json     | 状态数据查询条件                         |
| snapshot_summary  | json     | 状态摘要                             |
| abnormal_flags    | json     | 异常标记                             |
| created_at        | datetime | 创建时间                             |

### 5.9 ProvenanceEdge 追溯关系

追溯关系用于连接过程节点和数据节点。

字段建议：

| 字段          | 类型       | 说明                                                                                                                                         |
| ----------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| edge_id     | string   | 关系唯一标识                                                                                                                                     |
| source_type | enum     | task / phase / node / artifact / parameter / config / state_window / dataset / model                                                       |
| source_id   | string   | 源对象 ID                                                                                                                                     |
| target_type | enum     | task / phase / node / artifact / parameter / config / state_window / dataset / model                                                       |
| target_id   | string   | 目标对象 ID                                                                                                                                    |
| edge_type   | enum     | CONTAINS / DEPENDS_ON / USED / GENERATED / DERIVED_FROM / SNAPSHOT_OF / ALIGNED_WITH / VERSION_OF / INCLUDED_IN / TRAINED_BY / INFERRED_BY |
| direction   | enum     | forward / reverse                                                                                                                          |
| confidence  | number   | 关系可信度，自动采集为 1，人工补录可低于 1                                                                                                                    |
| created_by  | string   | 创建人或系统                                                                                                                                     |
| created_at  | datetime | 创建时间                                                                                                                                       |
| metadata    | json     | 扩展信息                                                                                                                                       |

## 6. 追溯关系类型定义

| 关系类型         | 含义     | 示例                  |
| ------------ | ------ | ------------------- |
| CONTAINS     | 包含关系   | 任务包含阶段，阶段包含节点       |
| DEPENDS_ON   | 依赖关系   | 任务 B 依赖任务 A 的输出     |
| USED         | 使用关系   | 某实验使用某参数集、配置快照、原始数据 |
| GENERATED    | 生成关系   | 某处理节点生成处理后数据        |
| DERIVED_FROM | 派生关系   | 特征数据由原始数据派生         |
| SNAPSHOT_OF  | 快照关系   | 配置快照属于某次实验          |
| ALIGNED_WITH | 时间对齐关系 | 某实验对齐某段设备状态         |
| VERSION_OF   | 版本关系   | v2 数据是 v1 的新版本      |
| INCLUDED_IN  | 包含于数据集 | 某实验样本被纳入训练集         |
| TRAINED_BY   | 训练关系   | 某模型由某训练任务生成         |
| INFERRED_BY  | 推理关系   | 某推理结果由某模型生成         |

## 7. 功能需求

### 7.1 流程模板管理

平台应支持配置科研流程模板，用于规范不同类型任务的阶段和节点。

功能点：

1. 新建流程模板。
2. 配置阶段。
3. 配置节点类型。
4. 配置节点输入要求。
5. 配置节点输出要求。
6. 配置节点执行条件。
7. 配置节点依赖关系。
8. 配置必填元数据。
9. 配置质量检查规则。
10. 发布模板版本。
11. 复制已有模板。
12. 停用模板。

模板示例：

```text
量子链路标定任务模板
  阶段1：设备初始化
    节点1：读取设备配置
    节点2：采集环境状态
  阶段2：标定实验
    节点3：执行标定实验
    节点4：生成原始数据
  阶段3：数据处理
    节点5：运行处理脚本
    节点6：生成处理结果
  阶段4：结果分析
    节点7：生成分析图表
    节点8：生成报告
```

验收标准：

1. 用户可创建并发布一个包含至少 3 个阶段、5 个节点的流程模板。
2. 基于模板创建任务后，系统自动生成任务、阶段、节点结构。
3. 模板修改后不影响已创建任务，只影响新任务或新版本任务。

### 7.2 过程事件接入

平台应提供统一事件接入 API，用于接收外部系统上报的过程事件。

事件类型：

| 事件                      | 说明       |
| ----------------------- | -------- |
| TASK_CREATED            | 任务创建     |
| TASK_STARTED            | 任务开始     |
| TASK_FINISHED           | 任务结束     |
| PHASE_STARTED           | 阶段开始     |
| PHASE_FINISHED          | 阶段结束     |
| NODE_STARTED            | 节点开始     |
| NODE_FINISHED           | 节点结束     |
| NODE_FAILED             | 节点失败     |
| ARTIFACT_REGISTERED     | 数据产物注册   |
| PARAMETER_USED          | 参数集被使用   |
| CONFIG_SNAPSHOT_CREATED | 配置快照创建   |
| STATE_WINDOW_ALIGNED    | 状态窗口完成对齐 |
| DATA_DERIVED            | 数据派生完成   |
| DATASET_CREATED         | 数据集创建    |
| MODEL_TRAINED           | 模型训练完成   |
| INFERENCE_FINISHED      | 推理完成     |

统一事件格式：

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
    "inputs": [
      {
        "artifact_id": "raw_001",
        "artifact_type": "raw_data"
      }
    ],
    "outputs": [
      {
        "artifact_name": "processed_result.csv",
        "artifact_type": "processed_data",
        "storage_uri": "s3://bucket/path/processed_result.csv",
        "checksum": "xxxx"
      }
    ],
    "parameters": {
      "window_size": 1000,
      "threshold": 0.8
    },
    "runtime": {
      "start_time": "2026-06-26T09:59:00.000Z",
      "end_time": "2026-06-26T10:00:00.000Z"
    }
  }
}
```

验收标准：

1. 事件接入 API 支持幂等处理。
2. 同一 event_id 重复提交不会重复生成节点或关系。
3. 节点结束事件自动生成 USED、GENERATED、DERIVED_FROM 等关系。
4. 事件失败时进入死信队列或错误表，可重新处理。
5. 每条事件保留原始报文，便于审计。

### 7.3 数据产物注册

平台应支持将不同系统中的数据统一注册为 DataArtifact。

注册方式：

1. API 自动注册。
2. 文件上传注册。
3. 对象存储扫描注册。
4. 数据库表/视图注册。
5. 时序数据区间注册。
6. 人工补录注册。

必填信息：

1. 数据产物名称；
2. 数据类型；
3. 存储位置；
4. 所属实验或任务；
5. 生成时间；
6. 生成节点；
7. 校验值；
8. 数据版本；
9. 数据质量状态。

验收标准：

1. 用户可将对象存储文件注册为数据产物。
2. 用户可将数据库表或查询结果注册为数据产物。
3. 系统可根据数据产物生成来源自动建立 GENERATED 关系。
4. 数据产物被删除时，只删除注册关系，不直接删除底层物理数据，除非用户具有数据管理权限。

### 7.4 参数与配置快照管理

平台应在实验或任务执行时记录参数集和配置快照。

功能点：

1. 参数集创建。
2. 参数集版本管理。
3. 参数集哈希计算。
4. 配置快照自动采集。
5. 配置快照人工补录。
6. 配置快照对比。
7. 配置快照与实验绑定。
8. 配置变更记录。

验收标准：

1. 同一参数内容应生成相同 hash。
2. 参数内容发生变化时生成新版本。
3. 用户可查看某次实验使用的参数和配置。
4. 用户可对比两次实验的参数差异和配置差异。
5. 系统可从实验结果反查当时硬件拓扑、软件版本和控制参数。

### 7.5 状态时间对齐

平台应将实验、任务、阶段、节点与状态数据按时间窗口进行关联。

功能点：

1. 根据实验开始/结束时间生成状态窗口。
2. 根据任务阶段开始/结束时间生成状态窗口。
3. 根据节点开始/结束时间生成状态窗口。
4. 查询窗口内设备状态。
5. 查询窗口内环境状态。
6. 计算状态摘要。
7. 标记异常状态。
8. 建立 ALIGNED_WITH 关系。
9. 支持手动调整时间窗口。
10. 记录时间窗口调整历史。

状态摘要示例：

```json
{
  "temperature": {
    "avg": 23.1,
    "max": 23.8,
    "min": 22.7,
    "abnormal": false
  },
  "vibration": {
    "avg": 0.03,
    "max": 0.2,
    "abnormal": true,
    "abnormal_periods": [
      {
        "start": "2026-06-26T09:30:01Z",
        "end": "2026-06-26T09:30:06Z"
      }
    ]
  },
  "device_status": {
    "error_count": 2,
    "warning_count": 5
  }
}
```

验收标准：

1. 用户查看实验详情时，可以看到该实验期间的状态摘要。
2. 用户可以跳转查看状态时序曲线。
3. 如果状态窗口存在异常，实验详情页应显示异常标记。
4. 用户可以从某个异常状态反查受影响的实验和任务节点。

### 7.6 Provenance 图谱生成

平台应根据任务结构、过程事件、数据产物、参数、配置、状态窗口生成追溯图谱。

图谱节点类型：

1. Task；
2. Phase；
3. ExecutionNode；
4. ExperimentRun；
5. DataArtifact；
6. ParameterSet；
7. ConfigSnapshot；
8. StateTimeWindow；
9. Dataset；
10. Model；
11. InferenceResult。

图谱边类型：

1. CONTAINS；
2. DEPENDS_ON；
3. USED；
4. GENERATED；
5. DERIVED_FROM；
6. SNAPSHOT_OF；
7. ALIGNED_WITH；
8. VERSION_OF；
9. INCLUDED_IN；
10. TRAINED_BY；
11. INFERRED_BY。

图谱生成规则：

1. 任务创建时生成 Task 节点。
2. 阶段创建时生成 Phase 节点，并建立 Task CONTAINS Phase。
3. 执行节点创建时生成 ExecutionNode，并建立 Phase CONTAINS ExecutionNode。
4. 节点使用输入数据时建立 ExecutionNode USED DataArtifact。
5. 节点生成输出数据时建立 ExecutionNode GENERATED DataArtifact。
6. 输出数据由输入数据处理生成时建立 DataArtifact DERIVED_FROM DataArtifact。
7. 节点使用参数集时建立 ExecutionNode USED ParameterSet。
8. 节点绑定配置快照时建立 ExecutionNode USED ConfigSnapshot。
9. 节点绑定状态窗口时建立 ExecutionNode ALIGNED_WITH StateTimeWindow。
10. 数据集包含样本时建立 Dataset INCLUDED_IN DataArtifact 或 DataArtifact INCLUDED_IN Dataset。
11. 模型训练任务生成模型时建立 ExecutionNode GENERATED Model。
12. 推理任务使用模型时建立 ExecutionNode USED Model。

验收标准：

1. 用户可以从任一数据产物查看上游来源。
2. 用户可以从任一实验查看下游处理结果、报告、训练样本。
3. 用户可以从任一任务查看完整执行图。
4. 用户可以从任一模型查看训练数据来源。
5. 图谱查询结果应支持导出 JSON。

### 7.7 过程回放

平台应支持对任务和实验进行过程回放。

功能点：

1. 展示任务执行时间线。
2. 展示阶段执行顺序。
3. 展示节点执行状态。
4. 展示节点输入输出。
5. 展示参数、配置和日志。
6. 展示状态数据摘要。
7. 标记失败节点。
8. 支持按时间顺序播放执行过程。
9. 支持筛选只看失败节点、人工节点、模型节点、数据处理节点。
10. 支持导出过程报告。

验收标准：

1. 用户可以打开任意历史任务，查看完整执行路径。
2. 如果任务包含分支、循环、条件，前端应展示实际执行路径，而不是只展示模板路径。
3. 失败节点应高亮显示。
4. 用户点击失败节点后，可以查看错误日志、输入数据、输出数据、状态摘要和配置快照。

### 7.8 从结果反查来源

平台应支持以任一结果为起点，反查其完整来源。

支持对象：

1. 处理后数据；
2. 分析图表；
3. 实验报告；
4. 训练样本；
5. 数据集；
6. 模型版本；
7. 推理结果；
8. Agent 回答引用。

查询结果应包括：

1. 直接生成该结果的执行节点；
2. 该节点使用的输入数据；
3. 该节点使用的参数集；
4. 该节点使用的配置快照；
5. 该节点执行时的状态窗口；
6. 该节点所属任务、阶段；
7. 上游原始实验数据；
8. 上游实验设备和环境信息；
9. 相关日志和报告。

验收标准：

1. 用户从一个报告文件可以反查生成报告的分析过程。
2. 用户从一个训练样本可以反查对应实验和原始数据。
3. 用户从一个模型版本可以反查训练集、训练参数和训练任务。
4. 查询路径支持层级展开和折叠。

### 7.9 从输入追踪下游影响

平台应支持从某个输入对象查询所有下游使用情况。

支持对象：

1. 原始数据；
2. 参数集；
3. 配置快照；
4. 设备状态窗口；
5. 脚本版本；
6. 模型版本。

应用场景：

1. 某个原始数据被判定为异常后，查找受影响的处理结果、报告、训练样本、模型。
2. 某个脚本版本存在 bug 后，查找使用该脚本生成的所有数据。
3. 某个设备状态异常后，查找该时段所有受影响实验。
4. 某个训练集数据质量有问题后，查找受影响模型。

验收标准：

1. 用户可以输入 artifact_id 查询所有下游节点和产物。
2. 用户可以输入 config_snapshot_id 查询所有使用该配置的实验。
3. 用户可以输入 state_window_id 查询受影响实验。
4. 查询结果支持按影响类型、任务、时间、负责人筛选。

### 7.10 实验复现包

平台应支持为一次实验或任务生成复现包。

复现包内容：

1. 实验元信息；
2. 任务阶段和节点结构；
3. 参数集；
4. 配置快照；
5. 输入数据引用；
6. 输出数据引用；
7. 脚本和代码版本；
8. 软件环境信息；
9. 设备信息；
10. 状态数据摘要；
11. 执行日志；
12. 质量标记；
13. 过程图谱 JSON。

复现包格式：

1. JSON 元数据；
2. Markdown 报告；
3. 可选 ZIP 包；
4. 可选对象存储目录；
5. 可选 API 链接。

验收标准：

1. 用户可以为某次实验生成复现包。
2. 复现包包含重建实验过程所需的关键元数据。
3. 复现包中大文件默认只保存引用，不直接复制，除非用户选择打包下载。
4. 复现包应记录生成时间、生成者和版本。

### 7.11 数据集与模型追溯

平台应支持 AI4S 数据集和模型训练过程追溯。

功能点：

1. 创建数据集。
2. 将实验数据或处理结果加入数据集。
3. 记录样本来源。
4. 记录样本标签。
5. 记录数据集切分方式。
6. 记录训练集、验证集、测试集版本。
7. 记录模型训练任务。
8. 记录训练参数。
9. 记录训练环境。
10. 记录模型输出。
11. 记录推理结果。
12. 模型结果回流为数据产物。

验收标准：

1. 用户可以查看某个数据集包含哪些实验样本。
2. 用户可以查看某个样本来自哪个实验和处理流程。
3. 用户可以查看某个模型版本使用了哪个训练集版本。
4. 用户可以查看某个推理结果由哪个模型版本生成。
5. 数据集版本修改后，不应覆盖历史版本。

### 7.12 Agent 可追溯回答支撑

平台应为 AI Agent 提供可追溯上下文。

功能点：

1. Agent 查询实验、任务、数据产物、过程图谱。
2. Agent 回答必须返回引用来源。
3. Agent 写操作必须生成 AgentAction 记录。
4. Agent 调用工具必须记录工具名称、输入、输出、执行状态。
5. Agent 生成报告时，报告应与来源数据建立关系。
6. Agent 对破坏性操作只允许生成建议，不直接执行，除非人工确认。

AgentAction 字段建议：

| 字段              | 类型       | 说明                                                           |
| --------------- | -------- | ------------------------------------------------------------ |
| action_id       | string   | 操作唯一标识                                                       |
| agent_id        | string   | Agent 标识                                                     |
| user_id         | string   | 触发用户                                                         |
| action_type     | enum     | query / generate_report / call_tool / write / delete_request |
| tool_name       | string   | 工具名称                                                         |
| input           | json     | 输入                                                           |
| output          | json     | 输出                                                           |
| status          | enum     | success / failed / waiting_approval                          |
| related_task_id | string   | 关联任务                                                         |
| related_node_id | string   | 关联节点                                                         |
| created_at      | datetime | 创建时间                                                         |

验收标准：

1. Agent 回答“某实验为什么失败”时，必须引用失败节点、日志、状态窗口和配置快照。
2. Agent 生成报告后，报告应作为 DataArtifact 注册。
3. Agent 写操作必须经过权限判断和审计记录。
4. 破坏性操作必须要求人工确认。

## 8. 查询 API 设计

### 8.1 任务过程查询

```http
GET /api/provenance/tasks/{task_id}/graph
```

返回任务完整图谱。

参数：

| 参数                | 说明          |
| ----------------- | ----------- |
| depth             | 查询深度        |
| include_artifacts | 是否包含数据产物    |
| include_state     | 是否包含状态窗口    |
| include_logs      | 是否包含日志      |
| only_actual_path  | 是否只展示实际执行路径 |

### 8.2 数据产物上游查询

```http
GET /api/provenance/artifacts/{artifact_id}/upstream
```

返回数据产物的上游来源。

### 8.3 数据产物下游查询

```http
GET /api/provenance/artifacts/{artifact_id}/downstream
```

返回数据产物影响范围。

### 8.4 实验追溯查询

```http
GET /api/provenance/experiments/{experiment_id}
```

返回实验元信息、任务归属、输入输出、配置快照、状态窗口、日志、报告。

### 8.5 状态影响查询

```http
GET /api/provenance/state-windows/{state_window_id}/affected-targets
```

返回某状态窗口影响的实验、任务、节点和数据产物。

### 8.6 复现包生成

```http
POST /api/provenance/reproducibility-packages
```

请求体：

```json
{
  "target_type": "experiment",
  "target_id": "exp_001",
  "include_files": false,
  "include_logs": true,
  "include_state_summary": true,
  "format": "json"
}
```

### 8.7 事件接入

```http
POST /api/provenance/events
```

要求：

1. 支持单条事件；
2. 支持批量事件；
3. 支持幂等；
4. 支持异步处理；
5. 支持错误重试。

## 9. 前端页面设计

### 9.1 任务追溯页

页面区域：

1. 任务基本信息；
2. 阶段与节点流程图；
3. 执行时间线；
4. 节点状态统计；
5. 输入输出数据列表；
6. 异常节点列表；
7. 关联报告和日志；
8. 操作按钮：查看图谱、导出复现包、生成报告。

### 9.2 实验详情页

页面区域：

1. 实验元信息；
2. 参数集；
3. 采集配置；
4. 配置快照；
5. 原始数据；
6. 处理数据；
7. 状态时间窗口；
8. 环境/设备状态曲线；
9. 日志；
10. 报告；
11. 上下游追溯入口。

### 9.3 Provenance 图谱页

页面能力：

1. 图谱节点展示；
2. 图谱关系展示；
3. 节点类型筛选；
4. 关系类型筛选；
5. 上游/下游切换；
6. 查询深度设置；
7. 失败路径高亮；
8. 异常状态高亮；
9. 图谱导出；
10. 节点详情抽屉。

### 9.4 数据产物详情页

页面区域：

1. 数据产物基本信息；
2. 存储位置；
3. 数据版本；
4. 数据质量；
5. 生成来源；
6. 使用去向；
7. 关联实验；
8. 关联任务；
9. 关联模型；
10. 下载或预览。

### 9.5 复现包页面

页面能力：

1. 选择复现对象；
2. 选择包含内容；
3. 生成复现包；
4. 查看复现包内容；
5. 下载复现包；
6. 查看复现包生成记录。

## 10. 权限与审计

### 10.1 权限控制

权限粒度：

1. 任务级权限；
2. 实验级权限；
3. 数据产物级权限；
4. 数据下载权限；
5. 图谱查看权限；
6. 复现包生成权限；
7. Agent 工具调用权限；
8. 人工补录权限；
9. 数据关系修改权限。

### 10.2 审计记录

审计事件：

1. 查看实验；
2. 查看任务；
3. 查询图谱；
4. 下载数据；
5. 生成复现包；
6. 修改关系；
7. 人工补录；
8. Agent 调用工具；
9. Agent 生成报告；
10. 删除或归档对象。

验收标准：

1. 所有追溯关系修改必须记录修改前后值。
2. 人工补录的数据必须标记来源为 manual。
3. 自动采集和人工补录在图谱中应可区分。
4. 用户无权限查看的数据，在图谱中应脱敏或隐藏。

## 11. 数据质量与可信度

平台应对追溯关系和数据产物设置质量状态。

质量状态：

1. unknown：未知；
2. valid：有效；
3. invalid：无效；
4. warning：存在风险；
5. incomplete：信息不完整。

可信度规则：

1. 系统自动采集的事件默认可信度为 1.0。
2. 外部系统同步但缺少校验值的事件默认可信度为 0.8。
3. 人工补录事件默认可信度为 0.6。
4. 被管理员审核通过后可信度可提升。
5. 缺失参数、配置或状态窗口的实验应标记为 incomplete。
6. 状态窗口存在异常时，实验质量状态可自动标记为 warning。

验收标准：

1. 用户可以看到数据产物质量状态。
2. 用户可以看到追溯关系来源。
3. 用户可以筛选只使用 valid 数据构建训练集。
4. Agent 回答时应提示数据质量风险。

## 12. 存储设计建议

### 12.1 关系数据库

适合存储：

1. Task；
2. Phase；
3. ExecutionNode；
4. ExperimentRun；
5. DataArtifact 元数据；
6. ParameterSet；
7. ConfigSnapshot；
8. ProvenanceEdge；
9. Dataset；
10. Model；
11. AuditLog。

### 12.2 对象存储

适合存储：

1. 原始实验文件；
2. 图片；
3. 报告；
4. 脚本；
5. 日志文件；
6. 模型文件；
7. 复现包。

### 12.3 时序库

适合存储：

1. 设备状态；
2. 环境状态；
3. 监控指标；
4. 任务运行指标。

### 12.4 图数据库或图查询层

适合存储或加速：

1. ProvenanceEdge；
2. 任务依赖图；
3. 实验上下游关系；
4. 数据血缘关系；
5. 模型血缘关系。

一期可以先用关系数据库存储边表，二期在图查询压力变大后引入图数据库或图计算服务。

### 12.5 向量数据库

适合存储：

1. 实验说明；
2. 结果报告；
3. 分析脚本说明；
4. 日志摘要；
5. Agent 知识片段。

## 13. 事件处理流程

### 13.1 标准流程

```text
外部系统产生事件
  → 调用 Provenance Event API
  → 事件落原始事件表
  → 幂等校验
  → 解析事件 payload
  → 创建或更新 Task / Phase / Node / Artifact
  → 生成 ProvenanceEdge
  → 触发状态时间对齐
  → 更新图谱索引
  → 更新搜索索引
  → 写入审计日志
```

### 13.2 异常流程

```text
事件接收失败
  → 返回错误码
  → 调用方重试

事件解析失败
  → 写入错误事件表
  → 标记 failed
  → 支持人工修复后重放

关系生成失败
  → 事件保持 pending
  → 定时任务补偿处理

缺少上游对象
  → 创建 placeholder 节点
  → 后续对象注册后自动补全关系
```

## 14. 与其他模块的接口

| 对接模块        | 接口内容                  |
| ----------- | --------------------- |
| 实验控制系统      | 实验开始、结束、参数、原始数据、日志、异常 |
| 任务编排系统      | 任务、阶段、节点、依赖、状态变更      |
| 数据采集系统      | 原始数据注册、采集配置、采集状态      |
| 对象存储        | 文件 URI、文件大小、checksum  |
| 时序数据库       | 状态窗口查询、状态摘要           |
| 数据处理服务      | 输入、输出、脚本、处理参数         |
| 模型训练服务      | 训练集、训练参数、模型产物、评估指标    |
| 推理服务        | 模型版本、推理输入、推理输出        |
| AI Agent 平台 | 工具调用、查询上下文、回答引用、写操作审计 |
| 权限系统        | 用户、角色、对象权限、行级权限       |

## 15. 非功能需求

### 15.1 性能

1. 事件接入 API 支持批量提交。
2. 单次图谱查询支持 3 层以内秒级返回。
3. 大图查询应支持异步任务。
4. 任务过程回放页面首屏应在 3 秒内返回基础结构。
5. 原始大文件不进入图数据库，只保存引用。
6. 状态数据不复制到 Provenance 服务，只保存时间窗口引用和摘要。

### 15.2 可靠性

1. 事件接入必须支持幂等。
2. 原始事件必须持久化。
3. 关系生成失败必须支持重放。
4. 图谱索引失败不得影响原始事件入库。
5. 关键数据修改必须审计。
6. 自动采集事件和人工补录事件必须区分。

### 15.3 可扩展性

1. 支持新增节点类型。
2. 支持新增数据产物类型。
3. 支持新增关系类型。
4. 支持扩展元数据字段。
5. 支持新增外部系统事件源。
6. 支持从关系表迁移到图数据库。

### 15.4 安全

1. 数据产物访问必须鉴权。
2. 图谱查询必须继承数据权限。
3. Agent 写操作必须审计。
4. 破坏性操作必须人工确认。
5. 复现包下载必须鉴权。
6. 对敏感数据支持脱敏展示。

## 16. 一期 MVP 范围

一期建议实现以下能力：

1. 任务、阶段、节点、实验、数据产物基础模型；
2. 过程事件接入 API；
3. 数据产物注册；
4. 参数集与配置快照；
5. 状态时间窗口关联；
6. ProvenanceEdge 边表；
7. 任务执行路径展示；
8. 实验详情页追溯；
9. 数据产物上游/下游查询；
10. 复现包 JSON 导出；
11. 基础权限和审计。

一期暂不建议实现：

1. 完整图数据库；
2. 自动实验控制；
3. 复杂 AI Agent 写操作；
4. 全自动根因分析；
5. 完整 MLOps；
6. 大规模动态图谱计算。

## 17. 二期增强范围

二期建议实现：

1. 图谱可视化增强；
2. 任务过程回放；
3. 失败路径分析；
4. 状态异常影响分析；
5. 数据集与模型血缘；
6. 语义检索；
7. Agent 可追溯回答；
8. 数据质量评分；
9. 复现包 ZIP 导出；
10. 图数据库或图查询加速。

## 18. 三期 AI4S 闭环范围

三期建议实现：

1. AI4S 数据集工厂；
2. 训练样本自动生成；
3. 特征与标签管理；
4. 模型训练过程追溯；
5. 推理结果回流；
6. 实验参数推荐；
7. 基于历史过程的实验优化建议；
8. Agent 辅助实验设计。

## 19. 开发任务拆分

### Sprint 1：基础模型与事件接入

1. 建立 Task、Phase、ExecutionNode、DataArtifact 表。
2. 建立 ProvenanceEdge 表。
3. 实现事件接入 API。
4. 实现事件幂等处理。
5. 实现原始事件表。
6. 实现基础审计日志。

### Sprint 2：实验与数据产物追溯

1. 实现实验详情模型。
2. 实现数据产物注册。
3. 实现参数集管理。
4. 实现配置快照管理。
5. 实现 USED、GENERATED、DERIVED_FROM 关系生成。
6. 实现数据产物上游/下游查询。

### Sprint 3：状态时间对齐

1. 实现 StateTimeWindow 模型。
2. 对接时序库查询接口。
3. 根据实验/节点时间生成状态窗口。
4. 生成状态摘要。
5. 标记状态异常。
6. 实现实验状态回放入口。

### Sprint 4：前端追溯页面

1. 任务追溯页。
2. 实验详情页。
3. 数据产物详情页。
4. 基础图谱展示。
5. 失败节点高亮。
6. 复现包导出。

### Sprint 5：数据集与 Agent 支撑

1. 数据集模型。
2. 数据集样本来源追溯。
3. 模型训练任务追溯。
4. AgentAction 模型。
5. Agent 查询上下文 API。
6. Agent 回答引用来源接口。

## 20. 关键验收用例

### 用例 1：从实验结果反查来源

Given 用户打开某个处理结果文件
When 点击“查看来源”
Then 系统展示生成该结果的处理节点、输入原始数据、参数、脚本、配置快照、所属实验和状态窗口。

### 用例 2：从任务查看完整执行路径

Given 某任务包含多个阶段和节点
When 用户打开任务追溯页
Then 系统展示实际执行路径、每个节点状态、输入输出、失败节点和执行时间线。

### 用例 3：从异常状态查找影响范围

Given 某时间段设备状态异常
When 用户查询该状态窗口影响范围
Then 系统返回该时间段内运行的实验、任务节点和产生的数据产物。

### 用例 4：生成实验复现包

Given 用户选择某次历史实验
When 点击“生成复现包”
Then 系统导出实验元信息、参数、配置快照、输入输出、日志、状态摘要和过程图谱。

### 用例 5：追溯训练集样本来源

Given 某训练集包含多个样本
When 用户查看样本来源
Then 系统展示每个样本对应的实验、处理流程、原始数据和质量状态。

### 用例 6：Agent 回答可追溯

Given 用户问“实验 X 为什么失败”
When Agent 调用追溯查询
Then Agent 回答应引用失败节点、错误日志、状态异常和配置快照，不得只给无来源结论。

## 21. 方案表达建议

该模块可以在方案中命名为“科研流程追溯引擎”或“实验过程 Provenance 服务”。

推荐对外表述：

平台建设科研流程追溯引擎，将实验、任务、参数、配置、状态、数据产物、处理脚本和模型训练过程统一组织为可查询的过程图谱。平台不仅能存储实验数据，还能回答数据如何产生、结果是否可信、实验能否复现、模型训练样本来自哪里等问题，从而支撑后续 AI4S 训练、科研 Agent 和实验优化闭环。

## 22. 实施注意事项

1. 不要依赖人工录入作为主要追溯来源，核心过程应尽量通过系统事件自动采集。
2. 人工补录必须有明显标记，并设置较低可信度。
3. 原始大文件不要进入追溯库，只存对象存储引用、元数据和校验值。
4. 状态数据不要复制到追溯库，只存时间窗口、查询条件和摘要。
5. 一期优先做边表 + 查询 API，不必一开始引入复杂图数据库。
6. 必须先统一事件协议，否则后续实验系统、任务系统、训练系统难以接入。
7. 追溯图谱要服务业务问题，不要做成单纯技术展示。
