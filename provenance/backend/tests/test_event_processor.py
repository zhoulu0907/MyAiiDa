"""事件处理 / 图谱生成测试（TC-EVT-001~011, TC-GRP-001~012）。"""

from __future__ import annotations

from sqlalchemy import func, select

from app.models import (
    ConfigSnapshot,
    DataArtifact,
    ExecutionNode,
    ExperimentRun,
    ParameterSet,
    Phase,
    ProvenanceEdge,
    RawEvent,
    StateTimeWindow,
    Task,
)
from app.models.enums import (
    EdgeType,
    GraphNodeType,
    NodeStatus,
    ProcessingStatus,
    QualityStatus,
)
from app.services.edge_service import ensure_edge
from app.services.event_processor import ingest_events, replay_event


def evt(eid: str, etype: str, **kw) -> dict:
    e = {
        "event_id": eid,
        "event_type": etype,
        "source_system": "test-sys",
        "event_time": "2026-06-26T10:00:00.000Z",
        "trace_id": "trace_1",
    }
    e.update(kw)
    return e


def edge_set(db) -> set:
    return {
        (e.edge_type, e.source_type, e.source_id, e.target_id)
        for e in db.execute(select(ProvenanceEdge)).scalars()
    }


# TC-EVT-001 单条事件接入并落库
def test_single_node_finished_creates_node_and_artifact(db):
    ev = evt(
        "e1",
        "NODE_FINISHED",
        task_id="t1",
        phase_id="p1",
        node_id="n1",
        operator_id="u1",
        payload={
            "status": "success",
            "outputs": [
                {
                    "artifact_id": "out1",
                    "artifact_name": "out.csv",
                    "artifact_type": "processed_data",
                    "storage_type": "object",
                    "storage_uri": "s3://b/out.csv",
                    "checksum": "abc",
                }
            ],
            "runtime": {"start_time": "2026-06-26T09:59:00Z", "end_time": "2026-06-26T10:00:00Z"},
        },
    )
    r = ingest_events(db, [ev])[0]
    assert r.processing_status == ProcessingStatus.PROCESSED
    assert r.duplicated is False

    node = db.execute(select(ExecutionNode).where(ExecutionNode.node_id == "n1")).scalar_one()
    assert node.status == NodeStatus.SUCCESS
    art = db.execute(select(DataArtifact).where(DataArtifact.artifact_id == "out1")).scalar_one()
    assert art.created_by_node_id == "n1"
    raw = db.execute(select(RawEvent).where(RawEvent.event_id == "e1")).scalar_one()
    assert raw.raw_payload["event_id"] == "e1"


# TC-EVT-002 幂等：重复 event_id 不重复生成
def test_idempotent_duplicate_event_id(db):
    ev = evt(
        "e2",
        "TASK_CREATED",
        task_id="t_dup",
        payload={"task_name": "dup", "task_type": "calibration", "owner_id": "u"},
    )
    r1 = ingest_events(db, [ev])[0]
    r2 = ingest_events(db, [ev])[0]
    assert r1.duplicated is False
    assert r2.duplicated is True
    assert (
        db.execute(select(func.count()).select_from(Task).where(Task.task_id == "t_dup")).scalar()
        == 1
    )


