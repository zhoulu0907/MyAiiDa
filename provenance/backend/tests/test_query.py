"""追溯查询测试（TC-QRY-001~009）。"""

from __future__ import annotations

from sqlalchemy import select

from app.models import ExecutionNode
from app.models.enums import NodeStatus, NodeType
from app.services.event_processor import ingest_events
from app.services.query_service import (
    artifact_downstream,
    artifact_upstream,
    experiment_detail,
    state_window_affected,
    task_graph,
)


def evt(eid, etype, **kw):
    e = {
        "event_id": eid,
        "event_type": etype,
        "source_system": "test",
        "event_time": "2026-06-26T10:00:00Z",
        "trace_id": "t1",
    }
    e.update(kw)
    return e


def build_chain(db):
    """构建 raw_a → n1 → mid → n2 → final 的追溯链。"""
    ingest_events(
        db,
        [
            evt(
                "c_task",
                "TASK_CREATED",
                task_id="ct",
                payload={"task_name": "CT", "task_type": "calibration", "owner_id": "u"},
            ),
            evt(
                "c_phase",
                "PHASE_STARTED",
                task_id="ct",
                phase_id="cph",
                payload={"phase_name": "P", "phase_order": 1},
            ),
            evt(
                "c_raw",
                "ARTIFACT_REGISTERED",
                artifact_id="raw_a",
                payload={
                    "artifact_name": "raw",
                    "artifact_type": "raw_data",
                    "storage_type": "object",
                    "storage_uri": "s3://raw",
                    "checksum": "c1",
                    "owner_id": "u",
                },
            ),
            evt(
                "c_n1",
                "NODE_FINISHED",
                task_id="ct",
                phase_id="cph",
                node_id="n1",
                payload={
                    "status": "success",
                    "inputs": [{"artifact_id": "raw_a", "artifact_type": "raw_data"}],
                    "outputs": [
                        {
                            "artifact_id": "mid",
                            "artifact_name": "m",
                            "artifact_type": "processed_data",
                            "storage_type": "object",
                            "storage_uri": "s3://m",
                            "checksum": "c2",
                        }
                    ],
                    "derived_from": ["raw_a"],
                },
            ),
            evt(
                "c_n2",
                "NODE_FINISHED",
                task_id="ct",
                phase_id="cph",
                node_id="n2",
                payload={
                    "status": "success",
                    "inputs": [{"artifact_id": "mid", "artifact_type": "processed_data"}],
                    "outputs": [
                        {
                            "artifact_id": "final",
                            "artifact_name": "f",
                            "artifact_type": "report",
                            "storage_type": "object",
                            "storage_uri": "s3://f",
                            "checksum": "c3",
                        }
                    ],
                    "derived_from": ["mid"],
                },
            ),
        ],
    )


def _ids(result) -> set:
    return {n["id"] for n in result["nodes"]}


# TC-QRY-003 上游反查
def test_artifact_upstream(db):
    build_chain(db)
    r = artifact_upstream(db, "final", depth=5)
    ids = _ids(r)
    assert {"final", "n2", "mid", "n1", "raw_a"} <= ids


# TC-QRY-004 下游影响
def test_artifact_downstream(db):
    build_chain(db)
    r = artifact_downstream(db, "raw_a", depth=5)
    ids = _ids(r)
    assert {"raw_a", "n1", "mid", "n2", "final"} <= ids


# TC-QRY-008 深度限制
def test_upstream_depth_limit(db):
    build_chain(db)
    r = artifact_upstream(db, "final", depth=1)
    ids = _ids(r)
    assert "n2" in ids
    assert "n1" not in ids  # 深度1 不应到达


# TC-QRY-001 任务完整图谱
def test_task_graph_returns_full_structure(db):
    build_chain(db)
    g = task_graph(db, "ct")
    ids = _ids(g)
    assert {"ct", "cph", "n1", "n2", "raw_a", "mid", "final"} <= ids


# TC-QRY-002 only_actual_path
def test_task_graph_only_actual_path(db):
    build_chain(db)
    # 手动插入一个 pending 节点
    db.add(
        ExecutionNode(
            node_id="n_pending",
            task_id="ct",
            node_name="p",
            node_type=NodeType.COMPUTE,
            status=NodeStatus.PENDING,
        )
    )
    db.commit()
    g_all = task_graph(db, "ct", only_actual_path=False)
    g_actual = task_graph(db, "ct", only_actual_path=True)
    assert "n_pending" in _ids(g_all)
    assert "n_pending" not in _ids(g_actual)
    assert "n1" in _ids(g_actual)  # success 保留


