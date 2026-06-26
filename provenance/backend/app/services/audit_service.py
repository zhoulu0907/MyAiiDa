"""审计日志记录（PRD §3.12 / §10.2）。"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AuditLog
from app.models.enums import ActorType, AuditAction
from app.services.ids import gen_id


def record(
    db: Session,
    *,
    actor_id: str,
    actor_type: ActorType,
    action: AuditAction,
    target_type: str,
    target_id: str,
    before_value: dict | None = None,
    after_value: dict | None = None,
    detail: dict | None = None,
) -> AuditLog:
    log = AuditLog(
        audit_id=gen_id("audit"),
        actor_id=actor_id,
        actor_type=actor_type,
        action=action,
        target_type=target_type,
        target_id=target_id,
        before_value=before_value,
        after_value=after_value,
        detail=detail,
    )
    db.add(log)
    db.flush()
    return log
