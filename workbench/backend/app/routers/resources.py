"""资源中心（Computer / Code / 插件）—— MVP 只读。

对应 PRD §6.14 / §8.6，用例 TC-RES-01..04。
安全约束：响应中绝不包含 transport 凭据/密钥/环境机密（白名单序列化）。
"""

from __future__ import annotations

from fastapi import APIRouter

from ..aiida_client import ensure_profile

router = APIRouter(tags=["resources"])


def _computer_summary(computer) -> dict:
    """白名单字段，避免泄露 transport 配置中的凭据。"""
    return {
        "short_id": None,  # 资源短编号由 readmodel 补充；MVP 暂空
        "name": computer.label,
        "hostname": computer.hostname,
        "scheduler": computer.scheduler_type,
        "transport_type": computer.transport_type,  # 仅类型名，不含配置
        "enabled": computer.is_enabled(),
        "description": computer.description,
    }


@router.get("/computers")
def list_computers() -> dict:
    """Computer 列表 + 连通性/负载（MVP：基本信息 + enabled 状态）。"""
    from aiida.orm import Computer, QueryBuilder

    ensure_profile()
    builder = QueryBuilder().append(Computer)
    items = [_computer_summary(row[0]) for row in builder.iterall()]
    return {"items": items, "count": len(items)}


@router.get("/codes")
def list_codes() -> dict:
    """Code 列表 + 验证状态（MVP：基本信息）。"""
    from aiida.orm import QueryBuilder

    from aiida.orm import Code

    ensure_profile()
    builder = QueryBuilder().append(Code)
    items = [
        {
            "short_id": None,
            "name": code.label,
            "plugin": code.default_calc_job_plugin,
            "computer": code.computer.label if code.computer is not None else None,
            "type": "installed" if code.is_local() is False else "portable",
        }
        for (code,) in builder.iterall()
    ]
    return {"items": items, "count": len(items)}


@router.get("/plugins")
def list_plugins() -> dict:
    """已安装 entry points（计算/工作流/数据/调度/传输/组）。"""
    from aiida.plugins import entry_point

    ensure_profile()
    groups = ["calculations", "workflows", "data", "schedulers", "transports", "groups"]
    result = {}
    for group in groups:
        try:
            names = sorted(entry_point.get_entry_point_names(group))
        except Exception:  # noqa: BLE001
            names = []
        result[group] = names
    return {"groups": result}
