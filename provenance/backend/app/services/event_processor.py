"""事件处理引擎（PRD §6 / §7.2 / §7.6 / §13）。

职责：接收事件 → 幂等落库 → 解析建模 → 生成追溯边 → 更新质量。
事件失败可重放（RawEvent.processing_status=failed → replay）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ConfigSnapshot,
    DataArtifact,
    ExecutionNode,
    ExperimentRun,
    ParameterSet,
    Phase,
    RawEvent,
    StateTimeWindow,
    Task,
)
from app.models.enums import (
    ArtifactType,
    EdgeType,
    EventType,
    GraphNodeType,
    NodeStatus,
    NodeType,
    PhaseStatus,
    ProcessingStatus,
    QualityStatus,
    StorageType,
    TaskStatus,
    TaskType,
    TriggerType,
)
from app.services.edge_service import ensure_edge
from app.services.hashing import content_hash
from app.services.ids import gen_id
from app.services.quality import has_abnormal


@dataclass
class IngestResult:
    event_id: str
    processing_status: ProcessingStatus
    duplicated: bool
    error: str | None = None


def _parse_dt(value):
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def ingest_events(db: Session, events: list[dict]) -> list[IngestResult]:
    results = [ingest_one(db, ev) for ev in events]
    db.commit()
    return results


def ingest_one(db: Session, event: dict) -> IngestResult:
    event_id = event.get("event_id")
    if not event_id:
        raise ValueError("event_id is required")

    existing = db.execute(
        select(RawEvent).where(RawEvent.event_id == event_id)
    ).scalar_one_or_none()
    if existing is not None and existing.processing_status == ProcessingStatus.PROCESSED:
        return IngestResult(event_id, ProcessingStatus.PROCESSED, True)

    event_type = EventType(event["event_type"])
    if existing is not None:
        raw = existing
        raw.event_type = event_type
        raw.processing_status = ProcessingStatus.PENDING
        raw.error = None
    else:
        raw = RawEvent(
            event_id=event_id,
            event_type=event_type,
            source_system=event.get("source_system", "unknown"),
            event_time=_parse_dt(event.get("event_time")),
            trace_id=event.get("trace_id"),
            raw_payload=event,
            processing_status=ProcessingStatus.PENDING,
        )
        db.add(raw)
    db.flush()

    try:
        with db.begin_nested():
            _dispatch(db, raw, event)
        raw.processing_status = ProcessingStatus.PROCESSED
        raw.processed_at = datetime.now(timezone.utc)
        db.flush()
        return IngestResult(event_id, ProcessingStatus.PROCESSED, False)
    except Exception as exc:  # noqa: BLE001
        raw.processing_status = ProcessingStatus.FAILED
        raw.error = str(exc)
        db.flush()
        return IngestResult(event_id, ProcessingStatus.FAILED, False, str(exc))


def replay_event(db: Session, event_id: str) -> IngestResult:
    raw = db.execute(select(RawEvent).where(RawEvent.event_id == event_id)).scalar_one_or_none()
    if raw is None:
        raise ValueError(f"event not found: {event_id}")
    result = ingest_one(db, raw.raw_payload)
    db.commit()
    return result


# ------------------------------------------------------------------ 分发


def _dispatch(db: Session, raw: RawEvent, event: dict) -> None:
    et = raw.event_type
    payload = event.get("payload") or {}
    handler = {
        EventType.TASK_CREATED: _task_created,
        EventType.TASK_STARTED: _task_started,
        EventType.TASK_FINISHED: _task_finished,
        EventType.PHASE_STARTED: _phase_started,
        EventType.PHASE_FINISHED: _phase_finished,
        EventType.NODE_STARTED: _node_started,
        EventType.NODE_FINISHED: _node_finished,
        EventType.NODE_FAILED: _node_failed,
        EventType.ARTIFACT_REGISTERED: _artifact_registered,
        EventType.PARAMETER_USED: _parameter_used,
        EventType.CONFIG_SNAPSHOT_CREATED: _config_snapshot,
        EventType.STATE_WINDOW_ALIGNED: _state_window,
        EventType.DATA_DERIVED: _data_derived,
    }.get(et)
    if handler is not None:
        handler(db, event, payload)
    # DATASET_CREATED / MODEL_TRAINED / INFERENCE_FINISHED：一期仅入库，不建模


# ------------------------------------------------------------------ Task


def _upsert_task(db: Session, task_id: str, **vals) -> Task:
    t = db.execute(select(Task).where(Task.task_id == task_id)).scalar_one_or_none()
    if t is None:
        t = Task(task_id=task_id, task_name=task_id, task_type=TaskType.OTHER, owner_id="unknown")
        db.add(t)
    for k, v in vals.items():
        if v is not None:
            setattr(t, k, v)
    db.flush()
    return t


def _task_created(db: Session, event: dict, p: dict) -> None:
    tid = event.get("task_id") or p.get("task_id")
    t = _upsert_task(
        db,
        tid,
        task_name=p.get("task_name") or tid,
        task_type=TaskType(p.get("task_type", "other")),
        objective=p.get("objective"),
        owner_id=p.get("owner_id", "unknown"),
        workflow_template_id=p.get("workflow_template_id"),
        parent_task_id=p.get("parent_task_id") or event.get("parent_task_id"),
        status=TaskStatus(p.get("status", "draft")),
    )
    if t.parent_task_id:
        ensure_edge(
            db,
            source_type=GraphNodeType.TASK,
            source_id=t.parent_task_id,
            target_type=GraphNodeType.TASK,
            target_id=tid,
            edge_type=EdgeType.CONTAINS,
        )


def _task_started(db: Session, event: dict, p: dict) -> None:
    t = _upsert_task(db, event.get("task_id"))
    t.status = TaskStatus.RUNNING
    rt = p.get("runtime") or {}
    if rt.get("start_time"):
        t.start_time = _parse_dt(rt["start_time"])


def _task_finished(db: Session, event: dict, p: dict) -> None:
    tid = event.get("task_id")
    t = _upsert_task(db, tid)
    t.status = TaskStatus(p.get("status", "success"))
    rt = p.get("runtime") or {}
    if rt.get("end_time"):
        t.end_time = _parse_dt(rt["end_time"])
    for dep in p.get("depends_on", []):
        ensure_edge(
            db,
            source_type=GraphNodeType.TASK,
            source_id=tid,
            target_type=GraphNodeType.TASK,
            target_id=dep,
            edge_type=EdgeType.DEPENDS_ON,
        )


# ------------------------------------------------------------------ Phase


def _phase_started(db: Session, event: dict, p: dict) -> None:
    tid = event.get("task_id")
    pid = event.get("phase_id") or p.get("phase_id")
    ph = db.execute(select(Phase).where(Phase.phase_id == pid)).scalar_one_or_none()
    if ph is None:
        ph = Phase(phase_id=pid, task_id=tid, phase_name=pid, phase_order=0)
        db.add(ph)
    if tid:
        ph.task_id = tid
    ph.phase_name = p.get("phase_name") or ph.phase_name
    ph.phase_order = p.get("phase_order", ph.phase_order)
    ph.status = PhaseStatus(p.get("status", "running"))
    rt = p.get("runtime") or {}
    if rt.get("start_time"):
        ph.start_time = _parse_dt(rt["start_time"])
    db.flush()
    if tid:
        ensure_edge(
            db,
            source_type=GraphNodeType.TASK,
            source_id=tid,
            target_type=GraphNodeType.PHASE,
            target_id=pid,
            edge_type=EdgeType.CONTAINS,
        )


def _phase_finished(db: Session, event: dict, p: dict) -> None:
    pid = event.get("phase_id")
    ph = db.execute(select(Phase).where(Phase.phase_id == pid)).scalar_one_or_none()
    if ph is None:
        return
    ph.status = PhaseStatus(p.get("status", "success"))
    rt = p.get("runtime") or {}
    if rt.get("end_time"):
        ph.end_time = _parse_dt(rt["end_time"])


# ------------------------------------------------------------------ Node


def _upsert_node(db: Session, nid: str, **vals) -> ExecutionNode:
    n = db.execute(select(ExecutionNode).where(ExecutionNode.node_id == nid)).scalar_one_or_none()
    if n is None:
        n = ExecutionNode(node_id=nid, node_type=NodeType.COMPUTE, node_name=nid)
        db.add(n)
    for k, v in vals.items():
        if v is not None:
            setattr(n, k, v)
    db.flush()
    return n


def _ensure_experiment_run(db: Session, nid: str, p: dict) -> ExperimentRun:
    exp = db.execute(
        select(ExperimentRun).where(ExperimentRun.node_id == nid)
    ).scalar_one_or_none()
    if exp is None:
        eid = p.get("experiment_id") or f"exp_{nid}"
        exp = ExperimentRun(
            experiment_id=eid,
            node_id=nid,
            experiment_type=p.get("experiment_type", ""),
            purpose=p.get("purpose"),
        )
        db.add(exp)
        db.flush()
    return exp


def _node_started(db: Session, event: dict, p: dict) -> None:
    nid = event.get("node_id")
    n = _upsert_node(
        db,
        nid,
        task_id=event.get("task_id"),
        phase_id=event.get("phase_id"),
        node_type=NodeType(p.get("node_type", "compute")),
        node_name=p.get("node_name"),
        operator_id=event.get("operator_id"),
        trigger_type=TriggerType(p.get("trigger_type", "api")) if p.get("trigger_type") else None,
    )
    n.status = NodeStatus.RUNNING
    rt = p.get("runtime") or {}
    if rt.get("start_time"):
        n.start_time = _parse_dt(rt["start_time"])
    if n.phase_id:
        ensure_edge(
            db,
            source_type=GraphNodeType.PHASE,
            source_id=n.phase_id,
            target_type=GraphNodeType.NODE,
            target_id=nid,
            edge_type=EdgeType.CONTAINS,
        )
    if n.node_type == NodeType.EXPERIMENT:
        _ensure_experiment_run(db, nid, p)


def _node_failed(db: Session, event: dict, p: dict) -> None:
    nid = event.get("node_id")
    n = _upsert_node(
        db,
        nid,
        task_id=event.get("task_id"),
        phase_id=event.get("phase_id"),
        operator_id=event.get("operator_id"),
    )
    n.status = NodeStatus.FAILED
    n.error_code = p.get("error_code")
    n.error_message = p.get("error_message")
    rt = p.get("runtime") or {}
    if rt.get("end_time"):
        n.end_time = _parse_dt(rt["end_time"])
    _process_node_io(db, event, p, n)


def _node_finished(db: Session, event: dict, p: dict) -> None:
    nid = event.get("node_id")
    n = _upsert_node(
        db,
        nid,
        task_id=event.get("task_id"),
        phase_id=event.get("phase_id"),
        node_type=NodeType(p.get("node_type", "compute")),
        node_name=p.get("node_name"),
        operator_id=event.get("operator_id"),
    )
    n.status = NodeStatus(p.get("status", "success"))
    rt = p.get("runtime") or {}
    if rt.get("start_time"):
        n.start_time = _parse_dt(rt["start_time"])
    if rt.get("end_time"):
        n.end_time = _parse_dt(rt["end_time"])
    if n.start_time and n.end_time:
        n.runtime_seconds = (n.end_time - n.start_time).total_seconds()
    if n.phase_id:
        ensure_edge(
            db,
            source_type=GraphNodeType.PHASE,
            source_id=n.phase_id,
            target_type=GraphNodeType.NODE,
            target_id=nid,
            edge_type=EdgeType.CONTAINS,
        )
    _process_node_io(db, event, p, n)
    if n.node_type == NodeType.EXPERIMENT:
        _ensure_experiment_run(db, nid, p)


def _process_node_io(db: Session, event: dict, p: dict, n: ExecutionNode) -> None:
    nid = n.node_id
    # inputs → USED（缺失则建 placeholder）
    for inp in p.get("inputs", []):
        aid = inp.get("artifact_id")
        if not aid:
            continue
        _ensure_artifact_placeholder(db, aid, inp)
        ensure_edge(
            db,
            source_type=GraphNodeType.NODE,
            source_id=nid,
            target_type=GraphNodeType.ARTIFACT,
            target_id=aid,
            edge_type=EdgeType.USED,
        )
    # outputs → GENERATED
    out_ids: list[str] = []
    for out in p.get("outputs", []):
        aid = out.get("artifact_id") or gen_id("art")
        _upsert_artifact(
            db,
            aid,
            name=out.get("artifact_name", aid),
            artifact_type=ArtifactType(out.get("artifact_type", "processed_data")),
            storage_type=StorageType(out.get("storage_type", "object")),
            storage_uri=out.get("storage_uri", ""),
            checksum=out.get("checksum"),
            size_bytes=out.get("size_bytes"),
            owner_id=out.get("owner_id", event.get("operator_id", "unknown")),
            created_by_node_id=nid,
        )
        ensure_edge(
            db,
            source_type=GraphNodeType.NODE,
            source_id=nid,
            target_type=GraphNodeType.ARTIFACT,
            target_id=aid,
            edge_type=EdgeType.GENERATED,
        )
        out_ids.append(aid)
    # DERIVED_FROM
    derived_sources = p.get("derived_from") or (
        [i.get("artifact_id") for i in p.get("inputs", []) if i.get("artifact_id")]
        if (p.get("inputs") and out_ids)
        else []
    )
    for oid in out_ids:
        for sid in derived_sources:
            ensure_edge(
                db,
                source_type=GraphNodeType.ARTIFACT,
                source_id=oid,
                target_type=GraphNodeType.ARTIFACT,
                target_id=sid,
                edge_type=EdgeType.DERIVED_FROM,
            )


# ------------------------------------------------------------------ Artifact


def _ensure_artifact_placeholder(db: Session, aid: str, data: dict) -> DataArtifact:
    a = db.execute(
        select(DataArtifact).where(DataArtifact.artifact_id == aid)
    ).scalar_one_or_none()
    if a is None:
        a = DataArtifact(
            artifact_id=aid,
            artifact_name=data.get("artifact_name", aid),
            artifact_type=ArtifactType(data.get("artifact_type", "raw_data")),
            storage_type=StorageType(data.get("storage_type", "external")),
            storage_uri=data.get("storage_uri", "placeholder://unknown"),
            owner_id="unknown",
            quality_status=QualityStatus.INCOMPLETE,
            metadata_={"placeholder": True},
        )
        db.add(a)
        db.flush()
    return a


def _upsert_artifact(
    db: Session,
    aid: str,
    *,
    name: str,
    artifact_type: ArtifactType,
    storage_type: StorageType,
    storage_uri: str,
    checksum: str | None = None,
    size_bytes: int | None = None,
    owner_id: str = "unknown",
    version: str = "1",
    created_by_node_id: str | None = None,
) -> DataArtifact:
    a = db.execute(
        select(DataArtifact).where(DataArtifact.artifact_id == aid)
    ).scalar_one_or_none()
    if a is None:
        a = DataArtifact(
            artifact_id=aid,
            artifact_name=name,
            artifact_type=artifact_type,
            storage_type=storage_type,
            storage_uri=storage_uri,
            checksum=checksum,
            size_bytes=size_bytes,
            owner_id=owner_id,
            version=version,
            created_by_node_id=created_by_node_id,
        )
        db.add(a)
        db.flush()
    else:
        a.artifact_name = name or a.artifact_name
        a.artifact_type = artifact_type
        a.storage_type = storage_type
        a.storage_uri = storage_uri or a.storage_uri
        if checksum is not None:
            a.checksum = checksum
        if size_bytes is not None:
            a.size_bytes = size_bytes
        if created_by_node_id is not None:
            a.created_by_node_id = created_by_node_id
        a.metadata_.pop("placeholder", None)
        if a.quality_status == QualityStatus.INCOMPLETE:
            a.quality_status = QualityStatus.UNKNOWN
    return a


def _artifact_registered(db: Session, event: dict, p: dict) -> None:
    aid = p.get("artifact_id") or event.get("artifact_id")
    a = _upsert_artifact(
        db,
        aid,
        name=p.get("artifact_name", aid),
        artifact_type=ArtifactType(p.get("artifact_type", "raw_data")),
        storage_type=StorageType(p.get("storage_type", "object")),
        storage_uri=p.get("storage_uri", ""),
        checksum=p.get("checksum"),
        size_bytes=p.get("size_bytes"),
        owner_id=p.get("owner_id", "unknown"),
        version=p.get("version", "1"),
    )
    cbn = p.get("created_by_node_id") or event.get("node_id")
    if cbn:
        a.created_by_node_id = cbn
        ensure_edge(
            db,
            source_type=GraphNodeType.NODE,
            source_id=cbn,
            target_type=GraphNodeType.ARTIFACT,
            target_id=aid,
            edge_type=EdgeType.GENERATED,
        )


# ------------------------------------------------------------------ Parameter / Config


def _parameter_used(db: Session, event: dict, p: dict) -> None:
    ps_id = p.get("parameter_set_id") or event.get("parameter_set_id")
    params = p.get("parameters") or {}
    h = content_hash(params)
    ps = db.execute(select(ParameterSet).where(ParameterSet.hash == h)).scalar_one_or_none()
    if ps is None:
        ps = db.execute(
            select(ParameterSet).where(ParameterSet.parameter_set_id == ps_id)
        ).scalar_one_or_none()
    if ps is None:
        ps = ParameterSet(
            parameter_set_id=ps_id,
            name=p.get("name", ps_id),
            version=str(p.get("version", "1")),
            parameters=params,
            hash=h,
            created_by=p.get("created_by", "system"),
        )
        db.add(ps)
        db.flush()
    nid = event.get("node_id")
    if nid:
        ensure_edge(
            db,
            source_type=GraphNodeType.NODE,
            source_id=nid,
            target_type=GraphNodeType.PARAMETER,
            target_id=ps.parameter_set_id,
            edge_type=EdgeType.USED,
        )


def _config_snapshot(db: Session, event: dict, p: dict) -> None:
    cs_id = p.get("config_snapshot_id") or event.get("config_snapshot_id")
    fields = {
        "hardware_topology": p.get("hardware_topology"),
        "software_versions": p.get("software_versions"),
        "control_parameters": p.get("control_parameters"),
        "device_configs": p.get("device_configs"),
        "environment_config": p.get("environment_config"),
    }
    h = content_hash({k: v for k, v in fields.items() if v is not None})
    cs = db.execute(
        select(ConfigSnapshot).where(ConfigSnapshot.config_snapshot_id == cs_id)
    ).scalar_one_or_none()
    if cs is None:
        cs = ConfigSnapshot(
            config_snapshot_id=cs_id,
            snapshot_time=_parse_dt(p.get("snapshot_time")) or datetime.now(timezone.utc),
            hash=h,
            created_by=p.get("created_by", "system"),
            **{k: v for k, v in fields.items() if v is not None},
        )
        db.add(cs)
        db.flush()
    nid = event.get("node_id")
    if nid:
        ensure_edge(
            db,
            source_type=GraphNodeType.NODE,
            source_id=nid,
            target_type=GraphNodeType.CONFIG,
            target_id=cs_id,
            edge_type=EdgeType.USED,
        )
    exp_id = p.get("experiment_id")
    if exp_id:
        ensure_edge(
            db,
            source_type=GraphNodeType.CONFIG,
            source_id=cs_id,
            target_type=GraphNodeType.EXPERIMENT,
            target_id=exp_id,
            edge_type=EdgeType.SNAPSHOT_OF,
        )


# ------------------------------------------------------------------ State window


def _state_window(db: Session, event: dict, p: dict) -> None:
    sw_id = p.get("state_window_id") or event.get("state_window_id")
    target_type_value = p.get("target_type") or event.get("target_type")
    tgt_type = GraphNodeType(target_type_value)
    tgt_id = p.get("target_id") or event.get("target_id")
    abn = p.get("abnormal_flags") or {}
    sw = db.execute(
        select(StateTimeWindow).where(StateTimeWindow.state_window_id == sw_id)
    ).scalar_one_or_none()
    if sw is None:
        sw = StateTimeWindow(
            state_window_id=sw_id,
            target_type=tgt_type,
            target_id=tgt_id,
            start_time=_parse_dt(p.get("start_time")),
            end_time=_parse_dt(p.get("end_time")),
            time_precision_ms=p.get("time_precision_ms", 0),
            timeseries_query=p.get("timeseries_query"),
            snapshot_summary=p.get("snapshot_summary"),
            abnormal_flags=abn,
        )
        db.add(sw)
        db.flush()
    ensure_edge(
        db,
        source_type=tgt_type,
        source_id=tgt_id,
        target_type=GraphNodeType.STATE_WINDOW,
        target_id=sw_id,
        edge_type=EdgeType.ALIGNED_WITH,
    )
    if has_abnormal(abn):
        _downgrade_quality(db, tgt_type, tgt_id)


def _downgrade_quality(db: Session, tgt_type: GraphNodeType, tgt_id: str) -> None:
    if tgt_type == GraphNodeType.EXPERIMENT:
        exp = db.execute(
            select(ExperimentRun).where(ExperimentRun.experiment_id == tgt_id)
        ).scalar_one_or_none()
        if exp:
            exp.quality_status = QualityStatus.WARNING
    elif tgt_type == GraphNodeType.NODE:
        exp = db.execute(
            select(ExperimentRun).where(ExperimentRun.node_id == tgt_id)
        ).scalar_one_or_none()
        if exp:
            exp.quality_status = QualityStatus.WARNING


# ------------------------------------------------------------------ Data derived


def _data_derived(db: Session, event: dict, p: dict) -> None:
    out_id = p.get("artifact_id") or event.get("artifact_id")
    _ensure_artifact_placeholder(db, out_id, p)
    for src in p.get("derived_from", []):
        _ensure_artifact_placeholder(db, src, p)
        ensure_edge(
            db,
            source_type=GraphNodeType.ARTIFACT,
            source_id=out_id,
            target_type=GraphNodeType.ARTIFACT,
            target_id=src,
            edge_type=EdgeType.DERIVED_FROM,
        )
