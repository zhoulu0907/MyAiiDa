"""AiiDA 共享辅助：节点加载、状态映射、分页、extras 命名空间、对象引用。"""

from __future__ import annotations

from typing import Any

from aiida import orm
from aiida.engine import ProcessState
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from . import errors
from .models import ShortIdIndex
from .schemas import JudgementStatus, ObjectRef, QualityStatus, RunStatus
from .shortid import resolve

# extras 命名空间：单一 "lab" 键下嵌套 dict（AiiDA extras 键不可含 "."）。
# QueryBuilder 通过 extras.lab.judgement.status 形式遍历嵌套。
LAB_EXTRA = "lab"


def _lab_dict(node) -> dict:
    # node.extras 返回普通 dict，.get 不存在时返回默认值（node.base.extras.get 会抛异常）
    return dict(node.extras.get(LAB_EXTRA) or {})


def load_node_by_short_id(db: Session, short_id: str):
    """短编号 → (node, short_id_row)；不存在抛 404。

    共享 session（dev/e2e 用 scopefunc=常量做线程隔离）下，AiiDA ORM 节点的 DbModel
    实例会被缓存进 identity map，跨请求后变为 detached，访问属性触发 expire 抛
    InvalidRequestError。此处对该实例做 merge 回当前 session，确保重新 persistent。
    """
    row = resolve(short_id, db)
    if row is None or row.aiida_pk is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "对象不存在"))
    from aiida.manage.manager import get_manager

    node = orm.load_node(row.aiida_pk)
    try:
        session = get_manager().get_profile_storage().get_session()
        model = getattr(node.backend_entity, "model", None)
        # detached 实例：merge 回 session（load=False 用现值，不重查）
        if model is not None and model not in session:
            node.backend_entity.model = session.merge(model, load=False)
    except Exception:  # noqa: BLE001  读路径防御，不阻塞渲染
        pass
    return node, row


_PROCESS_STATE_MAP = {
    ProcessState.CREATED: RunStatus.WAITING,
    ProcessState.WAITING: RunStatus.WAITING,
    ProcessState.RUNNING: RunStatus.RUNNING,
    ProcessState.FINISHED: RunStatus.DONE,
    ProcessState.EXCEPTED: RunStatus.NEEDS_ATTENTION,
    ProcessState.KILLED: RunStatus.STOPPED,
}


def run_status_of(node) -> str:
    """ProcessNode → 业务运行状态（上 §8.2）。非过程节点返回 '已完成'。"""
    ps = getattr(node, "process_state", None)
    if ps is None:
        return RunStatus.DONE.value
    return _PROCESS_STATE_MAP.get(ps, RunStatus.WAITING).value


def short_id_of(db: Session, node) -> str | None:
    row = db.query(ShortIdIndex).filter_by(aiida_pk=node.pk).first()
    return row.short_id if row else None


def node_type_short(node) -> str:
    """aiida node_type 形如 'data.structure.StructureData.'（尾部含 '.'），取末段类名。"""
    return (node.node_type or "").rstrip(".").split(".")[-1] or (node.node_type or "")


def node_ref(db: Session, node, kind: str, status: str | None = None) -> ObjectRef:
    label = node.label or node_type_short(node)
    return ObjectRef(
        short_id=short_id_of(db, node),
        name=label,
        type=kind,
        status=status,
        pk=node.pk,
    )


# ---- 判读 / 质量（extras 命名空间）----


def get_judgement(node) -> str:
    return _lab_dict(node).get("judgement", {}).get("status", JudgementStatus.PENDING.value)


def set_judgement(node, value: str, by: str | None = None) -> None:
    lab = _lab_dict(node)
    judge = lab.get("judgement", {})
    judge["status"] = value
    if by is not None:
        judge["by"] = by
    lab["judgement"] = judge
    node.base.extras.set(LAB_EXTRA, lab)


def get_quality(node) -> str:
    return _lab_dict(node).get("quality", {}).get("status", QualityStatus.UNCHECKED.value)


def set_quality(node, value: str) -> None:
    lab = _lab_dict(node)
    lab.setdefault("quality", {})["status"] = value
    node.base.extras.set(LAB_EXTRA, lab)


# ---- 游标分页 ----


def cursor_offset(cursor: str | None) -> int:
    try:
        return int(cursor) if cursor else 0
    except ValueError:
        return 0


def make_cursor(offset: int) -> str:
    return str(offset)


def paginate(items: list[Any], offset: int, limit: int) -> dict:
    page = items[offset : offset + limit]
    next_offset = offset + limit
    return {
        "items": page,
        "next_cursor": make_cursor(next_offset) if next_offset < len(items) else None,
        "count": len(page),
        "total": len(items),
    }
