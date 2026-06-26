"""全局枚举定义（对应 PRD §3 / §6 / §7）。"""

from __future__ import annotations

import enum


class TaskType(str, enum.Enum):
    CALIBRATION = "calibration"
    ALGORITHM_VALIDATION = "algorithm_validation"
    HYBRID_COMPUTE = "hybrid_compute"
    MODEL_TRAINING = "model_training"
    OTHER = "other"


class TaskStatus(str, enum.Enum):
    DRAFT = "draft"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class PhaseStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


class NodeType(str, enum.Enum):
    EXPERIMENT = "experiment"
    COMPUTE = "compute"
    DECISION = "decision"
    INFERENCE = "inference"
    DATA_PROCESS = "data_process"
    MANUAL_STEP = "manual_step"


class NodeStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TriggerType(str, enum.Enum):
    MANUAL = "manual"
    SCHEDULE = "schedule"
    API = "api"
    WORKFLOW = "workflow"
    AGENT = "agent"


class ArtifactType(str, enum.Enum):
    RAW_DATA = "raw_data"
    PROCESSED_DATA = "processed_data"
    LOG = "log"
    REPORT = "report"
    IMAGE = "image"
    SCRIPT = "script"
    CONFIG = "config"
    FEATURE = "feature"
    DATASET = "dataset"
    MODEL = "model"
    INFERENCE_RESULT = "inference_result"


class StorageType(str, enum.Enum):
    OBJECT = "object"
    RELATIONAL = "relational"
    TIMESERIES = "timeseries"
    VECTOR = "vector"
    GRAPH = "graph"
    EXTERNAL = "external"


class QualityStatus(str, enum.Enum):
    UNKNOWN = "unknown"
    VALID = "valid"
    INVALID = "invalid"
    WARNING = "warning"
    INCOMPLETE = "incomplete"


class EdgeType(str, enum.Enum):
    CONTAINS = "CONTAINS"
    DEPENDS_ON = "DEPENDS_ON"
    USED = "USED"
    GENERATED = "GENERATED"
    DERIVED_FROM = "DERIVED_FROM"
    SNAPSHOT_OF = "SNAPSHOT_OF"
    ALIGNED_WITH = "ALIGNED_WITH"
    VERSION_OF = "VERSION_OF"
    INCLUDED_IN = "INCLUDED_IN"
    TRAINED_BY = "TRAINED_BY"
    INFERRED_BY = "INFERRED_BY"


class GraphNodeType(str, enum.Enum):
    """ProvenanceEdge 端点类型 + StateTimeWindow 目标类型。"""

    TASK = "task"
    PHASE = "phase"
    NODE = "node"
    EXPERIMENT = "experiment"
    ARTIFACT = "artifact"
    PARAMETER = "parameter"
    CONFIG = "config"
    STATE_WINDOW = "state_window"
    DATASET = "dataset"
    MODEL = "model"


class Direction(str, enum.Enum):
    FORWARD = "forward"
    REVERSE = "reverse"


class EventType(str, enum.Enum):
    TASK_CREATED = "TASK_CREATED"
    TASK_STARTED = "TASK_STARTED"
    TASK_FINISHED = "TASK_FINISHED"
    PHASE_STARTED = "PHASE_STARTED"
    PHASE_FINISHED = "PHASE_FINISHED"
    NODE_STARTED = "NODE_STARTED"
    NODE_FINISHED = "NODE_FINISHED"
    NODE_FAILED = "NODE_FAILED"
    ARTIFACT_REGISTERED = "ARTIFACT_REGISTERED"
    PARAMETER_USED = "PARAMETER_USED"
    CONFIG_SNAPSHOT_CREATED = "CONFIG_SNAPSHOT_CREATED"
    STATE_WINDOW_ALIGNED = "STATE_WINDOW_ALIGNED"
    DATA_DERIVED = "DATA_DERIVED"
    DATASET_CREATED = "DATASET_CREATED"
    MODEL_TRAINED = "MODEL_TRAINED"
    INFERENCE_FINISHED = "INFERENCE_FINISHED"


class ProcessingStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


class ActorType(str, enum.Enum):
    USER = "user"
    SYSTEM = "system"
    AGENT = "agent"


class AuditAction(str, enum.Enum):
    VIEW_EXPERIMENT = "view_experiment"
    VIEW_TASK = "view_task"
    QUERY_GRAPH = "query_graph"
    DOWNLOAD_DATA = "download_data"
    GENERATE_REPRODUCIBILITY_PACKAGE = "generate_reproducibility_package"
    MODIFY_RELATION = "modify_relation"
    MANUAL_RECORD = "manual_record"
    AGENT_CALL_TOOL = "agent_call_tool"
    AGENT_GENERATE_REPORT = "agent_generate_report"
    DELETE_OR_ARCHIVE = "delete_or_archive"


class Role(str, enum.Enum):
    RESEARCHER = "researcher"
    ENGINEER = "engineer"
    DATA_MANAGER = "data_manager"
    ADMIN = "admin"
    AGENT = "agent"
