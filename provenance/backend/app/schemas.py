"""Pydantic 请求模型。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class EventCreate(BaseModel):
    """统一事件（PRD §4.1）。extra=allow 容纳 task_id/payload 等可变字段。"""

    model_config = ConfigDict(extra="allow")

    event_id: str
    event_type: str
    event_time: str
    source_system: str = "unknown"
    trace_id: str | None = None


class ArtifactCreate(BaseModel):
    artifact_name: str
    artifact_type: str
    storage_type: str = "object"
    storage_uri: str
    checksum: str | None = None
    size_bytes: int | None = None
    schema_id: str | None = None
    version: str = "1"
    owner_id: str = "unknown"
    created_by_node_id: str | None = None
    quality_status: str = "unknown"
    artifact_id: str | None = None


class ParameterSetCreate(BaseModel):
    parameter_set_id: str
    name: str
    parameters: dict
    version: str = "1"
    created_by: str = "system"


class ConfigSnapshotCreate(BaseModel):
    config_snapshot_id: str
    snapshot_time: str
    hardware_topology: dict | None = None
    software_versions: dict | None = None
    control_parameters: dict | None = None
    device_configs: dict | None = None
    environment_config: dict | None = None
    created_by: str = "system"


class ReproducibilityRequest(BaseModel):
    target_type: str
    target_id: str
    include_files: bool = False
    include_logs: bool = True
    include_state_summary: bool = True
    format: str = "json"
