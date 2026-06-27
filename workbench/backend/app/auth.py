"""认证、授权与审计。

- 密码：stdlib hashlib.pbkdf2_hmac（不引入 passlib）。
- 令牌：secrets.token_urlsafe（不引入 JWT），存 sessions 表。
- 权限：实验室→项目→对象 三级；本模块提供 current_user 与项目级校验依赖。
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import errors
from .db import get_db
from .models import AuditLog, Session as SessionRow, User
from .schemas import Role

_TOKEN_TTL_DAYS = 30
bearer = HTTPBearer(auto_error=False)


# ---- 密码 ----


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    iterations = 100_000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
        return secrets.compare_digest(dk.hex(), hash_hex)
    except (ValueError, AttributeError):
        return False


# ---- 会话 ----


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    row = SessionRow(token=token, user_id=user.id, created_at=now, expires_at=now + timedelta(days=_TOKEN_TTL_DAYS))
    db.add(row)
    db.commit()
    return token


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or (credentials.scheme or "").lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=errors.err(errors.AUTH_REQUIRED, "未认证"))
    session = db.query(SessionRow).filter(SessionRow.token == credentials.credentials).first()
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=errors.err(errors.AUTH_REQUIRED, "未认证"))
    user = db.get(User, session.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=errors.err(errors.AUTH_REQUIRED, "未认证"))
    return user


def require_role(*roles: str):
    """依赖工厂：限制全局角色。"""

    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail=errors.err(errors.AUTH_ROLE_FORBIDDEN, "角色权限不足"),
            )
        return user

    return _dep


# ---- 项目级授权 ----


def user_can_access_project(db: Session, user: User, project_id: int) -> bool:
    """三级继承：负责人/数据管理员/资源管理员可访问全部；成员按 project_members。"""
    if user.role in (Role.LEAD.value, Role.DATA_ADMIN.value, Role.RESOURCE_ADMIN.value):
        return True
    from .models import ProjectMember

    return (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user.id)
        .first()
        is not None
    )


# ---- 审计 ----


def write_audit(
    db: Session,
    user: User,
    action: str,
    target_kind: str,
    target_id: str,
    before: dict | None = None,
    after: dict | None = None,
    reason: str = "",
) -> AuditLog:
    row = AuditLog(
        actor_id=user.id,
        actor_username=user.username,
        action=action,
        target_kind=target_kind,
        target_id=target_id,
        before=before,
        after=after,
        reason=reason,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
