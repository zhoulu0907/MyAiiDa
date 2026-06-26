"""事件接入路由（PRD §4.1 / §7.2）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import RawEvent
from app.models.enums import ProcessingStatus
from app.schemas import EventCreate
from app.services import event_processor

router = APIRouter(tags=["events"])


@router.post("/events")
def ingest_events(
    payload: list[EventCreate] | EventCreate, db: Session = Depends(get_db)
) -> list[dict]:
    events = payload if isinstance(payload, list) else [payload]
    results = event_processor.ingest_events(db, [e.model_dump() for e in events])
    return [
        {
            "event_id": r.event_id,
            "status": "accepted",
            "processing_status": r.processing_status.value,
            "duplicated": r.duplicated,
            "error": r.error,
        }
        for r in results
    ]


@router.get("/events/failed")
def list_failed(db: Session = Depends(get_db)) -> list[dict]:
    rows = (
        db.execute(
            select(RawEvent).where(RawEvent.processing_status == ProcessingStatus.FAILED)
        )
        .scalars()
        .all()
    )
    return [
        {"event_id": r.event_id, "event_type": r.event_type.value, "error": r.error}
        for r in rows
    ]


@router.post("/events/{event_id}/replay")
def replay(event_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        r = event_processor.replay_event(db, event_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return {
        "event_id": r.event_id,
        "processing_status": r.processing_status.value,
        "duplicated": r.duplicated,
    }
