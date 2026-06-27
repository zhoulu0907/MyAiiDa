"""实验/批次 MVP 路由（GAP-MVP §8.1，用例 TC-MVP-EXPM/EXP/EXPD）。

与旧版 ``experiments.py``（AiiDA Group 维度的"提交批次"）的区别：
- 本模块面向 ``Experiment``/``ExperimentBatch`` 业务表（草稿/独立/任务内实验）。
- ``/experiments``：实验草稿 CRUD + 列表/详情/提交/对比。
- ``/experiment-batches``：MVP 批次（BAT，参数扫描集合，非任务）的创建与监控。

权限：所有端点经 ``get_current_user`` + 项目成员校验；越权统一 404（防枚举）。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import run_status_of, short_id_of
from ..auth import get_current_user, user_can_access_project, write_audit
from ..authz import user_project_ids
from ..daemon_runner import submit_run
from ..db import get_db
from ..models import Experiment, ExperimentBatch, Project, ResearchTask, TaskNode, TaskStage, User
from ..shortid import register, resolve
from ..templates_registry import get_template

# 注意：旧版 experiments.py 已注册 `POST /experiments`（提交运行）与 `POST /experiments/preflight`。
# 本 MVP 模块的"创建草稿"同为 POST /experiments，会与之冲突，故整体加 prefix="/mvp"，
# 实际路径为 /api/workbench/mvp/experiments、/api/workbench/mvp/experiment-batches。
router = APIRouter(prefix="/mvp", tags=["experiments_mvp"])


# ---- 通用辅助 ----


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load_project(db: Session, short_id: str, user: User) -> Project:
    project = db.query(Project).filter(Project.short_id == short_id).first()
    if project is None or not user_can_access_project(db, user, project.id):
        # 防枚举：不存在与越权同样 404
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "项目不存在"))
    return project


def _visible_project_ids(db: Session, user: User) -> set[int] | None:
    """用户可访问项目 id 集合；None 表示全部（管理员）。"""
    return user_project_ids(db, user)


def _experiment_task_display(exp: Experiment) -> str:
    """列表/详情中 task 字段展示：独立实验显示"独立实验"，否则空（MVP 无 TSK 路由无短编号）。"""
    if exp.is_standalone or exp.task_id is None:
        return "独立实验"
    return ""


def _experiment_brief(exp: Experiment) -> dict:
    # 关联项目短编号/名称（前端列表展示与跳转用）
    from sqlalchemy.orm import object_session

    proj_short = proj_name = None
    sess = object_session(exp)
    if sess is not None:
        proj = sess.query(Project).filter(Project.id == exp.project_id).first()
        if proj:
            proj_short = proj.short_id
            proj_name = proj.name
    return {
        "short_id": exp.short_id,
        "name": exp.name,
        "project_id": exp.project_id,
        "project": proj_short,
        "project_name": proj_name,
        "task": _experiment_task_display(exp),
        "stage": exp.stage_id,
        "node": exp.node_id,
        "is_standalone": exp.is_standalone,
        "status": exp.status,
        "judgement": exp.judgement,
        "run_count": exp.run_count,
        "created_at": exp.created_at.isoformat(),
    }


def _experiment_detail(exp: Experiment) -> dict:
    detail = _experiment_brief(exp)
    detail.update(
        {
            "template_id": exp.template_id,
            "template_version": exp.template_version,
            "experiment_type": exp.experiment_type,
            "owner_id": exp.owner_id,
            "parameter_snapshot": exp.parameter_snapshot,
            "code_ref": exp.code_ref,
            "computer_ref": exp.computer_ref,
            "queue": exp.queue,
            "latest_run_short_id": exp.latest_run_short_id,
            "output_data_ids": exp.output_data_ids or [],
            "updated_at": exp.updated_at.isoformat(),
            # MVP：runs 仅暴露最近一次（latest_run）；历史 runs 由 aiida ProcessNode extras 关联
            "runs": [{"short_id": exp.latest_run_short_id}] if exp.latest_run_short_id else [],
        }
    )
    return detail


def _load_experiment(db: Session, user: User, short_id: str) -> Experiment:
    """按 short_id 加载实验并校验项目权限；不存在/越权统一 404。"""
    exp = db.query(Experiment).filter(Experiment.short_id == short_id).first()
    if exp is None or not user_can_access_project(db, user, exp.project_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "实验不存在"))
    return exp


def _resolve_task_refs(
    db: Session,
    task_short_id: str | None,
    stage_short_id: str | None,
    node_short_id: str | None,
) -> tuple[int | None, int | None, int | None]:
    """解析任务/阶段/节点短编号为 ORM 行 id；任一不存在抛 400。"""
    task_id = stage_id = node_id = None
    if task_short_id:
        task = db.query(ResearchTask).filter(ResearchTask.short_id == task_short_id).first()
        if task is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, f"任务不存在: {task_short_id}")
            )
        task_id = task.id
    if stage_short_id:
        stage = db.query(TaskStage).filter(TaskStage.short_id == stage_short_id).first()
        if stage is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, f"阶段不存在: {stage_short_id}")
            )
        stage_id = stage.id
    if node_short_id:
        node = db.query(TaskNode).filter(TaskNode.short_id == node_short_id).first()
        if node is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, f"节点不存在: {node_short_id}")
            )
        node_id = node.id
    return task_id, stage_id, node_id


# ---- 请求模型 ----


class ExperimentCreate(BaseModel):
    name: str
    project_short_id: str
    template_id: str = ""
    is_standalone: bool = True
    task_short_id: str | None = None
    stage_short_id: str | None = None
    node_short_id: str | None = None


class ExperimentSubmit(BaseModel):
    data_inputs: dict[str, str] = {}
    parameters: dict[str, Any] = {}
    code_short_id: str | None = None
    computer_short_id: str | None = None
    queue: str | None = None


class ExperimentCompare(BaseModel):
    experiment_ids: list[str]


class BatchCreate(BaseModel):
    name: str
    project_short_id: str
    template_id: str = ""
    experiment_ids: list[str] = []
    matrix: dict[str, Any] | None = None


# ---- 实验端点 ----


@router.get("/experiments")
def list_experiments(
    project: str | None = None,
    standalone: bool | None = None,
    status_filter: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """实验列表，按项目权限过滤；支持 project/standalone/status 筛选。"""
    visible = _visible_project_ids(db, user)
    q = db.query(Experiment)
    if visible is not None:
        q = q.filter(Experiment.project_id.in_(visible))
    if project is not None:
        proj = db.query(Project).filter(Project.short_id == project).first()
        if proj is None or (visible is not None and proj.id not in visible):
            return {"items": [], "count": 0}
        q = q.filter(Experiment.project_id == proj.id)
    if standalone is not None:
        q = q.filter(Experiment.is_standalone.is_(standalone))
    if status_filter is not None:
        q = q.filter(Experiment.status == status_filter)
    rows = q.order_by(Experiment.created_at.desc()).all()
    return {"items": [_experiment_brief(r) for r in rows], "count": len(rows)}


@router.post("/experiments")
def create_experiment(
    body: ExperimentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """创建实验草稿。从任务入口创建时 is_standalone=false 且锁定 task/stage/node。"""
    project = _load_project(db, body.project_short_id, user)
    if body.template_id and get_template(body.template_id) is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, f"方案不存在: {body.template_id}")
        )

    is_standalone = body.is_standalone
    task_id = stage_id = node_id = None
    if not is_standalone:
        task_id, stage_id, node_id = _resolve_task_refs(
            db, body.task_short_id, body.stage_short_id, body.node_short_id
        )
        if task_id is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=errors.err(errors.NOT_FOUND, "任务内实验必须提供 task_short_id"),
            )

    exp_short = register("EXP", db, project_id=project.id)
    exp = Experiment(
        short_id=exp_short,
        name=body.name,
        project_id=project.id,
        template_id=body.template_id,
        task_id=task_id,
        stage_id=stage_id,
        node_id=node_id,
        is_standalone=is_standalone,
        status="草稿",
        judgement="待判读",
        owner_id=user.id,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    write_audit(db, user, "experiment.create", "experiment", exp_short, after={"is_standalone": is_standalone})
    return _experiment_detail(exp)


@router.get("/experiments/{exp_short_id}")
def get_experiment(
    exp_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """实验详情。EXP 通过 register 写入 ShortIdIndex 但草稿无 aiida_pk，authorize_short_id 会判为不存在，
    故直接查 Experiment 表 + 项目权限校验。"""
    exp = _load_experiment(db, user, exp_short_id)
    return _experiment_detail(exp)


@router.post("/experiments/{exp_short_id}/submit")
def submit_experiment(
    exp_short_id: str,
    body: ExperimentSubmit,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """提交实验（单次运行）。创建 RUN，更新 Experiment.latest_run_short_id/run_count/status。"""
    ensure_profile()
    exp = _load_experiment(db, user, exp_short_id)
    if not exp.template_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "实验未绑定方案，无法提交")
        )
    template = get_template(exp.template_id)
    if template is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, f"方案不存在: {exp.template_id}")
        )

    from aiida import orm

    run_inputs: dict[str, Any] = {}
    for port_name, dat_short_id in body.data_inputs.items():
        row = resolve(dat_short_id, db)
        if row is None or row.aiida_pk is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=errors.err(errors.PREFLIGHT_INPUT_INCOMPLETE, f"输入数据不存在: {dat_short_id}"),
            )
        run_inputs[port_name] = orm.load_node(row.aiida_pk)
    run_inputs["parameters"] = dict(body.parameters)

    # 参数快照（提交时固化）
    exp.parameter_snapshot = {"parameters": dict(body.parameters), "data_inputs": dict(body.data_inputs)}
    if body.code_short_id:
        exp.code_ref = body.code_short_id
    if body.computer_short_id:
        exp.computer_ref = body.computer_short_id
    if body.queue:
        exp.queue = body.queue

    outputs, node, _mode = submit_run(template["id"], run_inputs)
    run_short = register("RUN", db, aiida_pk=node.pk, aiida_uuid=str(node.uuid), project_id=exp.project_id)
    node.label = exp.name or template["name"]

    before = {"latest_run_short_id": exp.latest_run_short_id, "run_count": exp.run_count, "status": exp.status}
    exp.latest_run_short_id = run_short
    exp.run_count = (exp.run_count or 0) + 1
    # 同步降级（calcfunction / 无 broker）：node 已 finished；异步则 created/waiting。
    _sync_experiment_status(exp, node)
    # 判读与状态分离：提交后无论成败 judgement 保持"待判读"，由人工/规则判定
    exp.judgement = "待判读"
    exp.updated_at = _now()
    if outputs is not None:
        # 同步执行：收集 CREATE 链输出数据短编号
        out_ids: list[str] = []
        if isinstance(outputs, dict):
            for val in outputs.values():
                pk = getattr(val, "pk", None)
                if pk is not None:
                    sid = short_id_of(db, val)
                    if sid:
                        out_ids.append(sid)
        exp.output_data_ids = out_ids
    db.commit()
    db.refresh(exp)
    write_audit(
        db,
        user,
        "experiment.submit",
        "experiment",
        exp_short_id,
        before=before,
        after={"run_short_id": run_short, "run_count": exp.run_count, "status": exp.status},
    )
    return _experiment_detail(exp)


def _sync_experiment_status(exp: Experiment, node) -> None:
    """根据 process_node 状态映射实验 status（与 judgement 分离）。"""
    rs = run_status_of(node)
    # RunStatus 中文枚举：等待资源/运行中/已完成/需关注/已停止
    exp.status = rs


@router.post("/experiments/compare")
def compare_experiments(
    body: ExperimentCompare,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """实验对比：兼容性 + 参数/状态差异。MVP：同模板视为兼容。"""
    if len(body.experiment_ids) < 2:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "至少选择 2 个实验进行对比")
        )
    exps: list[Experiment] = []
    for sid in body.experiment_ids:
        exps.append(_load_experiment(db, user, sid))

    templates = {e.template_id for e in exps}
    compatible = len(templates) <= 1
    diffs: list[dict] = []
    for e in exps:
        diffs.append(
            {
                "short_id": e.short_id,
                "name": e.name,
                "template_id": e.template_id,
                "status": e.status,
                "judgement": e.judgement,
                "parameters": (e.parameter_snapshot or {}).get("parameters", {}),
                "run_count": e.run_count,
            }
        )
    return {
        "experiment_ids": body.experiment_ids,
        "compatible": compatible,
        "reason": "" if compatible else "方案不一致",
        "diffs": diffs,
    }


# ---- 批次端点（MVP ExperimentBatch，区别于旧 /batches）----


@router.get("/experiment-batches")
def list_batches(
    project: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    visible = _visible_project_ids(db, user)
    q = db.query(ExperimentBatch)
    if visible is not None:
        q = q.filter(ExperimentBatch.project_id.in_(visible))
    if project is not None:
        proj = db.query(Project).filter(Project.short_id == project).first()
        if proj is None or (visible is not None and proj.id not in visible):
            return {"items": [], "count": 0}
        q = q.filter(ExperimentBatch.project_id == proj.id)
    rows = q.order_by(ExperimentBatch.created_at.desc()).all()
    return {"items": [_batch_brief(r) for r in rows], "count": len(rows)}


def _batch_brief(bat: ExperimentBatch) -> dict:
    return {
        "short_id": bat.short_id,
        "name": bat.name,
        "project_id": bat.project_id,
        "template_id": bat.template_id,
        "experiment_ids": bat.experiment_ids or [],
        "matrix": bat.matrix_summary,
        "created_at": bat.created_at.isoformat(),
    }


@router.post("/experiment-batches")
def create_batch(
    body: BatchCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """创建 MVP 批次（参数扫描/多样本集合，不是任务）。聚合已有实验，不创建 ResearchTask。"""
    project = _load_project(db, body.project_short_id, user)
    resolved_exp_ids: list[str] = []
    for sid in body.experiment_ids:
        exp = _load_experiment(db, user, sid)
        if exp.project_id != project.id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=errors.err(errors.NOT_FOUND, f"实验不属于该项目: {sid}"),
            )
        resolved_exp_ids.append(exp.short_id)

    bat_short = register("BAT", db, project_id=project.id)
    bat = ExperimentBatch(
        short_id=bat_short,
        name=body.name,
        project_id=project.id,
        template_id=body.template_id,
        experiment_ids=resolved_exp_ids,
        matrix_summary=body.matrix,
        owner_id=user.id,
    )
    db.add(bat)
    db.commit()
    db.refresh(bat)
    write_audit(
        db,
        user,
        "experiment_batch.create",
        "experiment_batch",
        bat_short,
        after={"experiment_ids": resolved_exp_ids, "is_task": False},
    )
    return _batch_brief(bat)


@router.get("/experiment-batches/{bat_short_id}")
def get_batch(
    bat_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """批次监控：聚合批次内实验的状态漏斗。"""
    bat = db.query(ExperimentBatch).filter(ExperimentBatch.short_id == bat_short_id).first()
    if bat is None or not user_can_access_project(db, user, bat.project_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "批次不存在"))
    status_counts: dict[str, int] = {}
    judgement_board: dict[str, int] = {}
    experiments: list[dict] = []
    for sid in bat.experiment_ids or []:
        exp = db.query(Experiment).filter(Experiment.short_id == sid).first()
        if exp is None:
            continue
        status_counts[exp.status] = status_counts.get(exp.status, 0) + 1
        judgement_board[exp.judgement] = judgement_board.get(exp.judgement, 0) + 1
        experiments.append(_experiment_brief(exp))
    return {
        **_batch_brief(bat),
        "status_counts": status_counts,
        "judgement_board": judgement_board,
        "experiments": experiments,
    }
