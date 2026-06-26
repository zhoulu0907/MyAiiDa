"""数据产物 CRUD 服务（PRD §4.8 / §7.3）。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import DataArtifact
from app.models.enums import (
    ArtifactType,
    EdgeType,
    GraphNodeType,
    QualityStatus,
    StorageType,
)
from app.services.edge_service import ensure_edge
from app.services.ids import gen_id


def register_artifact(
    db: Session,
    *,
    artifact_name: str,
    artifact_type: str,
    storage_type: str = "object",
    storage_uri: str,
    checksum: str | None = None,
    size_bytes: int | None = None,
    schema_id: str | None = None,
    version: str = "1",
    owner_id: str = "unknown",
    created_by_node_id: str | None = None,
    metadata_: dict | None = None,
    quality_status: str = "unknown",
    artifact_id: str | None = None,
) -> DataArtifact:
    aid = artifact_id or gen_id("art")
    a = db.execute(
        select(DataArtifact).where(DataArtifact.artifact_id == aid)
    ).scalar_one_or_none()
    if a is None:
        a = DataArtifact(
            artifact_id=aid,
            artifact_name=artifact_name,
            artifact_type=ArtifactType(artifact_type),
            storage_type=StorageType(storage_type),
            storage_uri=storage_uri,
            checksum=checksum,
            size_bytes=size_bytes,
            schema_id=schema_id,
            version=version,
            owner_id=owner_id,
            metadata_=metadata_ or {},
            quality_status=QualityStatus(quality_status),
        )
        db.add(a)
        db.flush()
    if created_by_node_id:
        a.created_by_node_id = created_by_node_id
        ensure_edge(
            db,
            source_type=GraphNodeType.NODE,
            source_id=created_by_node_id,
            target_type=GraphNodeType.ARTIFACT,
            target_id=aid,
            edge_type=EdgeType.GENERATED,
        )
    db.commit()
    return a


def get_artifact(db: Session, artifact_id: str) -> DataArtifact | None:
    return db.execute(
        select(DataArtifact).where(DataArtifact.artifact_id == artifact_id)
    ).scalar_one_or_none()


def list_artifacts(
    db: Session,
    *,
    artifact_type: str | None = None,
    quality_status: str | None = None,
    owner_id: str | None = None,
    page: int = 1,
    size: int = 20,
) -> dict:
    stmt = select(DataArtifact)
    if artifact_type:
        stmt = stmt.where(DataArtifact.artifact_type == ArtifactType(artifact_type))
    if quality_status:
        stmt = stmt.where(DataArtifact.quality_status == QualityStatus(quality_status))
    if owner_id:
        stmt = stmt.where(DataArtifact.owner_id == owner_id)
    rows = (
        db.execute(stmt.order_by(DataArtifact.created_at.desc())).scalars().all()
    )
    items = [r for r in rows if not (r.metadata_ or {}).get("deleted")]
    total = len(items)
    paged = items[(page - 1) * size : (page - 1) * size + size]
    return {"items": paged, "total": total, "page": page, "size": size}


def soft_delete_artifact(db: Session, artifact_id: str) -> bool:
    """仅删除注册关系（标记 metadata.deleted），不触碰物理数据。"""
    a = get_artifact(db, artifact_id)
    if a is None:
        return False
    a.metadata_ = {**(a.metadata_ or {}), "deleted": True}
    db.commit()
    return True
