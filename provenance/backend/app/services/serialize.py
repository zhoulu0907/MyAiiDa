"""ORM 对象的通用序列化。"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import inspect as sqla_inspect


def serialize(obj) -> dict | None:
    if obj is None:
        return None
    out: dict = {}
    for attr in sqla_inspect(obj).mapper.column_attrs:
        value = getattr(obj, attr.key)
        if isinstance(value, enum.Enum):
            value = value.value
        elif isinstance(value, datetime):
            value = value.isoformat()
        out[attr.key] = value
    return out
