"""持久化幂等记录表定义（GAP-P2-004）。

独立于 models.py 新建（不改既有文件）。init_db 仅 import models，不会自动发现本表；
故由 idempotency.ensure_idempotency_table() 在运行时显式建表（checkfirst 幂等）。
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class IdempotencyRecord(Base):
    """幂等键 → 请求指纹与结果（持久化幂等，替代内存缓存）。

    同一 key 复用结果；key 相同但请求指纹不同则视为冲突（409）。
    """

    __tablename__ = "idempotency_records"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    request_hash: Mapped[str] = mapped_column(String(128))
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # pending（已登记，结果未写）/ done（结果已写）
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(default=_now)
