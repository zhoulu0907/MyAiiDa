"""任务流程编排端点：可编辑画布的增删改节点/阶段/依赖。

对应 PRD-MVP §5.11 阶段/节点配置 + §7.1 P2 拖拽编排。
- POST /research-tasks/{tsk}/stages  新增阶段
- PUT  /research-tasks/{tsk}/stages/{stg}  改阶段（名称/顺序）
- DELETE /research-tasks/{tsk}/stages/{stg}
- POST /research-tasks/{tsk}/nodes  新增节点（含 stage_id/node_type/name/order）
- PUT  /research-tasks/{tsk}/nodes/{nod}  改节点（名称/类型/顺序/依赖/predecessor_ids）
- DELETE /research-tasks/{tsk}/nodes/{nod}
- PUT  /research-tasks/{tsk}/nodes/{nod}/position  画布坐标（存 config_snapshot.position）
- POST /research-tasks/{tsk}/edges  连边（建立 predecessor 依赖，含 DAG 防环）
- DELETE /research-tasks/{tsk}/edges  删边（移除依赖）

启动后的任务结构只读（变更需克隆任务版本）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..auth import get_current_user, write_audit
from ..authz import user_project_ids
from ..db import get_db
from ..models import ResearchTask, TaskNode, TaskStage, User
from ..shortid import register

router = APIRouter(tags=["task-designer"])


def _load_task(db: Session, user: User, tsk_short_id: str) -> ResearchTask:
    task = db.query(ResearchTask).filter(ResearchTask.short_id == tsk_short_id).first()
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "任务不存在"))
    visible = user_project_ids(db, user)
    if visible is not None and task.project_id not in visible:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "任务不存在"))
    return task


def _ensure_editable(task: ResearchTask) -> None:
    """启动后的任务结构只读。"""
    if task.status not in ("草稿", "待执行"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "任务已启动，结构只读，请克隆新版本"))


# ---- 阶段 ----


class StageCreate(BaseModel):
    name: str
    order: int = 0
    description: str = ""


@router.post("/research-tasks/{tsk_short_id}/stages")
def add_stage(tsk_short_id: str, body: StageCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    task = _load_task(db, user, tsk_short_id)
    _ensure_editable(task)
    sid = register("STG", db, project_id=task.project_id)
    stage = TaskStage(short_id=sid, task_id=task.id, name=body.name, order=body.order, description=body.description, status="未开始")
    db.add(stage); db.commit(); db.refresh(stage)
    write_audit(db, user, "task.stage.add", "stage", sid, after={"name": body.name})
    return {"short_id": sid, "name": stage.name, "order": stage.order}


class StageUpdate(BaseModel):
    name: str | None = None
    order: int | None = None


@router.put("/research-tasks/{tsk_short_id}/stages/{stg_short_id}")
def update_stage(tsk_short_id: str, stg_short_id: str, body: StageUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    task = _load_task(db, user, tsk_short_id)
    _ensure_editable(task)
    stage = db.query(TaskStage).filter(TaskStage.short_id == stg_short_id, TaskStage.task_id == task.id).first()
    if stage is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "阶段不存在"))
    if body.name is not None:
        stage.name = body.name
    if body.order is not None:
        stage.order = body.order
    db.commit()
    return {"short_id": stg_short_id, "name": stage.name, "order": stage.order}


@router.delete("/research-tasks/{tsk_short_id}/stages/{stg_short_id}")
def delete_stage(tsk_short_id: str, stg_short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    task = _load_task(db, user, tsk_short_id)
    _ensure_editable(task)
    stage = db.query(TaskStage).filter(TaskStage.short_id == stg_short_id, TaskStage.task_id == task.id).first()
    if stage is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "阶段不存在"))
    # 删阶段下节点
    db.query(TaskNode).filter(TaskNode.stage_id == stage.id).delete()
    db.delete(stage); db.commit()
    return {"deleted": stg_short_id}


# ---- 节点 ----


class NodeCreate(BaseModel):
    stage_short_id: str
    name: str
    node_type: str = "experiment"  # experiment/calculation/decision/manual_approval
    order: int = 0
    predecessor_ids: list[str] = []


@router.post("/research-tasks/{tsk_short_id}/nodes")
def add_node(tsk_short_id: str, body: NodeCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    task = _load_task(db, user, tsk_short_id)
    _ensure_editable(task)
    stage = db.query(TaskStage).filter(TaskStage.short_id == body.stage_short_id, TaskStage.task_id == task.id).first()
    if stage is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "阶段不存在"))
    nid = register("NOD", db, project_id=task.project_id)
    # 前置依赖转 id
    pred_ids = [db.query(TaskNode).filter(TaskNode.short_id == p, TaskNode.task_id == task.id).first().id
                for p in body.predecessor_ids
                if db.query(TaskNode).filter(TaskNode.short_id == p, TaskNode.task_id == task.id).first()]
    node = TaskNode(short_id=nid, task_id=task.id, stage_id=stage.id, name=body.name, order=body.order,
                    node_type=body.node_type, predecessor_ids=pred_ids, status="未开始")
    db.add(node); db.commit(); db.refresh(node)
    write_audit(db, user, "task.node.add", "node", nid, after={"name": body.name, "type": body.node_type})
    return {"short_id": nid, "name": node.name, "node_type": node.node_type}


class NodeUpdate(BaseModel):
    name: str | None = None
    node_type: str | None = None
    order: int | None = None
    predecessor_ids: list[str] | None = None


@router.put("/research-tasks/{tsk_short_id}/nodes/{nod_short_id}")
def update_node(tsk_short_id: str, nod_short_id: str, body: NodeUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    task = _load_task(db, user, tsk_short_id)
    _ensure_editable(task)
    node = db.query(TaskNode).filter(TaskNode.short_id == nod_short_id, TaskNode.task_id == task.id).first()
    if node is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "节点不存在"))
    if body.name is not None:
        node.name = body.name
    if body.node_type is not None:
        node.node_type = body.node_type
    if body.order is not None:
        node.order = body.order
    if body.predecessor_ids is not None:
        pred_ids = []
        for p in body.predecessor_ids:
            pn = db.query(TaskNode).filter(TaskNode.short_id == p, TaskNode.task_id == task.id).first()
            if pn:
                pred_ids.append(pn.id)
        # DAG 防环：若加入依赖后形成环则拒绝
        if _would_cycle(db, task.id, node.id, pred_ids):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "循环依赖：节点将形成环"))
        node.predecessor_ids = pred_ids
    db.commit()
    return {"short_id": nod_short_id, "name": node.name, "node_type": node.node_type, "predecessor_ids": body.predecessor_ids}


class PositionUpdate(BaseModel):
    x: float
    y: float


@router.put("/research-tasks/{tsk_short_id}/nodes/{nod_short_id}/position")
def update_node_position(tsk_short_id: str, nod_short_id: str, body: PositionUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """画布拖拽坐标存 config_snapshot.position（仅草稿期）。"""
    task = _load_task(db, user, tsk_short_id)
    node = db.query(TaskNode).filter(TaskNode.short_id == nod_short_id, TaskNode.task_id == task.id).first()
    if node is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "节点不存在"))
    cfg = dict(node.config_snapshot or {})
    cfg["position"] = {"x": body.x, "y": body.y}
    node.config_snapshot = cfg
    db.commit()
    return {"short_id": nod_short_id, "position": {"x": body.x, "y": body.y}}


@router.delete("/research-tasks/{tsk_short_id}/nodes/{nod_short_id}")
def delete_node(tsk_short_id: str, nod_short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    task = _load_task(db, user, tsk_short_id)
    _ensure_editable(task)
    node = db.query(TaskNode).filter(TaskNode.short_id == nod_short_id, TaskNode.task_id == task.id).first()
    if node is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "节点不存在"))
    db.delete(node); db.commit()
    return {"deleted": nod_short_id}


# ---- 边（依赖）----


class EdgeCreate(BaseModel):
    source_nod_short_id: str  # 前置节点
    target_nod_short_id: str  # 后续节点


@router.post("/research-tasks/{tsk_short_id}/edges")
def add_edge(tsk_short_id: str, body: EdgeCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """连边：target 依赖 source（source 是 target 的前置）。DAG 防环。"""
    task = _load_task(db, user, tsk_short_id)
    _ensure_editable(task)
    src = db.query(TaskNode).filter(TaskNode.short_id == body.source_nod_short_id, TaskNode.task_id == task.id).first()
    tgt = db.query(TaskNode).filter(TaskNode.short_id == body.target_nod_short_id, TaskNode.task_id == task.id).first()
    if src is None or tgt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "节点不存在"))
    pred_ids = list(tgt.predecessor_ids or [])
    if src.id not in pred_ids:
        pred_ids.append(src.id)
    if _would_cycle(db, task.id, tgt.id, pred_ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "循环依赖：连边将形成环"))
    tgt.predecessor_ids = pred_ids
    db.commit()
    return {"source": body.source_nod_short_id, "target": body.target_nod_short_id, "created": True}


class EdgeDelete(BaseModel):
    source_nod_short_id: str
    target_nod_short_id: str


@router.delete("/research-tasks/{tsk_short_id}/edges")
def delete_edge(tsk_short_id: str, body: EdgeDelete, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    task = _load_task(db, user, tsk_short_id)
    src = db.query(TaskNode).filter(TaskNode.short_id == body.source_nod_short_id, TaskNode.task_id == task.id).first()
    tgt = db.query(TaskNode).filter(TaskNode.short_id == body.target_nod_short_id, TaskNode.task_id == task.id).first()
    if src is None or tgt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "节点不存在"))
    pred_ids = [pid for pid in (tgt.predecessor_ids or []) if pid != src.id]
    tgt.predecessor_ids = pred_ids
    db.commit()
    return {"source": body.source_nod_short_id, "target": body.target_nod_short_id, "deleted": True}


def _would_cycle(db: Session, task_id: int, node_id: int, new_preds: list[int]) -> bool:
    """DFS 检测：从 node 出发经新前置依赖能否回到 node 自身（成环）。"""
    # 构建邻接：每个节点的 predecessor_ids
    nodes = db.query(TaskNode).filter(TaskNode.task_id == task_id).all()
    pred_map: dict[int, list[int]] = {}
    for n in nodes:
        pred_map[n.id] = list(n.predecessor_ids or [])
    pred_map[node_id] = list(new_preds)

    visited: set[int] = set()
    stack = [node_id]
    first = True
    while stack:
        cur = stack.pop()
        if not first and cur == node_id:
            return True
        first = False
        if cur in visited:
            continue
        visited.add(cur)
        stack.extend(pred_map.get(cur, []))
    return False