# TC-QRY-006 实验追溯聚合
def test_experiment_detail(db):
    ingest_events(
        db,
        [
            evt(
                "x_n",
                "NODE_STARTED",
                node_id="xn",
                payload={"node_type": "experiment", "node_name": "exp"},
            ),
            evt(
                "x_nf",
                "NODE_FINISHED",
                node_id="xn",
                payload={
                    "status": "success",
                    "outputs": [
                        {
                            "artifact_id": "xout",
                            "artifact_name": "o",
                            "artifact_type": "processed_data",
                            "storage_type": "object",
                            "storage_uri": "s3://o",
                        }
                    ],
                },
            ),
        ],
    )
    detail = experiment_detail(db, "exp_xn")
    assert detail is not None
    assert detail["experiment"]["experiment_id"] == "exp_xn"
    assert any(a["artifact_id"] == "xout" for a in detail["artifacts"])


# TC-QRY-007 状态窗口影响范围
def test_state_window_affected(db):
    build_chain(db)
    ingest_events(
        db,
        [
            evt(
                "sw1",
                "STATE_WINDOW_ALIGNED",
                state_window_id="sw1",
                target_type="node",
                target_id="n1",
                payload={
                    "start_time": "2026-06-26T09:00:00Z",
                    "end_time": "2026-06-26T11:00:00Z",
                },
            )
        ],
    )
    r = state_window_affected(db, "sw1")
    ids = _ids(r)
    assert "sw1" in ids
    assert "n1" in ids  # 直接对齐


# TC-QRY-009 图谱可 JSON 序列化（导出）
def test_graph_export_jsonable(db):
    import json

    build_chain(db)
    g = task_graph(db, "ct")
    s = json.dumps(g)  # 不抛异常即可
    assert "nodes" in s


# 通用溯源 lineage：按起点类型分流
def test_lineage_task_returns_data_lineage(db):
    from app.services.query_service import lineage

    build_chain(db)
    g = lineage(db, "task", "ct")
    ids = {n["id"] for n in g["nodes"]}
    # task 起点返回数据血缘（node + artifact），不含 task/phase 结构
    assert {"n1", "n2", "raw_a", "mid", "final"} <= ids
    assert "cph" not in ids


def test_lineage_artifact_upstream(db):
    from app.services.query_service import lineage

    build_chain(db)
    g = lineage(db, "artifact", "final", "upstream")
    assert "n2" in {n["id"] for n in g["nodes"]}


def test_lineage_node_downstream(db):
    from app.services.query_service import lineage

    build_chain(db)
    g = lineage(db, "node", "n1", "downstream", 3)
    ids = {n["id"] for n in g["nodes"]}
    assert "n1" in ids
    assert "mid" in ids  # n1 GENERATED mid


def test_lineage_experiment_via_node(db):
    from app.services.query_service import lineage

    build_chain(db)
    # ct 链无 experiment，验证 experiment 不存在时返回空（不报错）
    g = lineage(db, "experiment", "nonexistent")
    assert g["nodes"] == []


# task 起点的图谱应是「数据血缘」而非「执行结构」，与任务追溯页流程图区分
def test_task_lineage_is_data_not_structure(db):
    from app.services.query_service import lineage, task_data_lineage

    build_chain(db)
    g = lineage(db, "task", "ct")
    types = {n["node_type"] for n in g["nodes"]}
    assert "phase" not in types  # 数据血缘不含 phase 结构
    assert "node" in types and "artifact" in types
    edge_types = {e["edge_type"] for e in g["edges"]}
    assert "CONTAINS" not in edge_types  # 不含结构边
    assert "GENERATED" in edge_types and "USED" in edge_types
    # task_data_lineage 与 task_graph 内容不同（后者含 phase/CONTAINS）
    from app.services.query_service import task_graph

    full = task_graph(db, "ct")
    assert "phase" in {n["node_type"] for n in full["nodes"]}
    assert task_data_lineage(db, "ct")["nodes"]  # 非空
