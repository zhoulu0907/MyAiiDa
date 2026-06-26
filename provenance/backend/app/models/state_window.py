"""StateTimeWindow 状态时间窗口模型（PRD §3.8）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Enum, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.enums import GraphNodeType


class StateTimeWindow(Base):
    __tablename__ = "state_time_windows"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state_window_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    target_type: Mapped[GraphNodeType] = mapped_column(
        Enum(GraphNodeType, name="state_target_type", native_enum=False),
        nullable=False,
    )
    target_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    time_precision_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    timeseries_query: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    snapshot_summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    abnormal_flags: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
