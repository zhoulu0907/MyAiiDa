"""等价计算复用查询路由（STEP2 §9，提交前复用决策）。

preflight 调用本路由判断是否存在等价已验证计算，供用户选择复用或仍重新计算。
MVP：以相同 data 输入节点为锚点，沿其 outgoing INPUT_CALC/INPUT_WORK 链找到
以其为输入的成功 ProcessNode，排除标记为无效缓存的（extras lab.cache.invalid==true）。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import _lab_dict, get_judgement, get_quality, short_id_of
from ..auth import get_current_user
from ..db import get_db
from ..models import User
from ..shortid import resolve

router = APIRouter(tags=["caching"])


class EquivalentQuery(BaseModel):
    template_id: str
    data_inputs: dict[str, str] = {}  # 端口名 -> 数据资产短编号
    parameters: dict[str, Any] = {}


def _is_invalid_cache(node) -> bool:
    """extras lab.cache.invalid==true 的节点不能作为缓存来源。"""
    return bool(_lab_dict(node).get("cache", {}).get("invalid", False))


def _candidate_summary(db: Session, node) -> dict:
    return {
        "run_short_id": short_id_of(db, node),
        "exit_status": node.exit_status,
        "judgement": get_judgement(node),
        "quality": get_quality(node),
        "ctime": node.ctime.isoformat(),
        "cached_from_explain": f"复用自历史计算 {node.label or node.node_type}",
    }


@router.post("/caching/equivalent")
def find_equivalent(
    body: EquivalentQuery, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    ensure_profile()
    from aiida import orm
    from aiida.common.links import LinkType
    from aiida.orm import ProcessNode

    # 解析 data_inputs 为 aiida 节点；缺失抛预检错误
    data_pks: set[int] = set()
    for short_id in body.data_inputs.values():
        row = resolve(short_id, db)
        if row is None or row.aiida_pk is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=errors.err(errors.PREFLIGHT_INPUT_INCOMPLETE, f"输入数据不存在: {short_id}"),
            )
        data_pks.add(row.aiida_pk)

    if not data_pks:
        return {"has_equivalent": False, "candidates": [], "message": "未提供输入数据，无法判断等价计算"}

    # MVP：对每个 data 节点取 outgoing INPUT_CALC/INPUT_WORK 链上的 ProcessNode
    # （即以该 data 为输入的计算），求交集为“以全部给定 data 为输入”的计算。
    # 链方向：source=data, target=calc/process（INPUT_CALC/INPUT_WORK），
    # 故从 data 视角是 outgoing。
    candidate_sets: list[set[int]] = []
    for pk in data_pks:
        data_node = orm.load_node(pk)
        pks = set()
        for link in data_node.get_outgoing(
            link_type=(LinkType.INPUT_CALC, LinkType.INPUT_WORK)
        ).all():
            n = link.node
            if isinstance(n, ProcessNode):
                pks.add(n.pk)
        candidate_sets.append(pks)

    common_pks = set.intersection(*candidate_sets) if candidate_sets else set()

    candidates = []
    for pk in common_pks:
        node = orm.load_node(pk)
        # 仅成功（exit_status==0，process_state finished）且未被标记无效缓存
        if node.exit_status != 0:
            continue
        if _is_invalid_cache(node):
            continue
        candidates.append(_candidate_summary(db, node))

    # 按 ctime 倒序：最新的等价计算优先复用
    candidates.sort(key=lambda c: c["ctime"], reverse=True)

    has_equivalent = len(candidates) > 0
    message = (
        "存在等价已验证计算，可选择复用或仍重新计算"
        if has_equivalent
        else "未找到等价已验证计算，将进行新计算"
    )
    return {"has_equivalent": has_equivalent, "candidates": candidates, "message": message}
