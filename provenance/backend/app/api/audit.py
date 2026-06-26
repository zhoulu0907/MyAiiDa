"""审计日志查询路由（PRD §4.10 / §10.2）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AuditLog
from app.services.serialize import serialize

router = APIRouter(tags=["audit"])


@router.get("/audit-logs")
def list_audit_logs(
    db: Session = Depends(get_db),
    action: str | None = None,
    target_id: str | None = None,
    page: int = 1,
    size: int = Query(50, le=200),
) -> dict:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if target_id:
        stmt = stmt.where(AuditLog.target_id == target_id)
    rows = db.execute(stmt.order_by(AuditLog.created_at.desc())).scalars().all()
    total = len(rows)
    paged = rows[(page - 1) * size : (page - 1) * size + size]
    return {"items": [serialize(r) for r in paged], "total": total, "page": page, "size": size}
