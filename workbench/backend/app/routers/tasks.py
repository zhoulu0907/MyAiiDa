"""任务路由：长任务登记列表 + SSE 状态事件。

PRD §6.18/§8.7，用例 TC-TASK-01..02。
任务（导入/导出/dump/删除/批量运行）登记在 TaskRecord 表。
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import errors
from ..auth import get_current_user
from ..db import get_db
from ..models import TaskRecord, User

router = APIRouter(tags=["tasks"])


@router.get("/tasks")
def list_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """列出当前用户的任务（按 created_at 倒序）。"""
    rows = (
        db.query(TaskRecord)
        .filter(TaskRecord.user_id == user.id)
        .order_by(TaskRecord.created_at.desc())
        .all()
    )
    items = [
        {
            "operation_id": r.operation_id,
            "kind": r.kind,
            "status": r.status,
            "progress": r.progress,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
    return {"items": items, "count": len(items)}


@router.get("/tasks/{operation_id}/events")
async def task_events(
    operation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """SSE：推送该任务当前状态快照一次（MVP：连接时推送当前状态，最终状态以 storage 为准）。"""
    from sse_starlette.sse import EventSourceResponse

    row = db.query(TaskRecord).filter(TaskRecord.operation_id == operation_id).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "任务不存在"))

    snapshot = {
        "operation_id": row.operation_id,
        "kind": row.kind,
        "status": row.status,
        "progress": row.progress,
    }

    async def event_stream():
        yield {"event": "snapshot", "data": json.dumps(snapshot)}

    return EventSourceResponse(event_stream())
