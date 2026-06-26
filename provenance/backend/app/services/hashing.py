"""确定性内容哈希（参数集 / 配置快照，PRD §3.6 / §3.7）。

相同内容（无论键顺序）必须产生相同哈希，用于参数集去重与版本判定。
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(obj: Any) -> str:
    """递归按键排序的紧凑 JSON 字符串（列表顺序保留）。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def content_hash(obj: Any) -> str:
    """sha256(canonical_json(obj))，返回 64 位十六进制。"""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()