# TC-EVT-006 / TC-GRP-004/5/6 NODE_FINISHED 自动建 USED/GENERATED/DERIVED_FROM
def test_node_finished_edges(db):
    ingest_events(
        db,
        [
            evt(
                "e_raw",
                "ARTIFACT_REGISTERED",
                artifact_id="raw_1",
                payload={
                    "artifact_name": "raw",
                    "artifact_type": "raw_data",
                    "storage_type": "object",
                    "storage_uri": "s3://raw",
                    "checksum": "c",
                    "owner_id": "u",
                },
            )
        ],
    )
    ev = evt(
        "e3",
        "NODE_FINISHED",
        node_id="n3",
        payload={
            "status": "success",
            "inputs": [{"artifact_id": "raw_1", "artifact_type": "raw_data"}],
            "outputs": [
                {
                    "artifact_id": "proc_1",
                    "artifact_name": "p",
                    "artifact_type": "processed_data",
                    "storage_type": "object",
                    "storage_uri": "s3://p",
                    "checksum": "x",
                }
            ],
            "derived_from": ["raw_1"],
        },
    )
    ingest_events(db, [ev])
    es = edge_set(db)
    assert (EdgeType.USED, GraphNodeType.NODE, "n3", "raw_1") in es
    assert (EdgeType.GENERATED, GraphNodeType.NODE, "n3", "proc_1") in es
    assert (EdgeType.DERIVED_FROM, GraphNodeType.ARTIFACT, "proc_1", "raw_1") in es


# TC-EVT-007 缺失上游创建 placeholder
def test_missing_upstream_creates_placeholder(db):
    ev = evt(
        "e4",
        "NODE_FINISHED",
        node_id="n4",
        payload={
            "status": "success",
            "inputs": [{"artifact_id": "raw_missing", "artifact_type": "raw_data"}],
            "outputs": [],
        },
    )
    ingest_events(db, [ev])
    art = db.execute(
        select(DataArtifact).where(DataArtifact.artifact_id == "raw_missing")
    ).scalar_one()
    assert art.quality_status == QualityStatus.INCOMPLETE
    assert art.metadata_.get("placeholder") is True


# TC-EVT-008 / TC-GRP-001/2/3 TASK→PHASE→NODE CONTAINS 链
def test_contains_chain(db):
    ingest_events(
        db,
        [
            evt(
                "e_t",
                "TASK_CREATED",
                task_id="t5",
                payload={"task_name": "T", "task_type": "calibration", "owner_id": "u"},
            ),
            evt(
                "e_p",
                "PHASE_STARTED",
                task_id="t5",
                phase_id="ph5",
                payload={"phase_name": "P", "phase_order": 1},
            ),
            evt(
                "e_n",
                "NODE_STARTED",
                task_id="t5",
                phase_id="ph5",
                node_id="n5",
                payload={"node_type": "compute", "node_name": "N"},
            ),
        ],
    )
    es = edge_set(db)
    assert (EdgeType.CONTAINS, GraphNodeType.TASK, "t5", "ph5") in es
    assert (EdgeType.CONTAINS, GraphNodeType.PHASE, "ph5", "n5") in es


# TC-EVT-009 失败事件可重放
def test_failed_event_replay(db):
    raw = RawEvent(
        event_id="e_fail",
        event_type="NODE_FINISHED",
        source_system="x",
        event_time="2026-06-26T10:00:00Z",
        raw_payload={
            "event_id": "e_fail",
            "event_type": "NODE_FINISHED",
            "source_system": "x",
            "event_time": "2026-06-26T10:00:00Z",
            "node_id": "n_replay",
            "payload": {"status": "success", "outputs": []},
        },
        processing_status=ProcessingStatus.FAILED,
        error="previous failure",
    )
    db.add(raw)
    db.commit()
    r = replay_event(db, "e_fail")
    assert r.processing_status == ProcessingStatus.PROCESSED
    db.execute(
        select(ExecutionNode).where(ExecutionNode.node_id == "n_replay")
    ).scalar_one()


