"""运行时状态路由（GAP-P0-001 / PRD §12）：前后端连接及依赖摘要。"""

from __future__ import annotations

from fastapi import APIRouter

from ..aiida_client import ensure_profile

router = APIRouter(tags=["runtime"])


@router.get("/runtime/status")
def runtime_status() -> dict:
    """前端探测后端可达性 + 依赖摘要（不泄露凭据/堆栈）。"""
    broker = None
    storage_ok = False
    try:
        from aiida import get_profile

        prof = get_profile()
        broker = prof.process_control_backend if prof else None
        ensure_profile()
        storage_ok = True
    except Exception:  # noqa: BLE001  readiness 探测不抛
        storage_ok = False
    return {
        "status": "ok" if storage_ok else "degraded",
        "storage_ok": storage_ok,
        "broker": broker,
    }