"""业务 ID 生成。"""

from __future__ import annotations

import uuid


def gen_id(prefix: str) -> str:
    """生成 `<prefix>_<hex16>` 形式的业务 ID。"""
    return f"{prefix}_{uuid.uuid4().hex[:16]}"
