"""追溯关系（边）的幂等创建。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProvenanceEdge
from app.models.enums import Direction, EdgeType, GraphNodeType
from app.services.ids import gen_id


def ensure_edge(
    db: Session,
    *,
    source_type: GraphNodeType,
    source_id: str,
    target_type: GraphNodeType,
    target_id: str,
    edge_type: EdgeType,
    confidence: float = 1.0,
    created_by: str = "system",
    metadata_: dict | None = None,
) -> ProvenanceEdge:
    """若同一 (source,target,edge_type) 边已存在则返回既有，否则创建。"""
    stmt = select(ProvenanceEdge).where(
        ProvenanceEdge.source_type == source_type,
        ProvenanceEdge.source_id == source_id,
        ProvenanceEdge.target_type == target_type,
        ProvenanceEdge.target_id == target_id,
        ProvenanceEdge.edge_type == edge_type,
    )
    existing = db.execute(stmt).scalar_one_or_none()
    if existing is not None:
        return existing

    edge = ProvenanceEdge(
        edge_id=gen_id("edge"),
        source_type=source_type,
        source_id=source_id,
        target_type=target_type,
        target_id=target_id,
        edge_type=edge_type,
        direction=Direction.FORWARD,
        confidence=confidence,
        created_by=created_by,
        metadata_=metadata_ or {},
    )
    db.add(edge)
    db.flush()
    return edge
