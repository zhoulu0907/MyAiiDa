"""ProvenanceEdge 追溯关系（边表，PRD §3.9）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.enums import Direction, EdgeType, GraphNodeType


class ProvenanceEdge(Base):
    __tablename__ = "provenance_edges"
    __table_args__ = (
        UniqueConstraint(
            "source_type",
            "source_id",
            "target_type",
            "target_id",
            "edge_type",
            name="uq_edge_endpoint_type",
        ),
        Index("ix_edge_source", "source_type", "source_id"),
        Index("ix_edge_target", "target_type", "target_id"),
        Index("ix_edge_type", "edge_type"),
    )

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    edge_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    source_type: Mapped[GraphNodeType] = mapped_column(
        Enum(GraphNodeType, name="edge_source_type", native_enum=False), nullable=False
    )
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[GraphNodeType] = mapped_column(
        Enum(GraphNodeType, name="edge_target_type", native_enum=False), nullable=False
    )
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    edge_type: Mapped[EdgeType] = mapped_column(
        Enum(EdgeType, name="edge_type", native_enum=False), nullable=False
    )
    direction: Mapped[Direction] = mapped_column(
        Enum(Direction, name="edge_direction", native_enum=False),
        nullable=False,
        default=Direction.FORWARD,
        server_default="forward",
    )
    confidence: Mapped[float] = mapped_column(
        Float, nullable=False, default=1.0, server_default="1.0"
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
