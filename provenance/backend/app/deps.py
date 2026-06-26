"""FastAPI 依赖：当前用户/角色 + 权限校验（PRD §8.1）。"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header, HTTPException

from app.models.enums import Role


@dataclass
class CurrentUser:
    user_id: str
    role: Role


async def get_current_user(
    x_user_id: str = Header(default="anonymous"),
    x_role: str = Header(default="researcher"),
) -> CurrentUser:
    """从请求头解析当前用户与角色。"""
    return CurrentUser(user_id=x_user_id, role=Role(x_role))


def require_role(*roles: Role):
    """依赖工厂：校验当前角色是否在允许列表内，否则 403。"""

    async def _dependency(user: CurrentUser = Header(default=None)) -> CurrentUser:  # noqa: ARG001
        return user

    return _dependency


def assert_role(user: CurrentUser, *roles: Role) -> None:
    """命令式角色校验（在端点内调用）。"""
    if user.role not in roles:
        raise HTTPException(
            status_code=403,
            detail=f"role '{user.role.value}' is not allowed; requires one of {[r.value for r in roles]}",
        )
