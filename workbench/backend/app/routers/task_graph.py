"""任务知识图谱端点：聚合 AiiDA provenance 为可视化图（G6 格式）。

GET /research-tasks/{tsk_short_id}/graph-data
返回 {nodes:[{id,label,type,short_id,status}], edges:[{source,target,label,link_text}]}
基于任务节点绑定的实验→RUN(ProcessNode)→AiiDA INPUT/CREATE/RETURN links 真实 provenance。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import node_type_short, short_id_of
from ..auth import get_current_user
from ..authz import user_project_ids
from ..db import get_db
from ..models import Experiment, ResearchTask, TaskNode, User

router = APIRouter(tags=["task-graph"])

# LinkType → 业务文案
_LINK_TEXT = {
    "INPUT_CALC": "使用", "INPUT_WORK": "使用",
    "CREATE": "生成", "RETURN": "引用返回",
    "CALL_CALC": "调用", "CALL_WORK": "调用",
}


def _link_text(link_type: str) -> str:
    lt = str(link_type).split(".")[-1] if "." in str(link_type) else str(link_type)
    return _LINK_TEXT.get(lt, lt)


def _load_task_authorized(db: Session, user: User, tsk_short_id: str) -> ResearchTask:
    from ..shortid import resolve

    row = resolve(tsk_short_id, db)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "任务不存在"))
    task = db.query(ResearchTask).filter(ResearchTask.id == row.aiida_pk).first() if False else db.query(ResearchTask).filter(ResearchTask.short_id == tsk_short_id).first()
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "任务不存在"))
    visible = user_project_ids(db, user)
    if visible is not None and task.project_id not in visible:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "任务不存在"))
    return task


@router.get("/research-tasks/{tsk_short_id}/graph-data")
def task_graph_data(
    tsk_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """任务知识图谱：聚合阶段/节点/实验/RUN/Data 的 AiiDA provenance 为 G6 图。"""
    ensure_profile()
    task = _load_task_authorized(db, user, tsk_short_id)
    from aiida import orm

    nodes: list[dict] = []
    edges: list[dict] = []
    seen: set[str] = set()

    def add_node(node_id: str, label: str, ntype: str, short_id: str | None = None, status: str | None = None):
        if node_id in seen:
            return
        seen.add(node_id)
        nodes.append({"id": node_id, "label": label, "type": ntype, "short_id": short_id, "status": status})

    def add_edge(source: str, target: str, label: str):
        edges.append({"source": source, "target": target, "label": label})

    # 任务根节点
    add_node(f"task-{task.short_id}", f"任务\n{task.name}", "task", task.short_id, task.status)

    # 阶段 + 节点（显式查询，无 ORM relationship）
    from ..models import TaskStage

    stages = db.query(TaskStage).filter(TaskStage.task_id == task.id).order_by(TaskStage.order).all()
    for stage in stages:
        add_node(f"stage-{stage.short_id}", f"阶段\n{stage.name}", "stage", stage.short_id, stage.status)
        add_edge(f"task-{task.short_id}", f"stage-{stage.short_id}", "包含")
        nodes_q = db.query(TaskNode).filter(TaskNode.stage_id == stage.id).order_by(TaskNode.order).all()
        for node in nodes_q:
            add_node(f"node-{node.short_id}", f"节点\n{node.name}", node.node_type, node.short_id, node.status)
            add_edge(f"stage-{stage.short_id}", f"node-{node.short_id}", "包含")
            # 节点绑定的实验
            if node.bound_experiment_id:
                exp = db.query(Experiment).filter(Experiment.id == node.bound_experiment_id).first()
                if exp:
                    add_node(f"exp-{exp.short_id}", f"实验\n{exp.name}", "experiment", exp.short_id, exp.status)
                    add_edge(f"node-{node.short_id}", f"exp-{exp.short_id}", "绑定")
                    # 实验的 RUN → AiiDA ProcessNode provenance
                    if exp.latest_run_short_id:
                        from ..shortid import resolve

                        run_row = resolve(exp.latest_run_short_id, db)
                        if run_row and run_row.aiida_pk:
                            add_node(f"run-{exp.latest_run_short_id}", f"运行\n{exp.latest_run_short_id}", "run", exp.latest_run_short_id, exp.status)
                            add_edge(f"exp-{exp.short_id}", f"run-{exp.latest_run_short_id}", "执行")
                            # 展开 AiiDA ProcessNode 的输入/输出 links
                            try:
                                proc = orm.load_node(run_row.aiida_pk)
                                for label in proc.inputs:
                                    inp = getattr(proc.inputs, label)
                                    inp_id = f"data-{inp.pk}"
                                    add_node(inp_id, f"数据\n{inp.label or node_type_short(inp)}", "data", short_id_of(db, inp))
                                    add_edge(inp_id, f"run-{exp.latest_run_short_id}", f"输入·{label}")
                                for label in proc.outputs:
                                    out = getattr(proc.outputs, label)
                                    out_id = f"data-{out.pk}"
                                    add_node(out_id, f"数据\n{out.label or node_type_short(out)}", "data", short_id_of(db, out))
                                    add_edge(f"run-{exp.latest_run_short_id}", out_id, f"输出·{_link_text('CREATE')}")
                            except Exception:  # noqa: BLE001
                                pass

    return {"task_short_id": tsk_short_id, "nodes": nodes, "edges": edges}
