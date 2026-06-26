"""业务读模型表定义。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(128), default="")
    # researcher / lead / data_admin / resource_admin / visitor
    role: Mapped[str] = mapped_column(String(32), default="researcher")
    created_at: Mapped[datetime] = mapped_column(default=_now)


class Session(Base):
    __tablename__ = "sessions"

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    expires_at: Mapped[datetime] = mapped_column(default=_now)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    short_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    goal: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # 关联的 AiiDA Group（typed group, type="project"）
    aiida_group_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)

    members: Mapped[list[ProjectMember]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ProjectMember(Base):
    __tablename__ = "project_members"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # 成员在项目内的角色：member / lead（继承全局角色并收紧）
    role_in_project: Mapped[str] = mapped_column(String(32), default="member")

    project: Mapped[Project] = relationship(back_populates="members")


class ShortIdIndex(Base):
    """短编号 ↔ AiiDA 节点/对象 的索引（可重建）。"""

    __tablename__ = "short_id_index"

    short_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    # PRJ / EXP / RUN / DAT / GRP / CMP / COD
    kind: Mapped[str] = mapped_column(String(8), index=True)
    aiida_pk: Mapped[int | None] = mapped_column(nullable=True, index=True)
    aiida_uuid: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class AuditLog(Base):
    """业务审计：操作者/前后值/时间/原因。不可用 extras 自改。"""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    actor_username: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64), index=True)  # e.g. run.kill, judgement.set
    target_kind: Mapped[str] = mapped_column(String(32))
    target_id: Mapped[str] = mapped_column(String(64))
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=_now, index=True)


class TaskRecord(Base):
    """长任务登记（导入/导出/dump/删除/批量运行）。"""

    __tablename__ = "tasks"

    operation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # import/export/dump/delete/clone
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending/running/done/failed
    progress: Mapped[int] = mapped_column(default=0)  # 0-100
    result_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    log: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=_now, index=True)


class DatasetRelease(Base):
    """数据集发布快照（不可变成员清单）。"""

    __tablename__ = "dataset_releases"

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_short_id: Mapped[str] = mapped_column(String(32), index=True)
    version: Mapped[int] = mapped_column(default=1)
    member_uuids: Mapped[list] = mapped_column(JSON)
    member_hashes: Mapped[dict] = mapped_column(JSON)
    selection_criteria: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    license: Mapped[str] = mapped_column(String(255), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    archive_checksum: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
