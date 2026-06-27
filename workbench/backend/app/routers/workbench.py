"""工作台首页摘要。PRD §6.2/§8.1。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..aiida_client import ensure_profile
from ..auth import get_current_user
from ..db import get_db
from ..models import AuditLog, User

router = APIRouter(tags=["workbench"])


@router.get("/workbench/summary")
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    from aiida.orm import ProcessNode, QueryBuilder

    running = QueryBuilder().append(ProcessNode).count()
    # 近期活动（审计）
    activity = (
        db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(10).all()
    )
    return {
        "todo": 0,
        "running": running,
        "failed": 0,
        "pending_judgement": 0,
        "activity": [
            {"action": a.action, "actor": a.actor_username, "at": a.created_at.isoformat(), "target": a.target_id}
            for a in activity
        ],
    }
