"""复现包路由（PRD §4.7 / §7.10）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import CurrentUser, get_current_user
from app.schemas import ReproducibilityRequest
from app.services import reproducibility_service

router = APIRouter(tags=["reproducibility"])


@router.post("/reproducibility-packages")
def create_package(
    req: ReproducibilityRequest,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    return reproducibility_service.generate(
        db,
        target_type=req.target_type,
        target_id=req.target_id,
        include_files=req.include_files,
        include_logs=req.include_logs,
        include_state_summary=req.include_state_summary,
        actor_id=user.user_id,
    )
