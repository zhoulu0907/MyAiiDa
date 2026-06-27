"""远程数据生命周期路由：检查 / 取回 / 暂存 / 恢复 / 清理。

PRD STEP2 §10，针对 RemoteData 节点。MVP 环境无远程集群，retrieve/stash/restore/clean
一律降级为"登记任务"——返回 operation_id + 说明 + 影响范围预估，不真正执行远程 IO；
可访问性检查对 RemoteData 节点尝试 computer.is_enabled() / node.is_empty()（触达 computer）
并 try/except 转译为失联原因。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id
from ..auth import get_current_user, require_role, write_audit
from ..db import get_db
from ..models import User

router = APIRouter(tags=["remote_data"])

_REMOTE_DEGRADED_MESSAGE = "已登记任务（MVP 降级：需配置真实 transport 后执行）"


@router.post("/remote-data/{short_id}/check")
def check(short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """检查远程数据可访问性。

    非 RemoteData 节点返回 accessible=null；RemoteData 节点尝试触达 computer，
    try/except 转译为 accessible(bool)/reason/checked_at。未知状态绝不报"可用"。
    """
    ensure_profile()
    from aiida.orm import RemoteData

    node, _ = load_node_by_short_id(db, short_id)
    checked_at = datetime.now(timezone.utc).isoformat()

    if not isinstance(node, RemoteData):
        return {
            "short_id": short_id,
            "accessible": None,
            "reason": "非远程数据节点",
            "checked_at": checked_at,
        }

    computer = getattr(node, "computer", None)
    # 先看 computer 是否启用
    try:
        if computer is None:
            return {
                "short_id": short_id,
                "accessible": False,
                "reason": "未关联计算资源",
                "checked_at": checked_at,
            }
        if not computer.is_enabled():
            return {
                "short_id": short_id,
                "accessible": False,
                "reason": f"计算资源 {computer.label} 已禁用",
                "checked_at": checked_at,
            }
    except Exception as exc:  # noqa: BLE001  computer 元数据不可达
        return {
            "short_id": short_id,
            "accessible": False,
            "reason": f"计算资源状态不可达: {exc}",
            "checked_at": checked_at,
        }

    # 触达远程：is_empty() 会经 transport 列出 remote_path
    try:
        node.is_empty()
    except Exception as exc:  # noqa: BLE001  无真实 transport / 远程失联
        return {
            "short_id": short_id,
            "accessible": False,
            "reason": f"远程不可达: {exc}",
            "checked_at": checked_at,
        }

    # is_empty 成功即认为可访问（目录存在且能列出）
    return {
        "short_id": short_id,
        "accessible": True,
        "reason": "可访问",
        "checked_at": checked_at,
    }


def _degraded_response(kind: str, short_id: str, *, impact: str | None = None) -> dict:
    payload: dict = {
        "operation_id": f"{kind}-{uuid.uuid4().hex[:8]}",
        "kind": kind,
        "target": short_id,
        "message": _REMOTE_DEGRADED_MESSAGE,
    }
    if impact is not None:
        payload["impact"] = impact
    return payload


@router.post("/remote-data/{short_id}/retrieve")
def retrieve(short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """登记取回任务（降级：不真正执行远程 IO）。"""
    ensure_profile()
    load_node_by_short_id(db, short_id)  # 校验节点存在
    resp = _degraded_response("retrieve", short_id)
    write_audit(db, user, "remote.retrieve", "data", short_id, after={"operation_id": resp["operation_id"]})
    return resp


@router.post("/remote-data/{short_id}/stash")
def stash(short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """登记暂存任务（降级：不真正执行远程 IO）。"""
    ensure_profile()
    load_node_by_short_id(db, short_id)
    resp = _degraded_response("stash", short_id)
    write_audit(db, user, "remote.stash", "data", short_id, after={"operation_id": resp["operation_id"]})
    return resp


@router.post("/remote-data/{short_id}/restore")
def restore(short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """登记恢复任务（降级：不真正执行远程 IO）。"""
    ensure_profile()
    load_node_by_short_id(db, short_id)
    resp = _degraded_response("restore", short_id)
    write_audit(db, user, "remote.restore", "data", short_id, after={"operation_id": resp["operation_id"]})
    return resp


@router.post("/remote-data/{short_id}/clean")
def clean(
    short_id: str,
    user: User = Depends(require_role("data_admin")),
    db: Session = Depends(get_db),
) -> dict:
    """登记清理任务（降级，仅 data_admin）。清理前会展示仅存远程的文件。"""
    ensure_profile()
    load_node_by_short_id(db, short_id)
    resp = _degraded_response(
        "clean",
        short_id,
        impact="将清理远程工作目录，清理前会展示仅存远程的文件",
    )
    write_audit(db, user, "remote.clean", "data", short_id, after={"operation_id": resp["operation_id"]})
    return resp
