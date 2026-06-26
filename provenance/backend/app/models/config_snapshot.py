"""ConfigSnapshot 配置快照模型（PRD §3.7）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ConfigSnapshot(Base):
    __tablename__ = "config_snapshots"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    config_snapshot_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    snapshot_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    hardware_topology: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    software_versions: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    control_parameters: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    device_configs: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    environment_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
