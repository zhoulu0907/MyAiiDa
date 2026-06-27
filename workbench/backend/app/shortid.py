"""短编号生成与解析（PRD §3.2）。

格式：
- 业务对象：`KIND-YYYYMMDD-NNN`，如 DAT-20260627-001
- 资源：`KIND-NNN`，如 CMP-001（无日期）
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from .models import ShortIdIndex

KINDS = {"PRJ", "EXP", "BAT", "RUN", "TSK", "STG", "NOD", "DAT", "DST", "GRP", "ARC", "CMP", "COD"}
_DATELESS = {"CMP", "COD"}

_RE = re.compile(r"^(?P<kind>[A-Z]{3})(?:-(?P<date>\d{8}))?-(?P<seq>\d{3,})$")


def generate(kind: str, db: Session) -> str:
    if kind not in KINDS:
        msg = f"Unknown short id kind: {kind}"
        raise ValueError(msg)

    if kind in _DATELESS:
        prefix = f"{kind}-"
        existing = db.query(ShortIdIndex).filter(ShortIdIndex.short_id.like(f"{prefix}%")).all()
        seq = len(existing) + 1
        candidate = f"{prefix}{seq:03d}"
        while db.query(ShortIdIndex).filter(ShortIdIndex.short_id == candidate).first():
            seq += 1
            candidate = f"{prefix}{seq:03d}"
        return candidate

    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    prefix = f"{kind}-{today}-"
    existing = db.query(ShortIdIndex).filter(ShortIdIndex.short_id.like(f"{prefix}%")).all()
    seq = len(existing) + 1
    candidate = f"{prefix}{seq:03d}"
    while db.query(ShortIdIndex).filter(ShortIdIndex.short_id == candidate).first():
        seq += 1
        candidate = f"{prefix}{seq:03d}"
    return candidate


def register(
    kind: str,
    db: Session,
    aiida_pk: int | None = None,
    aiida_uuid: str | None = None,
    project_id: int | None = None,
) -> str:
    short_id = generate(kind, db)
    row = ShortIdIndex(
        short_id=short_id, kind=kind, aiida_pk=aiida_pk, aiida_uuid=aiida_uuid, project_id=project_id
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return short_id


def parse(short_id: str) -> tuple[str, str | None, int]:
    """返回 (kind, date|None, seq)。非法抛 ValueError。"""
    m = _RE.match(short_id)
    if not m or m.group("kind") not in KINDS:
        msg = f"Invalid short id: {short_id}"
        raise ValueError(msg)
    return m.group("kind"), m.group("date"), int(m.group("seq"))


def resolve(short_id: str, db: Session) -> ShortIdIndex | None:
    parse(short_id)  # 校验格式
    return db.query(ShortIdIndex).filter(ShortIdIndex.short_id == short_id).first()
