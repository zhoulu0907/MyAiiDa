"""TC-GAP-P2-004：持久化幂等。

register：首次新建 pending 返回 None；同 key 同 hash 返回已有记录；同 key 不同 hash → 409。
store_result 后再 register 可读到 result 与 done 状态。
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import delete

from app.idempotency import register_idempotency, store_idempotency_result, ensure_idempotency_table
from app.models_idempotency import IdempotencyRecord


@pytest.fixture(autouse=True)
def _clean_idempotency(db_session):
    """每测试前确保表存在并清空（conftest._clean_readmodels 未含此表）。"""
    ensure_idempotency_table()
    db_session.execute(delete(IdempotencyRecord))
    db_session.commit()
    yield


def test_register_first_creates_pending_returns_none(db_session):
    r = register_idempotency(db_session, "K", user_id=1, request_hash="hash-A")
    assert r is None  # 首次登记 → 新建 pending，调用方应执行业务


def test_register_same_key_same_hash_returns_record(db_session):
    register_idempotency(db_session, "K", user_id=1, request_hash="hash-A")  # 首次
    again = register_idempotency(db_session, "K", user_id=1, request_hash="hash-A")
    assert again is not None
    assert again.key == "K"
    assert again.request_hash == "hash-A"
    assert again.status == "pending"  # 同一条记录（首次创建的 pending）


def test_register_same_key_different_hash_conflict(db_session):
    register_idempotency(db_session, "K", user_id=1, request_hash="hash-A")
    with pytest.raises(HTTPException) as exc:
        register_idempotency(db_session, "K", user_id=1, request_hash="hash-B")
    assert exc.value.status_code == 409


def test_store_result_then_read(db_session):
    register_idempotency(db_session, "K", user_id=1, request_hash="hash-A")
    store_idempotency_result(db_session, "K", {"batch_short_id": "EXP-x", "count": 1})

    record = register_idempotency(db_session, "K", user_id=1, request_hash="hash-A")
    assert record is not None
    assert record.status == "done"
    assert record.result == {"batch_short_id": "EXP-x", "count": 1}