# TC-EVT-010 / TC-QLT-004 状态窗口对齐建 ALIGNED_WITH + 质量降级
def test_state_window_aligned_and_quality_downgrade(db):
    ingest_events(
        db,
        [
            evt(
                "e_n7",
                "NODE_STARTED",
                node_id="n7",
                payload={"node_type": "experiment", "node_name": "exp"},
            )
        ],
    )
    ingest_events(
        db,
        [
            evt(
                "e_sw",
                "STATE_WINDOW_ALIGNED",
                state_window_id="sw7",
                target_type="node",
                target_id="n7",
                payload={
                    "start_time": "2026-06-26T09:00:00Z",
                    "end_time": "2026-06-26T10:00:00Z",
                    "abnormal_flags": {"vibration": True},
                },
            )
        ],
    )
    sw = db.execute(
        select(StateTimeWindow).where(StateTimeWindow.state_window_id == "sw7")
    ).scalar_one()
    assert sw.abnormal_flags == {"vibration": True}
    es = edge_set(db)
    assert (EdgeType.ALIGNED_WITH, GraphNodeType.NODE, "n7", "sw7") in es
    exp = db.execute(
        select(ExperimentRun).where(ExperimentRun.node_id == "n7")
    ).scalar_one()
    assert exp.quality_status == QualityStatus.WARNING


# TC-EVT-011 / TC-GRP-011 二期事件入库但不建模
def test_model_trained_no_graph_modeling(db):
    ingest_events(
        db,
        [
            evt(
                "e_m",
                "MODEL_TRAINED",
                payload={"model_id": "m1", "task_id": "t_m"},
            )
        ],
    )
    assert db.execute(select(ProvenanceEdge)).scalars().all() == []
    raw = db.execute(select(RawEvent).where(RawEvent.event_id == "e_m")).scalar_one()
    assert raw.processing_status == ProcessingStatus.PROCESSED


# TC-GRP-007 节点使用参数集
def test_parameter_used_edge(db):
    ingest_events(
        db,
        [
            evt(
                "e_pu",
                "PARAMETER_USED",
                node_id="n10",
                payload={
                    "parameter_set_id": "ps10",
                    "name": "P",
                    "parameters": {"a": 1},
                    "created_by": "u",
                },
            )
        ],
    )
    ps = db.execute(
        select(ParameterSet).where(ParameterSet.parameter_set_id == "ps10")
    ).scalar_one()
    assert ps.hash
    assert (EdgeType.USED, GraphNodeType.NODE, "n10", "ps10") in edge_set(db)


# TC-GRP-008 配置快照 USED + SNAPSHOT_OF
def test_config_snapshot_edges(db):
    ingest_events(
        db,
        [
            evt(
                "e_cs",
                "CONFIG_SNAPSHOT_CREATED",
                config_snapshot_id="cs11",
                node_id="n11",
                payload={
                    "snapshot_time": "2026-06-26T09:00:00Z",
                    "hardware_topology": {"dev": 1},
                    "created_by": "u",
                },
            )
        ],
    )
    cs = db.execute(
        select(ConfigSnapshot).where(ConfigSnapshot.config_snapshot_id == "cs11")
    ).scalar_one()
    assert cs.hash
    es = edge_set(db)
    assert (EdgeType.USED, GraphNodeType.NODE, "n11", "cs11") in es


# TC-GRP-012 重复边去重
def test_edge_dedup(db):
    e1 = ensure_edge(
        db,
        source_type=GraphNodeType.NODE,
        source_id="n",
        target_type=GraphNodeType.ARTIFACT,
        target_id="a",
        edge_type=EdgeType.USED,
    )
    e2 = ensure_edge(
        db,
        source_type=GraphNodeType.NODE,
        source_id="n",
        target_type=GraphNodeType.ARTIFACT,
        target_id="a",
        edge_type=EdgeType.USED,
    )
    assert e1.edge_id == e2.edge_id
    assert db.execute(select(func.count()).select_from(ProvenanceEdge)).scalar() == 1


# TC-EVT-003 批量事件
def test_batch_ingest(db):
    evs = [
        evt(
            f"eb{i}",
            "TASK_CREATED",
            task_id=f"tb{i}",
            payload={"task_name": f"T{i}", "task_type": "other", "owner_id": "u"},
        )
        for i in range(3)
    ]
    rs = ingest_events(db, evs)
    assert len(rs) == 3
    assert all(r.processing_status == ProcessingStatus.PROCESSED for r in rs)
    assert db.execute(select(func.count()).select_from(Task)).scalar() == 3
