"""删除路由：plan 预演（生成一次性 token） + execute 校验图指纹后删除。

PRD §6.17/§8.5，用例 TC-DEL-01..04。
仅负责人/管理员可调用；普通成员（researcher）被 403。
aiida.tools.delete_nodes 在当前 aiida 版本不可用 → 降级为逐节点 node.delete()。
"""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id, node_type_short
from ..auth import require_role, write_audit
from ..db import get_db
from ..models import User

router = APIRouter(tags=["deletions"])

# token → (short_ids, 图指纹=sorted(pks))。进程级缓存（MVP 单进程）。
_TOKENS: dict = {}


class DeletePlanBody(BaseModel):
    short_ids: list[str] = []


class DeleteExecuteBody(BaseModel):
    token: str


def _graph_fingerprint(pks: list[int]) -> tuple[int, ...]:
    """图指纹 = sorted(pks)；用于 execute 时校验 plan 与当前图未变。"""
    return tuple(sorted(pks))


@router.post("/deletions/plan")
def deletions_plan(
    body: DeletePlanBody,
    user: User = Depends(require_role("lead", "data_admin")),
    db: Session = Depends(get_db),
) -> dict:
    """预演：统计将直接删除的对象 + 一层 provenance 连带删除对象，生成一次性 token。"""
    ensure_profile()

    if not body.short_ids:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "未选择任何对象"))

    direct: list[dict] = []
    cascaded: list[dict] = []
    direct_pks: set[int] = set()
    cascaded_pks: set[int] = set()
    summary: dict[str, int] = {}

    for sid in body.short_ids:
        node, _ = load_node_by_short_id(db, sid)
        direct_pks.add(node.pk)
        tname = node_type_short(node)
        direct.append({"short_id": sid, "pk": node.pk, "type": tname})
        summary[tname] = summary.get(tname, 0) + 1
        # 一层 provenance：incoming 的 CALL/CREATE 链视为连带删除对象
        for link in node.get_incoming().all():
            linked = link.node
            if linked.pk in direct_pks or linked.pk in cascaded_pks:
                continue
            cascaded_pks.add(linked.pk)
            lt = node_type_short(linked)
            cascaded.append({"pk": linked.pk, "type": lt, "link_type": str(link.link_type)})
            summary[lt] = summary.get(lt, 0) + 1

    fingerprint = _graph_fingerprint(list(direct_pks | cascaded_pks))
    token = secrets.token_urlsafe(16)
    _TOKENS[token] = (list(body.short_ids), fingerprint)

    return {
        "direct": direct,
        "cascaded": cascaded,
        "summary": summary,
        "token": token,
    }


@router.post("/deletions/execute")
def deletions_execute(
    body: DeleteExecuteBody,
    user: User = Depends(require_role("lead", "data_admin")),
    db: Session = Depends(get_db),
) -> dict:
    """执行删除：校验图指纹一致后删除节点。"""
    ensure_profile()

    entry = _TOKENS.get(body.token)
    if entry is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.DELETE_STALE_TOKEN, "token 无效或已过期"))

    short_ids, stored_fingerprint = entry

    # 重新解析节点，计算当前图指纹
    nodes = []
    current_pks: set[int] = set()
    for sid in short_ids:
        node, _ = load_node_by_short_id(db, sid)
        nodes.append(node)
        current_pks.add(node.pk)
        for link in node.get_incoming().all():
            current_pks.add(link.node.pk)

    if _graph_fingerprint(list(current_pks)) != stored_fingerprint:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=errors.err(errors.DELETE_STALE_TOKEN, "图已变化，请重新预演"),
        )

    # 删除：优先 aiida.tools.delete_nodes(pks, dry_run=False)；
    # 不可用或失败时降级为 backend.delete（逐个尝试，已不存在则跳过，保证不抛）。
    deleted = 0
    target_pks = [n.pk for n in nodes]
    try:
        from aiida.tools import delete_nodes as _delete_nodes

        _, ran = _delete_nodes(target_pks, dry_run=False)
        if ran:
            deleted = len(target_pks)
    except Exception:  # noqa: BLE001
        try:
            from aiida.manage.manager import get_manager

            backend = get_manager().get_profile_storage()
            for pk in target_pks:
                try:
                    backend.delete(pk)
                    deleted += 1
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            deleted = 0

    write_audit(db, user, "delete.execute", "deletion", body.token, after={"deleted": deleted, "short_ids": short_ids})
    _TOKENS.pop(body.token, None)
    return {"deleted": deleted, "token": body.token}
