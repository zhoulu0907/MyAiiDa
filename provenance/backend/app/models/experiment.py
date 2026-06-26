"""ExperimentRun 实验执行模型（PRD §3.4），与 ExecutionNode 一对一。"""

from __future__ import annotations

from sqlalchemy import Enum, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.enums import QualityStatus


class ExperimentRun(Base):
    __tablename__ = "experiment_runs"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    experiment_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    node_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    experiment_type: Mapped[str] = mapped_column(String(128), nullable=False)
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    device_group_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    parameter_set_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    acquisition_config_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    config_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    state_window_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    quality_status: Mapped[QualityStatus] = mapped_column(
        Enum(QualityStatus, name="exp_quality_status", native_enum=False),
        nullable=False,
        default=QualityStatus.UNKNOWN,
        server_default="unknown",
    )
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
