"""DataArtifact 数据产物模型（PRD §3.5）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, Float, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.enums import ArtifactType, QualityStatus, StorageType


class DataArtifact(Base):
    __tablename__ = "data_artifacts"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    artifact_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    artifact_name: Mapped[str] = mapped_column(String(256), nullable=False)
    artifact_type: Mapped[ArtifactType] = mapped_column(
        Enum(ArtifactType, name="artifact_type", native_enum=False), nullable=False, index=True
    )
    storage_type: Mapped[StorageType] = mapped_column(
        Enum(StorageType, name="storage_type", native_enum=False), nullable=False
    )
    storage_uri: Mapped[str] = mapped_column(Text, nullable=False)
    schema_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    checksum: Mapped[str | None] = mapped_column(String(128), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    version: Mapped[str] = mapped_column(String(32), nullable=False, default="1", server_default="1")
    owner_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_by_node_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    quality_status: Mapped[QualityStatus] = mapped_column(
        Enum(QualityStatus, name="artifact_quality_status", native_enum=False),
        nullable=False,
        default=QualityStatus.UNKNOWN,
        server_default="unknown",
        index=True,
    )
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
