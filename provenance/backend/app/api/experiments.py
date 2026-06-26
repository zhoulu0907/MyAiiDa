"""实验追溯路由（PRD §4.5）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.services import query_service

router = APIRouter(tags=["experiments"])


@router.get("/experiments/{experiment_id}")
def experiment_detail(experiment_id: str, db: Session = Depends(get_db)) -> dict:
    detail = query_service.experiment_detail(db, experiment_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="experiment not found")
    return detail
