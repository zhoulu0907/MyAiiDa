"""状态窗口影响查询路由（PRD §4.6）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.services import query_service

router = APIRouter(tags=["state_windows"])


@router.get("/state-windows/{state_window_id}/affected-targets")
def affected_targets(state_window_id: str, db: Session = Depends(get_db)) -> dict:
    return query_service.state_window_affected(db, state_window_id)
