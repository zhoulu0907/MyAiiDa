"""持久化幂等服务（GAP-P2-004）。

替代 experiments.py 的内存幂等缓存（_SUBMIT_CACHE）：将幂等键与请求指纹落库，
跨进程/重启可复用。register 时按 key+request_hash 判定：匹配则复用，不匹配则 409。

表创建：init_db 仅导入 models，不会发现 models_idempotency 的表；故在首次访问前
由 ensure_idempotency_table() 显式建表（checkfirst 幂等，可重复调用）。
"""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from .db import get_engine
from .models_idempotency import IdempotencyRecord

IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"


def ensure_idempotency_table() -> None:
    """确保幂等表已建（checkfirst 幂等，可重复调用）。"""

    IdempotencyRecord.__table__.create(bind=get_engine(), checkfirst=True)


def register_idempotency(
    db: Session, key: str, user_id: int | None, request_hash: str
) -> IdempotencyRecord | None:
    """登记幂等键。

    :return: ``None`` 表示首次登记（已新建 pending 记录，调用方应执行业务并
        ``store_idempotency_result``）；返回 record 表示 key 已存在且 request_hash
        匹配（调用方可复用 ``record.result``，若 ``status == "done"``）。
    :raises HTTPException 409: key 已存在但 request_hash 不同。
    """
    ensure_idempotency_table()
    record = db.query(IdempotencyRecord).filter(IdempotencyRecord.key == key).first()
    if record is None:
        record = IdempotencyRecord(key=key, user_id=user_id, request_hash=request_hash, status="pending")
        db.add(record)
        db.commit()
        db.refresh(record)
        return None
    if record.request_hash != request_hash:
        msg = "幂等键已用于不同请求"
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": IDEMPOTENCY_CONFLICT, "message": msg}
        )
    return record


def store_idempotency_result(db: Session, key: str, result: dict) -> None:
    """写入幂等结果并标记 done；key 不存在则忽略。"""

    ensure_idempotency_table()
    record = db.query(IdempotencyRecord).filter(IdempotencyRecord.key == key).first()
    if record is None:
        return
    record.result = result
    record.status = "done"
    db.commit()
