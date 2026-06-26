"""追溯查询服务（PRD §4.2–4.6 / §7.6–7.9）。

基于 ProvenanceEdge 边表与各业务表组装图谱与上下游。
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import inspect as sqla_inspect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ConfigSnapshot,
    DataArtifact,
    ExecutionNode,
    ExperimentRun,
    ParameterSet,
    Phase,
    ProvenanceEdge,
    StateTimeWindow,
    Task,
)
from app.models.enums import EdgeType, GraphNodeType, NodeStatus

_ACTUAL_NODE_STATUSES = {NodeStatus.RUNNING, NodeStatus.SUCCESS, NodeStatus.FAILED}
_MODEL_BY_TYPE: dict[GraphNodeType, type] = {
    GraphNodeType.TASK: Task,
    GraphNodeType.PHASE: Phase,
    GraphNodeType.NODE: ExecutionNode,
    GraphNodeType.EXPERIMENT: ExperimentRun,
    GraphNodeType.ARTIFACT: DataArtifact,
    GraphNodeType.PARAMETER: ParameterSet,
    GraphNodeType.CONFIG: ConfigSnapshot,
    GraphNodeType.STATE_WINDOW: StateTimeWindow,
}


def _serialize(obj) -> dict:
    if obj is None:
        return None
    out: dict = {}
    for attr in sqla_inspect(obj).mapper.column_attrs:
        value = getattr(obj, attr.key)
        if isinstance(value, enum.Enum):
            value = value.value
        elif isinstance(value, datetime):
            value = value.isoformat()
        out[attr.key] = value
    return out


def _load(db: Session, gtype: GraphNodeType, gid: str) -> dict | None:
    model = _MODEL_BY_TYPE.get(gtype)
    if model is None:
        return {"id": gid, "node_type": gtype.value}
    id_col = _id_column_name(gtype)
    obj = db.execute(select(model).where(getattr(model, id_col) == gid)).scalar_one_or_none()
    if obj is None:
        return None
    data = _serialize(obj)
    # 执行节点的子类型(experiment/compute/...)单独保留，避免被图谱类型 node 覆盖
    exec_subtype = data.pop("node_type", None) if gtype == GraphNodeType.NODE else None
    data["node_type"] = gtype.value
    if exec_subtype is not None:
        data["exec_type"] = exec_subtype
    data["id"] = gid
    return data


def _id_column_name(gtype: GraphNodeType) -> str:
    return {
        GraphNodeType.TASK: "task_id",
        GraphNodeType.PHASE: "phase_id",
        GraphNodeType.NODE: "node_id",
        GraphNodeType.EXPERIMENT: "experiment_id",
        GraphNodeType.ARTIFACT: "artifact_id",
        GraphNodeType.PARAMETER: "parameter_set_id",
        GraphNodeType.CONFIG: "config_snapshot_id",
        GraphNodeType.STATE_WINDOW: "state_window_id",
    }[gtype]


def _edge_dict(e: ProvenanceEdge) -> dict:
    return {
        "edge_id": e.edge_id,
        "source_type": e.source_type.value,
        "source_id": e.source_id,
        "target_type": e.target_type.value,
        "target_id": e.target_id,
        "edge_type": e.edge_type.value,
        "confidence": e.confidence,
    }


# ------------------------------------------------------------------ artifact


def artifact_upstream(db: Session, artifact_id: str, depth: int = 5) -> dict:
    """从数据产物反查上游来源（生成节点、输入数据、参数、配置）。"""
    return _trace(db, artifact_id, depth, direction="upstream")


def artifact_downstream(db: Session, artifact_id: str, depth: int = 5) -> dict:
    """从数据产物查询下游影响（使用节点、派生产物）。"""
    return _trace(db, artifact_id, depth, direction="downstream")


def _trace(db: Session, artifact_id: str, depth: int, direction: str) -> dict:
    nodes: dict[tuple, dict] = {}
    edges: list[dict] = []
    seen_artifacts: set[str] = set()
    seen_nodes: set[str] = set()
    frontier = [artifact_id]
    remaining = depth

    while frontier and remaining > 0:
        next_frontier: list[str] = []
        for aid in frontier:
            if aid in seen_artifacts:
                continue
            seen_artifacts.add(aid)
            data = _load(db, GraphNodeType.ARTIFACT, aid)
            if data:
                nodes[(GraphNodeType.ARTIFACT, aid)] = data

            if direction == "upstream":
                # 生成该 artifact 的节点：GENERATED target=aid
                for e in _edges_where(db, target_type=GraphNodeType.ARTIFACT, target_id=aid):
                    edges.append(_edge_dict(e))
                    _add_node(db, nodes, e.source_type, e.source_id)
                    if e.edge_type == EdgeType.GENERATED and e.source_type == GraphNodeType.NODE:
                        next_frontier.extend(
                            _expand_node_upstream(db, nodes, edges, e.source_id, seen_nodes)
                        )
                # 该 artifact 派生自哪些 artifact：DERIVED_FROM source=aid
                for e in _edges_where(db, source_type=GraphNodeType.ARTIFACT, source_id=aid):
                    if e.edge_type == EdgeType.DERIVED_FROM:
                        edges.append(_edge_dict(e))
                        _add_node(db, nodes, e.target_type, e.target_id)
                        if e.target_type == GraphNodeType.ARTIFACT:
                            next_frontier.append(e.target_id)
            else:  # downstream
                # 谁使用了该 artifact：USED target=aid → source=node
                for e in _edges_where(db, target_type=GraphNodeType.ARTIFACT, target_id=aid):
                    if e.edge_type == EdgeType.USED:
                        edges.append(_edge_dict(e))
                        _add_node(db, nodes, e.source_type, e.source_id)
                        if e.source_type == GraphNodeType.NODE:
                            next_frontier.extend(
                                _expand_node_downstream(db, nodes, edges, e.source_id, seen_nodes)
                            )
                # 该 artifact 派生出哪些：DERIVED_FROM target=aid → source=派生物
                for e in _edges_where(db, target_type=GraphNodeType.ARTIFACT, target_id=aid):
                    if e.edge_type == EdgeType.DERIVED_FROM:
                        edges.append(_edge_dict(e))
                        _add_node(db, nodes, e.source_type, e.source_id)
                        if e.source_type == GraphNodeType.ARTIFACT:
                            next_frontier.append(e.source_id)
        frontier = next_frontier
        remaining -= 1

    return {"nodes": list(nodes.values()), "edges": edges}


def _edges_where(db: Session, **filters) -> list[ProvenanceEdge]:
    stmt = select(ProvenanceEdge)
    for col, val in filters.items():
        stmt = stmt.where(getattr(ProvenanceEdge, col) == val)
    return list(db.execute(stmt).scalars())


def _add_node(db: Session, nodes: dict, gtype: GraphNodeType, gid: str) -> None:
    key = (gtype, gid)
    if key not in nodes:
        data = _load(db, gtype, gid)
        if data:
            nodes[key] = data


def _expand_node_upstream(
    db: Session, nodes: dict, edges: list, node_id: str, seen: set
) -> list[str]:
    if node_id in seen:
        return []
    seen.add(node_id)
    next_art: list[str] = []
    for e in _edges_where(db, source_type=GraphNodeType.NODE, source_id=node_id):
        if e.edge_type == EdgeType.USED:
            edges.append(_edge_dict(e))
            _add_node(db, nodes, e.target_type, e.target_id)
            if e.target_type == GraphNodeType.ARTIFACT:
                next_art.append(e.target_id)
    return next_art


def _expand_node_downstream(
    db: Session, nodes: dict, edges: list, node_id: str, seen: set
) -> list[str]:
    if node_id in seen:
        return []
    seen.add(node_id)
    next_art: list[str] = []
    for e in _edges_where(db, source_type=GraphNodeType.NODE, source_id=node_id):
        if e.edge_type == EdgeType.GENERATED:
            edges.append(_edge_dict(e))
            _add_node(db, nodes, e.target_type, e.target_id)
            if e.target_type == GraphNodeType.ARTIFACT:
                next_art.append(e.target_id)
    return next_art


# ------------------------------------------------------------------ task graph


def task_graph(
    db: Session,
    task_id: str,
    *,
    depth: int = 3,
    include_artifacts: bool = True,
    include_state: bool = True,
    include_logs: bool = True,
    only_actual_path: bool = False,
) -> dict:
    task = _load(db, GraphNodeType.TASK, task_id)
    nodes: dict[tuple, dict] = {}
    edges: list[dict] = []
    if task:
        nodes[(GraphNodeType.TASK, task_id)] = task

    phases = db.execute(select(Phase).where(Phase.task_id == task_id)).scalars()
    node_ids: set[str] = set()
    for ph in phases:
        d = _attach(_serialize(ph), GraphNodeType.PHASE)
        d["id"] = ph.phase_id
        nodes[(GraphNodeType.PHASE, ph.phase_id)] = d
        edges.append(
            _edge_dict_str("task", task_id, "phase", ph.phase_id, EdgeType.CONTAINS.value)
        )
    exec_nodes = db.execute(select(ExecutionNode).where(ExecutionNode.task_id == task_id)).scalars()
    actual_only = only_actual_path
    for n in exec_nodes:
        if actual_only and n.status not in _ACTUAL_NODE_STATUSES:
            continue
        d = _serialize(n)
        exec_sub = d.pop("node_type", None)
        d["node_type"] = GraphNodeType.NODE.value
        if exec_sub is not None:
            d["exec_type"] = exec_sub
        d["id"] = n.node_id
        nodes[(GraphNodeType.NODE, n.node_id)] = d
        node_ids.add(n.node_id)
        if n.phase_id and (GraphNodeType.PHASE, n.phase_id) in nodes:
            edges.append(
                _edge_dict_str("phase", n.phase_id, "node", n.node_id, EdgeType.CONTAINS.value)
            )

    if include_artifacts or include_logs:
        for nid in node_ids:
            for e in _edges_where(db, source_type=GraphNodeType.NODE, source_id=nid):
                et = e.edge_type
                if et in (EdgeType.USED, EdgeType.GENERATED):
                    _add_node(db, nodes, e.target_type, e.target_id)
                    edges.append(_edge_dict(e))

    if include_state:
        for nid in node_ids:
            for e in _edges_where(db, source_type=GraphNodeType.NODE, source_id=nid):
                if e.edge_type == EdgeType.ALIGNED_WITH:
                    _add_node(db, nodes, e.target_type, e.target_id)
                    edges.append(_edge_dict(e))

    return {"nodes": list(nodes.values()), "edges": edges, "depth": depth}


def _attach(data: dict | None, gtype: GraphNodeType) -> dict | None:
    if data is None:
        return None
    data["node_type"] = gtype.value
    return data


def _edge_dict_str(stype: str, sid: str, ttype: str, tid: str, etype: str) -> dict:
    return {
        "source_type": stype,
        "source_id": sid,
        "target_type": ttype,
        "target_id": tid,
        "edge_type": etype,
    }


# ------------------------------------------------------------------ experiment


def experiment_detail(db: Session, experiment_id: str) -> dict | None:
    exp = db.execute(
        select(ExperimentRun).where(ExperimentRun.experiment_id == experiment_id)
    ).scalar_one_or_none()
    if exp is None:
        return None
    node = (
        db.execute(select(ExecutionNode).where(ExecutionNode.node_id == exp.node_id)).scalar_one_or_none()
        if exp.node_id
        else None
    )
    artifacts: list[dict] = []
    parameters: list[dict] = []
    configs: list[dict] = []
    state_windows: list[dict] = []
    if node:
        for e in _edges_where(db, source_type=GraphNodeType.NODE, source_id=node.node_id):
            if e.edge_type == EdgeType.GENERATED and e.target_type == GraphNodeType.ARTIFACT:
                d = _load(db, GraphNodeType.ARTIFACT, e.target_id)
                if d:
                    artifacts.append(d)
            elif e.edge_type == EdgeType.USED:
                d = _load(db, e.target_type, e.target_id)
                if d:
                    if e.target_type == GraphNodeType.PARAMETER:
                        parameters.append(d)
                    elif e.target_type == GraphNodeType.CONFIG:
                        configs.append(d)
            elif e.edge_type == EdgeType.ALIGNED_WITH:
                d = _load(db, GraphNodeType.STATE_WINDOW, e.target_id)
                if d:
                    state_windows.append(d)
    return {
        "experiment": _serialize(exp),
        "node": _serialize(node) if node else None,
        "artifacts": artifacts,
        "parameters": parameters,
        "configs": configs,
        "state_windows": state_windows,
    }


# ------------------------------------------------------------------ state affected


def state_window_affected(db: Session, state_window_id: str) -> dict:
    sw = db.execute(
        select(StateTimeWindow).where(StateTimeWindow.state_window_id == state_window_id)
    ).scalar_one_or_none()
    nodes: dict[tuple, dict] = {}
    edges: list[dict] = []
    if sw:
        d = _attach(_serialize(sw), GraphNodeType.STATE_WINDOW)
        d["id"] = state_window_id
        nodes[(GraphNodeType.STATE_WINDOW, state_window_id)] = d
    # 直接 ALIGNED_WITH 的对象
    for e in _edges_where(db, target_type=GraphNodeType.STATE_WINDOW, target_id=state_window_id):
        edges.append(_edge_dict(e))
        _add_node(db, nodes, e.source_type, e.source_id)
    # 时间窗口重叠的执行节点
    if sw:
        overlapping = db.execute(
            select(ExecutionNode).where(
                ExecutionNode.start_time.isnot(None),
                ExecutionNode.end_time.isnot(None),
                ExecutionNode.start_time <= sw.end_time,
                ExecutionNode.end_time >= sw.start_time,
            )
        ).scalars()
        for n in overlapping:
            _add_node(db, nodes, GraphNodeType.NODE, n.node_id)
    return {"nodes": list(nodes.values()), "edges": edges}


# ------------------------------------------------------------------ generic lineage


def node_lineage(db: Session, node_id: str, direction: str, depth: int) -> dict:
    """以执行节点为起点的上下游：沿 USED(上游)/GENERATED(下游) 到达 artifact，再递归 artifact 链。"""
    nodes: dict[tuple, dict] = {}
    edges: list[dict] = []
    seen: set[tuple] = set()
    start = _load(db, GraphNodeType.NODE, node_id)
    if start:
        nodes[(GraphNodeType.NODE, node_id)] = start
    if depth <= 0:
        return {"nodes": list(nodes.values()), "edges": edges}
    edge_filter = EdgeType.USED if direction == "upstream" else EdgeType.GENERATED
    for e in _edges_where(db, source_type=GraphNodeType.NODE, source_id=node_id, edge_type=edge_filter):
        ek = (e.source_id, e.target_id, e.edge_type.value)
        if ek not in seen:
            seen.add(ek)
            edges.append(_edge_dict(e))
        _add_node(db, nodes, e.target_type, e.target_id)
        if e.target_type == GraphNodeType.ARTIFACT and depth > 1:
            sub = (artifact_upstream if direction == "upstream" else artifact_downstream)(
                db, e.target_id, depth - 1
            )
            for n in sub["nodes"]:
                key = (GraphNodeType(n["node_type"]), n["id"]) if n.get("node_type") else None
                if key and key not in nodes:
                    nodes[key] = n
            for ed in sub["edges"]:
                ek2 = (ed.get("source_id"), ed.get("target_id"), ed.get("edge_type"))
                if ek2 not in seen:
                    seen.add(ek2)
                    edges.append(ed)
    return {"nodes": list(nodes.values()), "edges": edges}


def task_data_lineage(db: Session, task_id: str, depth: int = 3) -> dict:
    """task 的数据血缘图：node + artifact + USED/GENERATED/DERIVED_FROM（不含 phase/CONTAINS 结构）。

    与 task_graph 区分：task_graph 含执行结构（phase/CONTAINS）用于「任务追溯页流程图」；
    本函数只保留数据流向，用于「追溯图谱页」以 task 为起点时的血缘视图。
    """
    nodes: dict[tuple, dict] = {}
    edges: list[dict] = []
    seen: set[tuple] = set()

    def add_edge(e: ProvenanceEdge) -> None:
        ek = (e.source_id, e.target_id, e.edge_type.value)
        if ek not in seen:
            seen.add(ek)
            edges.append(_edge_dict(e))

    exec_nodes = db.execute(
        select(ExecutionNode).where(ExecutionNode.task_id == task_id)
    ).scalars()
    for n in exec_nodes:
        _add_node(db, nodes, GraphNodeType.NODE, n.node_id)
        for e in _edges_where(db, source_type=GraphNodeType.NODE, source_id=n.node_id):
            if e.edge_type in (EdgeType.USED, EdgeType.GENERATED):
                add_edge(e)
                _add_node(db, nodes, e.target_type, e.target_id)
    # artifact 之间的派生关系
    for key in list(nodes.keys()):
        gtype, gid = key
        if gtype == GraphNodeType.ARTIFACT:
            for e in _edges_where(
                db,
                source_type=GraphNodeType.ARTIFACT,
                source_id=gid,
                edge_type=EdgeType.DERIVED_FROM,
            ):
                add_edge(e)
                _add_node(db, nodes, e.target_type, e.target_id)
    return {"nodes": list(nodes.values()), "edges": edges}


def lineage(
    db: Session, source_type: str, source_id: str, direction: str = "upstream", depth: int = 3
) -> dict:
    """通用溯源：按起点类型分流到对应查询。"""
    if source_type == "task":
        return task_data_lineage(db, source_id, depth)
    if source_type == "artifact":
        fn = artifact_upstream if direction == "upstream" else artifact_downstream
        return fn(db, source_id, depth)
    if source_type == "experiment":
        exp = db.execute(
            select(ExperimentRun).where(ExperimentRun.experiment_id == source_id)
        ).scalar_one_or_none()
        if not exp or not exp.node_id:
            return {"nodes": [], "edges": []}
        return node_lineage(db, exp.node_id, direction, depth)
    if source_type == "node":
        return node_lineage(db, source_id, direction, depth)
    return {"nodes": [], "edges": []}
