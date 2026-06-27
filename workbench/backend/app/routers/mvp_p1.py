"""P1 补充端点：人工确认节点 + 归档校验。

- TC-MVP-TP1-001/002（PRD-MVP §5.12）：人工确认节点的审批/拒绝与失败节点重试。
- TC-MVP-ARC-005（PRD-MVP §5.17）：上传 .aiida 归档做 test_run 校验，返回真实
  SHA-256/大小/版本/节点链接统计，不暴露服务器路径。

任务节点授权复用 research_tasks._load_task（基于所属项目，无权/不存在统一 404 防枚举）。
"""

from __future__ import annotations

import hashlib
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..auth import get_current_user, write_audit
from ..db import get_db
from ..models import Experiment, TaskNode, User
from ..shortid import resolve
from .research_tasks import _load_task

router = APIRouter(tags=["mvp_p1"])

# ---- 人工确认节点：审批 / 重试 ----


class ApprovalBody(BaseModel):
    approved: bool
    reason: str | None = None


class RetryBody(BaseModel):
    experiment_short_id: str | None = None


def _load_task_node(db: Session, tsk_short_id: str, nod_short_id: str, user: User) -> TaskNode:
    """加载并授权任务节点：先经 _load_task 校验任务项目权限（无权 404 防枚举），
    再在任务范围内查节点；节点不存在同样 404。"""
    task = _load_task(db, tsk_short_id, user)
    node = (
        db.query(TaskNode)
        .filter(TaskNode.short_id == nod_short_id, TaskNode.task_id == task.id)
        .first()
    )
    if node is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "节点不存在"))
    return node


@router.post("/research-tasks/{tsk_short_id}/nodes/{nod_short_id}/approval")
def node_approval(
    tsk_short_id: str,
    nod_short_id: str,
    body: ApprovalBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """人工确认节点审批：approved=true → 已完成；approved=false → 失败。

    仅 manual_approval 节点可操作（其他类型 400）。写审计 action=task.node.approval。
    """
    node = _load_task_node(db, tsk_short_id, nod_short_id, user)
    if node.node_type != "manual_approval":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=errors.err(errors.NOT_FOUND, f"节点类型 {node.node_type} 不可审批，仅人工确认节点可操作"),
        )

    before = {"status": node.status}
    node.status = "已完成" if body.approved else "失败"
    node.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(node)

    write_audit(
        db,
        user,
        action="task.node.approval",
        target_kind="task_node",
        target_id=nod_short_id,
        before=before,
        after={"status": node.status, "approved": body.approved},
        reason=body.reason or "",
    )
    return {"node_short_id": nod_short_id, "status": node.status, "approved": body.approved}


@router.post("/research-tasks/{tsk_short_id}/nodes/{nod_short_id}/retry")
def node_retry(
    tsk_short_id: str,
    nod_short_id: str,
    body: RetryBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """失败节点重试：可选绑定新实验，节点 status=运行中（MVP 同步）。写审计 action=task.node.retry。"""
    node = _load_task_node(db, tsk_short_id, nod_short_id, user)
    if node.status != "失败":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=errors.err(errors.NOT_FOUND, f"节点当前状态 {node.status} 不可重试，仅失败节点可重试"),
        )

    before = {"status": node.status, "bound_experiment_id": node.bound_experiment_id}
    bound_experiment_id = node.bound_experiment_id
    if body.experiment_short_id:
        exp_row = resolve(body.experiment_short_id, db)
        if exp_row is None or exp_row.kind != "EXP":
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "实验不存在"))
        experiment = db.query(Experiment).filter(Experiment.short_id == body.experiment_short_id).first()
        if experiment is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "实验不存在"))
        task = _load_task(db, tsk_short_id, user)
        if experiment.project_id != task.project_id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail={"code": "CROSS_PROJECT", "message": "实验与任务不属于同一项目"},
            )
        node.bound_experiment_id = experiment.id
        bound_experiment_id = experiment.id

    node.status = "运行中"
    node.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(node)

    write_audit(
        db,
        user,
        action="task.node.retry",
        target_kind="task_node",
        target_id=nod_short_id,
        before=before,
        after={"status": node.status, "bound_experiment_id": bound_experiment_id},
    )
    return {"node_short_id": nod_short_id, "status": node.status, "bound_experiment_id": bound_experiment_id}


# ---- 归档校验 ----


def _save_upload(file: UploadFile) -> Path:
    """将上传的 archive 落到临时文件，返回路径。"""
    suffix = Path(file.filename or "").suffix or ".aiida"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(file.file.read())
        return Path(tmp.name)


def _safe_read_version(path: Path) -> str | None:
    """防御性读取归档版本号；失败返回 None。"""
    try:
        from aiida.tools.archive.imports import ArchiveFormatSqlZip

        return ArchiveFormatSqlZip().read_version(str(path))
    except Exception:  # noqa: BLE001  校验降级：版本不可读不阻塞
        return None


def _safe_counts(path: Path) -> tuple[int | None, int | None]:
    """防御性统计归档内节点/链接数；失败返回 (None, None)。

    archive 内嵌 sqlite（db_dbnode/db_dblink），经 reader backend session 直查。
    """
    try:
        from aiida.tools.archive.imports import ArchiveFormatSqlZip
        from sqlalchemy import text

        with ArchiveFormatSqlZip().open(str(path), mode="r") as reader:
            sess = reader.get_backend().get_session()
            node_count = sess.execute(text("SELECT COUNT(*) FROM db_dbnode")).scalar()
            link_count = sess.execute(text("SELECT COUNT(*) FROM db_dblink")).scalar()
            return node_count, link_count
    except Exception:  # noqa: BLE001  校验降级：统计不可读不阻塞
        return None, None


@router.post("/archive/validate")
def archive_validate(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),  # noqa: ARG001  校验为只读，仅需认证
) -> dict:
    """校验 .aiida 归档有效性：import_archive test_run 模拟导入。

    返回 {valid, archive_version?, node_count?, link_count?, size_bytes, sha256, message}。
    sha256 真实计算文件内容；不暴露服务器路径（message 中临时路径已脱敏）。
    """
    ensure_profile()
    from aiida.tools.archive.exceptions import ImportTestRun
    from aiida.tools.archive.imports import import_archive

    path = _save_upload(file)
    try:
        data = path.read_bytes()
        size_bytes = len(data)
        sha256 = hashlib.sha256(data).hexdigest()

        # test_run 成功完成时 aiida 约定抛 ImportTestRun（不写入 profile）；其他异常视为无效
        valid = False
        message = "归档无效"
        try:
            import_archive(str(path), test_run=True)
            valid = True
            message = "归档有效，已通过 test_run 校验"
        except ImportTestRun:
            valid = True
            message = "归档有效，已通过 test_run 校验"
        except Exception as exc:  # noqa: BLE001  任何解析失败均视为无效归档
            valid = False
            message = f"归档无效：{exc}"

        archive_version = _safe_read_version(path)
        node_count, link_count = _safe_counts(path)

        # 脱敏：message 中可能含临时文件路径，统一替换
        message = message.replace(str(path), "<archive>")

        return {
            "valid": valid,
            "archive_version": archive_version,
            "node_count": node_count,
            "link_count": link_count,
            "size_bytes": size_bytes,
            "sha256": sha256,
            "message": message,
        }
    finally:
        path.unlink(missing_ok=True)
