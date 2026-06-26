"""数据产物路由（PRD §4.8 / §7.3）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import CurrentUser, assert_role, get_current_user
from app.models.enums import ActorType, AuditAction, Role
from app.schemas import ArtifactCreate
from app.services import artifact_service, audit_service, query_service
from app.services.serialize import serialize

router = APIRouter(tags=["artifacts"])


@router.post("/artifacts")
def create_artifact(req: ArtifactCreate, db: Session = Depends(get_db)) -> dict:
    a = artifact_service.register_artifact(db, **req.model_dump())
    return serialize(a)


@router.get("/artifacts")
def list_artifacts(
    db: Session = Depends(get_db),
    artifact_type: str | None = None,
    quality_status: str | None = None,
    owner_id: str | None = None,
    page: int = 1,
    size: int = Query(20, le=100),
) -> dict:
    res = artifact_service.list_artifacts(
        db,
        artifact_type=artifact_type,
        quality_status=quality_status,
        owner_id=owner_id,
        page=page,
        size=size,
    )
    return {
        "items": [serialize(a) for a in res["items"]],
        "total": res["total"],
        "page": res["page"],
        "size": res["size"],
    }


@router.get("/artifacts/{artifact_id}")
def get_artifact(artifact_id: str, db: Session = Depends(get_db)) -> dict:
    a = artifact_service.get_artifact(db, artifact_id)
    if a is None:
        raise HTTPException(status_code=404, detail="artifact not found")
    return serialize(a)


@router.get("/artifacts/{artifact_id}/upstream")
def upstream(artifact_id: str, db: Session = Depends(get_db), depth: int = 5) -> dict:
    return query_service.artifact_upstream(db, artifact_id, depth=depth)


@router.get("/artifacts/{artifact_id}/downstream")
def downstream(artifact_id: str, db: Session = Depends(get_db), depth: int = 5) -> dict:
    return query_service.artifact_downstream(db, artifact_id, depth=depth)


@router.delete("/artifacts/{artifact_id}")
def delete_artifact(
    artifact_id: str,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    assert_role(user, Role.DATA_MANAGER, Role.ADMIN)
    ok = artifact_service.soft_delete_artifact(db, artifact_id)
    if not ok:
        raise HTTPException(status_code=404, detail="artifact not found")
    audit_service.record(
        db,
        actor_id=user.user_id,
        actor_type=ActorType.USER,
        action=AuditAction.DELETE_OR_ARCHIVE,
        target_type="artifact",
        target_id=artifact_id,
    )
    db.commit()
    return {"deleted": True, "physical": False}
