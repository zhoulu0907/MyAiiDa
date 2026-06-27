"""批次监控路由：状态漏斗、运行列表、SSE 实时事件。PRD §6.7/§8.2，用例 TC-BAT-01..04。"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import cursor_offset, get_judgement, paginate, run_status_of, short_id_of
from ..auth import get_current_user
from ..db import get_db
from ..models import User
from ..shortid import resolve

router = APIRouter(tags=["batches"])


def _batch_group(exp_short_id: str):
    from aiida.orm import Group, QueryBuilder

    row = QueryBuilder().append(Group, filters={"extras.workbench.exp_short_id": exp_short_id}).first()
    return row[0] if row else None


def _require_batch(exp_short_id: str):
    group = _batch_group(exp_short_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "批次不存在"))
    return group


@router.get("/batches/{exp_short_id}")
def batch_summary(exp_short_id: str, user: User = Depends(get_current_user)) -> dict:
    ensure_profile()
    from aiida.orm import ProcessNode

    group = _require_batch(exp_short_id)
    status_counts: dict[str, int] = {}
    judgement_board: dict[str, int] = {}
    for node in group.nodes:
        if isinstance(node, ProcessNode):
            rs = run_status_of(node)
            status_counts[rs] = status_counts.get(rs, 0) + 1
            j = get_judgement(node)
            judgement_board[j] = judgement_board.get(j, 0) + 1
    return {"batch_short_id": exp_short_id, "status_counts": status_counts, "judgement_board": judgement_board}


@router.get("/batches/{exp_short_id}/runs")
def batch_runs(
    exp_short_id: str,
    cursor: str | None = None,
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    from aiida.orm import ProcessNode

    group = _require_batch(exp_short_id)
    offset = cursor_offset(cursor)
    runs = []
    for node in group.nodes:
        if isinstance(node, ProcessNode):
            runs.append(
                {
                    "short_id": short_id_of(db, node),
                    "name": node.label or node.process_type or "运行",
                    "status": run_status_of(node),
                    "exit_status": node.exit_status,
                    "judgement": get_judgement(node),
                    "pk": node.pk,
                }
            )
    return paginate(runs, offset, limit)


@router.get("/batches/{exp_short_id}/events")
async def batch_events(exp_short_id: str, user: User = Depends(get_current_user)):
    """SSE：推送批次当前状态快照（MVP：连接时推送一次聚合，最终状态以 storage 为准）。"""
    ensure_profile()
    from sse_starlette.sse import EventSourceResponse

    group = _require_batch(exp_short_id)

    async def event_stream():
        from aiida.orm import ProcessNode

        status_counts: dict[str, int] = {}
        for node in group.nodes:
            if isinstance(node, ProcessNode):
                rs = run_status_of(node)
                status_counts[rs] = status_counts.get(rs, 0) + 1
        yield {"event": "snapshot", "data": json.dumps({"batch_short_id": exp_short_id, "status_counts": status_counts})}

    return EventSourceResponse(event_stream())
