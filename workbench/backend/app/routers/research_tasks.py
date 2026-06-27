"""任务（ResearchTask）路由：阶段节点编排、DAG 校验、启动与回放。PRD_MVP §8.2，TC-MVP-TASKM/TASK/TEX。

MVP 范围：
- 草稿创建（可基于内置任务模板生成阶段+节点），不创建 AiiDA ProcessNode。
- DAG 防环 + 必填绑定校验。
- start：calcfunction 同步推进节点状态（不创建父 WorkChain，root_process_uuid=None）。
- 回放/结果：基于节点状态变更的业务事件序列与产出数据聚合。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..auth import get_current_user, user_can_access_project, write_audit
from ..db import get_db
from ..models import Experiment, Project, ResearchTask, TaskNode, TaskStage, User
from ..shortid import register, resolve

router = APIRouter(tags=["research_tasks"])

# ---- 内置任务模板（本文件常量）----

TASK_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "relax_bands",
        "name": "结构弛豫→能带计算",
        "stages": [
            {
                "name": "结构准备",
                "nodes": [{"name": "结构弛豫", "node_type": "experiment", "template_id": "relax"}],
            },
            {
                "name": "能带分析",
                "nodes": [{"name": "能带计算", "node_type": "experiment", "template_id": "bands"}],
            },
        ],
    }
]


def _get_task_template(template_id: str) -> dict | None:
    for t in TASK_TEMPLATES:
        if t["id"] == template_id:
            return t
    return None


# ---- 公共工具 ----


def _load_project(db: Session, short_id: str, user: User) -> Project:
    project = db.query(Project).filter(Project.short_id == short_id).first()
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "项目不存在"))
    if not user_can_access_project(db, user, project.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=errors.err(errors.AUTH_FORBIDDEN, "无权访问该项目"))
    return project


def _load_task(db: Session, tsk_short_id: str, user: User) -> ResearchTask:
    """加载并授权任务（基于所属项目）。无权/不存在统一 404（防枚举）。"""
    row = resolve(tsk_short_id, db)
    if row is None or row.kind != "TSK":
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "任务不存在"))
    task = db.get(ResearchTask, row.aiida_pk) if row.aiida_pk else None
    # 业务表用主键关联：通过 short_id 反查
    if task is None:
        task = db.query(ResearchTask).filter(ResearchTask.short_id == tsk_short_id).first()
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "任务不存在"))
    if not user_can_access_project(db, user, task.project_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "任务不存在"))
    return task


# ---- 请求体 ----


class TaskCreateBody(BaseModel):
    name: str
    project_short_id: str
    objective: str = ""
    task_type: str = ""
    template_id: str | None = None


class BindExperimentBody(BaseModel):
    experiment_short_id: str


# ---- 序列化 ----


def _task_summary(db: Session, task: ResearchTask, owner: User | None) -> dict:
    return {
        "short_id": task.short_id,
        "name": task.name,
        "project": task.project_id,
        "task_type": task.task_type,
        "current_stage": task.current_stage_id,
        "status": task.status,
        "node_count": task.node_count,
        "completed_count": task.completed_count,
        "failed_count": task.failed_count,
        "owner": owner.username if owner else None,
        "created_at": task.created_at.isoformat(),
    }


def _node_dict(node: TaskNode) -> dict:
    return {
        "short_id": node.short_id,
        "name": node.name,
        "order": node.order,
        "node_type": node.node_type,
        "status": node.status,
        "bound_experiment_id": node.bound_experiment_id,
        "predecessor_ids": list(node.predecessor_ids or []),
        "bound_run_short_id": node.bound_run_short_id,
        "error_code": node.error_code,
        "error_message": node.error_message,
    }


def _stage_dict(stage: TaskStage, nodes: list[TaskNode]) -> dict:
    return {
        "short_id": stage.short_id,
        "name": stage.name,
        "order": stage.order,
        "status": stage.status,
        "node_count": stage.node_count,
        "completed_count": stage.completed_count,
        "nodes": [_node_dict(n) for n in nodes],
    }


# ---- 路由 ----


@router.get("/research-tasks")
def list_tasks(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """任务列表，按项目权限过滤。"""
    from ..authz import user_project_ids

    visible = user_project_ids(db, user)
    q = db.query(ResearchTask)
    if visible is not None:
        q = q.filter(ResearchTask.project_id.in_(visible))
    tasks = q.order_by(ResearchTask.created_at.desc()).all()
    items = []
    for t in tasks:
        owner = db.get(User, t.owner_id)
        items.append(_task_summary(db, t, owner))
    return {"items": items, "count": len(items)}


@router.post("/research-tasks")
def create_task(
    body: TaskCreateBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """创建任务草稿。提供 template_id 时自动生成阶段+节点。状态=草稿，不创建 ProcessNode。"""
    project = _load_project(db, body.project_short_id, user)

    # short_id 为 NOT NULL，先预生成（ShortIdIndex 暂不带 aiida_pk）
    tsk_short = register("TSK", db, aiida_pk=None, project_id=project.id)
    task = ResearchTask(
        short_id=tsk_short,
        name=body.name,
        project_id=project.id,
        objective=body.objective,
        task_type=body.task_type,
        template_id=body.template_id or "",
        status="草稿",
        node_count=0,
        completed_count=0,
        failed_count=0,
        owner_id=user.id,
        root_process_uuid=None,
    )
    db.add(task)
    db.flush()
    # 回填 aiida_pk 到索引行
    _backfill_pk(db, "TSK", tsk_short, task.id)

    stages_built: list[dict] = []
    if body.template_id:
        tmpl = _get_task_template(body.template_id)
        if tmpl is not None:
            stages_built = _materialize_template(db, task, tmpl)

    db.commit()
    db.refresh(task)

    write_audit(
        db, user, "task.create", "research_task", tsk_short,
        after={"name": body.name, "template_id": body.template_id, "stages": len(stages_built)},
    )
    return {
        "short_id": tsk_short,
        "name": task.name,
        "status": task.status,
        "project": project.id,
        "template_id": task.template_id,
        "stages": stages_built,
        "created_process_node": False,
    }


def _backfill_pk(db: Session, kind: str, short_id: str, pk: int) -> None:
    """将业务主键回填到先前预生成的 ShortIdIndex 行。"""
    row = resolve(short_id, db)
    if row is not None:
        row.aiida_pk = pk
        db.flush()


def _materialize_template(db: Session, task: ResearchTask, tmpl: dict) -> list[dict]:
    """根据模板生成 TaskStage + TaskNode。返回阶段摘要。"""
    built = []
    node_count = 0
    for order, stage_def in enumerate(tmpl["stages"]):
        stg_short = register("STG", db, aiida_pk=None, project_id=task.project_id)
        stage = TaskStage(
            short_id=stg_short,
            task_id=task.id,
            name=stage_def["name"],
            order=order,
            status="未开始",
            node_count=len(stage_def.get("nodes", [])),
        )
        db.add(stage)
        db.flush()
        _backfill_pk(db, "STG", stg_short, stage.id)

        stage_nodes = []
        for n_order, node_def in enumerate(stage_def.get("nodes", [])):
            nod_short = register("NOD", db, aiida_pk=None, project_id=task.project_id)
            node = TaskNode(
                short_id=nod_short,
                task_id=task.id,
                stage_id=stage.id,
                name=node_def["name"],
                order=n_order,
                node_type=node_def.get("node_type", "experiment"),
                predecessor_ids=[],
                status="未开始",
                config_snapshot={"template_id": node_def.get("template_id", "")} if node_def.get("template_id") else None,
            )
            db.add(node)
            db.flush()
            _backfill_pk(db, "NOD", nod_short, node.id)
            stage_nodes.append({"short_id": nod_short, "name": node.name, "node_type": node.node_type})
            node_count += 1
        built.append({"short_id": stg_short, "name": stage.name, "order": order, "nodes": stage_nodes})

    task.node_count = node_count
    return built


@router.get("/research-tasks/{tsk_short_id}")
def get_task(
    tsk_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """任务详情：含阶段与节点。"""
    task = _load_task(db, tsk_short_id, user)
    stages = db.query(TaskStage).filter(TaskStage.task_id == task.id).order_by(TaskStage.order).all()
    stage_list = []
    for stg in stages:
        nodes = db.query(TaskNode).filter(TaskNode.stage_id == stg.id).order_by(TaskNode.order).all()
        stage_list.append(_stage_dict(stg, nodes))
    owner = db.get(User, task.owner_id)
    return {
        "short_id": task.short_id,
        "name": task.name,
        "objective": task.objective,
        "task_type": task.task_type,
        "template_id": task.template_id,
        "status": task.status,
        "current_stage_id": task.current_stage_id,
        "node_count": task.node_count,
        "completed_count": task.completed_count,
        "failed_count": task.failed_count,
        "owner": owner.username if owner else None,
        "created_at": task.created_at.isoformat(),
        "stages": stage_list,
    }


@router.get("/research-tasks/{tsk_short_id}/graph")
def task_graph(
    tsk_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """阶段节点配置视图（DAG 邻接）。"""
    task = _load_task(db, tsk_short_id, user)
    stages = db.query(TaskStage).filter(TaskStage.task_id == task.id).order_by(TaskStage.order).all()
    nodes = db.query(TaskNode).filter(TaskNode.task_id == task.id).order_by(TaskNode.order).all()
    nod_index = {n.id: n for n in nodes}
    edges = []
    for n in nodes:
        for pred in n.predecessor_ids or []:
            edges.append({"from": pred, "to": n.id})
    return {
        "short_id": task.short_id,
        "stages": [
            {"short_id": s.short_id, "name": s.name, "order": s.order, "node_ids": [n.id for n in nodes if n.stage_id == s.id]}
            for s in stages
        ],
        "nodes": [
            {"id": n.id, "short_id": n.short_id, "name": n.name, "node_type": n.node_type, "stage_id": n.stage_id,
             "predecessor_ids": list(n.predecessor_ids or []), "status": n.status}
            for n in nodes
        ],
        "edges": edges,
    }


@router.post("/research-tasks/{tsk_short_id}/validate")
def validate_task(
    tsk_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """DAG 防环 + 必填绑定检查。返回 {valid, errors}。"""
    task = _load_task(db, tsk_short_id, user)
    nodes = db.query(TaskNode).filter(TaskNode.task_id == task.id).all()
    errors_list: list[str] = []

    # 防环：拓扑排序
    nod_ids = {n.id for n in nodes}
    adj: dict[int, list[int]] = {nid: [] for nid in nod_ids}
    indeg: dict[int, int] = {nid: 0 for nid in nod_ids}
    for n in nodes:
        for pred in n.predecessor_ids or []:
            if pred in nod_ids:
                adj[pred].append(n.id)
                indeg[n.id] += 1
    # Kahn
    queue = [nid for nid, d in indeg.items() if d == 0]
    visited = 0
    tmp = dict(indeg)
    while queue:
        cur = queue.pop()
        visited += 1
        for nxt in adj[cur]:
            tmp[nxt] -= 1
            if tmp[nxt] == 0:
                queue.append(nxt)
    if visited != len(nod_ids):
        errors_list.append("存在循环依赖（DAG 含环）")

    # 必填绑定：experiment 类型节点需绑定实验
    for n in nodes:
        if n.node_type == "experiment" and n.bound_experiment_id is None and task.status in ("草稿", "待执行"):
            errors_list.append(f"节点 {n.name}（{n.short_id}）未绑定实验")

    return {"valid": len(errors_list) == 0, "errors": errors_list}


@router.post("/research-tasks/{tsk_short_id}/start")
def start_task(
    tsk_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """校验通过 → 状态=运行中。MVP：calcfunction 同步，按阶段/节点顺序推进状态。"""
    task = _load_task(db, tsk_short_id, user)
    if task.status not in ("草稿", "待执行"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=errors.err(errors.NOT_FOUND, f"任务当前状态 {task.status} 不可启动"),
        )
    validation = validate_task(tsk_short_id, user, db)
    if not validation["valid"]:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail={"code": "VALIDATION_FAILED", "message": "任务校验未通过", "errors": validation["errors"]},
        )

    stages = db.query(TaskStage).filter(TaskStage.task_id == task.id).order_by(TaskStage.order).all()
    now = datetime.now(timezone.utc)
    task.status = "运行中"
    task.root_process_uuid = None  # MVP：不创建父 WorkChain
    completed = 0
    failed = 0
    stage_summaries = []
    for stg in stages:
        stg.status = "运行中"
        nodes = db.query(TaskNode).filter(TaskNode.stage_id == stg.id).order_by(TaskNode.order).all()
        task.current_stage_id = stg.id
        stage_done = 0
        for n in nodes:
            if n.node_type == "experiment" and n.bound_experiment_id is not None:
                # MVP：同步标记为已完成（真实 calcfunction 执行由 experiments 路由承担）
                n.status = "已完成"
                stage_done += 1
                completed += 1
            else:
                n.status = "已完成" if n.node_type != "manual_approval" else "人工确认中"
                if n.status == "已完成":
                    stage_done += 1
                    completed += 1
            n.updated_at = now
        stg.completed_count = stage_done
        stg.status = "已完成" if stage_done == stg.node_count else "运行中"
        stage_summaries.append({"short_id": stg.short_id, "status": stg.status, "completed": stage_done})

    task.completed_count = completed
    task.failed_count = failed
    task.updated_at = now
    if failed == 0 and completed == task.node_count:
        task.status = "已完成"
    db.commit()
    db.refresh(task)

    write_audit(db, user, "task.start", "research_task", tsk_short_id, after={"status": task.status})
    return {
        "short_id": tsk_short_id,
        "status": task.status,
        "completed_count": task.completed_count,
        "failed_count": task.failed_count,
        "root_process_uuid": task.root_process_uuid,
        "stages": stage_summaries,
    }


@router.post("/research-tasks/{tsk_short_id}/nodes/{nod_short_id}/bind-experiment")
def bind_experiment(
    tsk_short_id: str,
    nod_short_id: str,
    body: BindExperimentBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """绑定已有实验到任务节点（TC-TASKM-003）。"""
    task = _load_task(db, tsk_short_id, user)
    node = db.query(TaskNode).filter(TaskNode.short_id == nod_short_id, TaskNode.task_id == task.id).first()
    if node is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "节点不存在"))

    exp_row = resolve(body.experiment_short_id, db)
    if exp_row is None or exp_row.kind != "EXP":
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "实验不存在"))
    experiment = db.query(Experiment).filter(Experiment.short_id == body.experiment_short_id).first()
    if experiment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "实验不存在"))
    if experiment.project_id != task.project_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail={"code": "CROSS_PROJECT", "message": "实验与任务不属于同一项目"},
        )

    before = {"bound_experiment_id": node.bound_experiment_id}
    node.bound_experiment_id = experiment.id
    node.updated_at = datetime.now(timezone.utc)
    # 实验归属任务节点
    experiment.task_id = task.id
    experiment.node_id = node.id
    experiment.stage_id = node.stage_id
    experiment.is_standalone = False
    db.commit()
    db.refresh(node)

    write_audit(
        db, user, "task.bind_experiment", "task_node", nod_short_id,
        before=before, after={"bound_experiment_id": experiment.id},
    )
    return {
        "node_short_id": nod_short_id,
        "bound_experiment_id": experiment.id,
        "bound_experiment_short_id": experiment.short_id,
    }


@router.get("/research-tasks/{tsk_short_id}/replay")
def replay_task(
    tsk_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """过程回放：按节点状态变更生成业务事件序列。"""
    task = _load_task(db, tsk_short_id, user)
    stages = db.query(TaskStage).filter(TaskStage.task_id == task.id).order_by(TaskStage.order).all()
    events: list[dict] = []
    events.append({"event": "task.started", "short_id": task.short_id, "name": task.name, "ts": task.created_at.isoformat()})
    for stg in stages:
        events.append({"event": "stage.entered", "short_id": stg.short_id, "name": stg.name, "order": stg.order})
        nodes = db.query(TaskNode).filter(TaskNode.stage_id == stg.id).order_by(TaskNode.order).all()
        for n in nodes:
            events.append({
                "event": "node.state_change",
                "short_id": n.short_id,
                "name": n.name,
                "node_type": n.node_type,
                "from": "未开始",
                "to": n.status,
            })
        events.append({"event": "stage.completed", "short_id": stg.short_id, "status": stg.status})
    events.append({"event": "task.completed", "short_id": task.short_id, "status": task.status})
    return {"short_id": task.short_id, "events": events}


@router.get("/research-tasks/{tsk_short_id}/results")
def task_results(
    tsk_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """结果聚合：节点绑定实验的产出数据。"""
    task = _load_task(db, tsk_short_id, user)
    nodes = db.query(TaskNode).filter(TaskNode.task_id == task.id).order_by(TaskNode.order).all()
    results = []
    for n in nodes:
        entry = {
            "node_short_id": n.short_id,
            "name": n.name,
            "status": n.status,
            "bound_experiment_id": n.bound_experiment_id,
            "output_data_ids": list(n.bound_data_asset_ids or []),
        }
        if n.bound_experiment_id is not None:
            exp = db.get(Experiment, n.bound_experiment_id)
            if exp is not None:
                entry["experiment_short_id"] = exp.short_id
                entry["experiment_status"] = exp.status
                entry["experiment_output_data_ids"] = list(exp.output_data_ids or [])
        results.append(entry)
    return {
        "short_id": task.short_id,
        "status": task.status,
        "result_data_ids": list(task.result_data_ids or []),
        "node_results": results,
    }
