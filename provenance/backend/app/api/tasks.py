"""任务图谱路由（PRD §4.2）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.services import query_service

router = APIRouter(tags=["tasks"])


@router.get("/lineage")
def lineage(
    source_type: str,
    source_id: str,
    direction: str = "upstream",
    depth: int = 3,
    db: Session = Depends(get_db),
) -> dict:
    """通用溯源：支持 task/artifact/node/experiment 为起点的上下游图谱。"""
    return query_service.lineage(db, source_type, source_id, direction, depth)


@router.get("/tasks/{task_id}/graph")
def task_graph(
    task_id: str,
    db: Session = Depends(get_db),
    depth: int = 3,
    include_artifacts: bool = True,
    include_state: bool = True,
    include_logs: bool = True,
    only_actual_path: bool = False,
) -> dict:
    return query_service.task_graph(
        db,
        task_id,
        depth=depth,
        include_artifacts=include_artifacts,
        include_state=include_state,
        include_logs=include_logs,
        only_actual_path=only_actual_path,
    )
