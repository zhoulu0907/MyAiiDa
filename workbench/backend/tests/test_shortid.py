"""TC-SHORTID-01..03。"""

from __future__ import annotations

import pytest

from app import errors  # noqa: F401  (断言用到错误码时)
from app.shortid import KINDS, generate, parse, register, resolve


def test_generate_format_and_uniqueness(db_session):
    ids = [register("DAT", db_session) for _ in range(3)]
    assert len(set(ids)) == 3
    for sid in ids:
        kind, date, seq = parse(sid)
        assert kind == "DAT"
        assert date is not None and len(date) == 8
        assert seq >= 1


def test_parse_invalid():
    with pytest.raises(ValueError):
        parse("not-a-short-id")
    with pytest.raises(ValueError):
        parse("XXX-20260627-001")  # 未知 kind


def test_register_and_resolve(db_session):
    sid = register("RUN", db_session, aiida_pk=42, aiida_uuid="uuid-42")
    row = resolve(sid, db_session)
    assert row is not None
    assert row.aiida_pk == 42
    assert row.kind == "RUN"


def test_resolve_not_found(db_session):
    assert resolve("DAT-20260627-999", db_session) is None


def test_dateless_resource_kind(db_session):
    sid = register("CMP", db_session)
    kind, date, seq = parse(sid)
    assert kind == "CMP"
    assert date is None  # 资源短编号无日期
    assert sid.startswith("CMP-")


def test_kinds_complete():
    assert KINDS == {"PRJ", "EXP", "BAT", "RUN", "TSK", "STG", "NOD", "DAT", "DST", "GRP", "ARC", "CMP", "COD"}
