"""统一对象授权服务（GAP-P0-006）。

每次对象访问：短编号 → ShortIdIndex.project_id → 用户项目权限。
无权限统一返回 404（防枚举，不泄露存在性/名称/类型）。

管理员（lead/data_admin/resource_admin）当前策略：可访问全部项目（PRD §6.1 要求
"由明确策略决定"，MVP 阶段采用此策略并记录在案，后续可收紧为按项目成员）。
"""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from . import errors
from .models import ProjectMember, ShortIdIndex, User

ADMIN_ROLES = {"lead", "data_admin", "resource_admin"}


def user_project_ids(db: Session, user: User) -> set[int] | None:
    """用户可访问的项目 id 集合。

    返回 None 表示"全部"（管理员策略）；否则为该用户为成员的项目 id 集合。
    project_id 为 None 的共享/导入数据：仅管理员可见（普通用户需显式共享，后续实现）。
    """
    if user.role in ADMIN_ROLES:
        return None
    return {pm.project_id for pm in db.query(ProjectMember).filter(ProjectMember.user_id == user.id).all()}


def authorize_short_id(db: Session, user: User, short_id: str, action: str = "read") -> ShortIdIndex:
    """短编号 → 授权后的索引行；无权/不存在统一抛 404（防枚举）。"""
    from .shortid import resolve

    row = resolve(short_id, db)
    if row is None or row.aiida_pk is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "对象不存在"))
    visible = user_project_ids(db, user)
    if visible is not None and row.project_id not in visible:
        # 防枚举：对无权对象返回与"不存在"相同的 404，不泄露存在性
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "对象不存在"))
    return row


def visible_aiida_pks(db: Session, user: User, kind: str) -> list[int]:
    """用户可见的某类型(kind)对象的 aiida_pk 列表（用于列表在查询阶段过滤权限）。"""
    visible = user_project_ids(db, user)
    q = db.query(ShortIdIndex).filter(ShortIdIndex.kind == kind, ShortIdIndex.aiida_pk.isnot(None))
    if visible is not None:
        q = q.filter(ShortIdIndex.project_id.in_(visible))
    return [r.aiida_pk for r in q.all()]
