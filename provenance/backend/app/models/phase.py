"""Phase 阶段模型（PRD §3.2）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Enum, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.enums import PhaseStatus


class Phase(Base):
    __tablename__ = "phases"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phase_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    phase_name: Mapped[str] = mapped_column(String(256), nullable=False)
    phase_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    condition_expr: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[PhaseStatus] = mapped_column(
        Enum(PhaseStatus, name="phase_status", native_enum=False),
        nullable=False,
        default=PhaseStatus.PENDING,
        server_default="pending",
    )
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
