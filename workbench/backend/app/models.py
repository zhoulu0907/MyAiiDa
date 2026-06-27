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


# ---- 实验 / 任务 MVP 业务对象（PRD_MVP §3）----


class Experiment(Base):
    """实验：数据产生的基本业务单元（EXP），可独立或归属任务节点。"""

    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(primary_key=True)
    short_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    template_id: Mapped[str] = mapped_column(String(64), default="")
    template_version: Mapped[str] = mapped_column(String(32), default="")
    # 任务内实验归属（独立实验为 None）
    task_id: Mapped[int | None] = mapped_column(ForeignKey("research_tasks.id"), nullable=True, index=True)
    stage_id: Mapped[int | None] = mapped_column(ForeignKey("task_stages.id"), nullable=True)
    node_id: Mapped[int | None] = mapped_column(ForeignKey("task_nodes.id"), nullable=True)
    is_standalone: Mapped[bool] = mapped_column(default=True)
    experiment_type: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="草稿")  # 草稿/等待资源/运行中/已完成/需关注/已停止
    judgement: Mapped[str] = mapped_column(String(32), default="待判读")  # 待判读/可用/存疑/排除
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    parameter_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    code_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    computer_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    queue: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latest_run_short_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    run_count: Mapped[int] = mapped_column(default=0)
    output_data_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    updated_at: Mapped[datetime] = mapped_column(default=_now)


class ExperimentBatch(Base):
    """实验批次（BAT）：参数扫描/多样本执行集合，不是任务。"""

    __tablename__ = "experiment_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    short_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    template_id: Mapped[str] = mapped_column(String(64), default="")
    experiment_ids: Mapped[list] = mapped_column(JSON)  # EXP short_id 列表
    matrix_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(default=_now)


class ResearchTask(Base):
    """任务（TSK）：面向科研目标的流程编排对象。表名 research_tasks 避免与 TaskRecord 冲突。"""

    __tablename__ = "research_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    short_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    objective: Mapped[str] = mapped_column(Text, default="")
    task_type: Mapped[str] = mapped_column(String(64), default="")
    template_id: Mapped[str] = mapped_column(String(64), default="")
    template_version: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(String(32), default="草稿")  # 草稿/待执行/运行中/部分失败/已完成/需关注/已停止/已归档
    current_stage_id: Mapped[int | None] = mapped_column(nullable=True)
    node_count: Mapped[int] = mapped_column(default=0)
    completed_count: Mapped[int] = mapped_column(default=0)
    failed_count: Mapped[int] = mapped_column(default=0)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    root_process_uuid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result_data_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    archive_short_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    updated_at: Mapped[datetime] = mapped_column(default=_now)


class TaskStage(Base):
    """任务阶段（STG）。"""

    __tablename__ = "task_stages"

    id: Mapped[int] = mapped_column(primary_key=True)
    short_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    order: Mapped[int] = mapped_column(default=0)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="未开始")
    node_count: Mapped[int] = mapped_column(default=0)
    completed_count: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class TaskNode(Base):
    """任务节点（NOD）：实验/计算/判断/人工确认等。"""

    __tablename__ = "task_nodes"

    id: Mapped[int] = mapped_column(primary_key=True)
    short_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.id"), index=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("task_stages.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    order: Mapped[int] = mapped_column(default=0)
    node_type: Mapped[str] = mapped_column(String(32), default="experiment")  # experiment/calculation/decision/manual_approval/parameter/config
    predecessor_ids: Mapped[list] = mapped_column(JSON)  # NOD id 列表
    status: Mapped[str] = mapped_column(String(32), default="未开始")  # 未开始/等待前置节点/等待资源/运行中/已完成/失败/跳过/人工确认中/已停止
    bound_experiment_id: Mapped[int | None] = mapped_column(ForeignKey("experiments.id"), nullable=True)
    bound_run_short_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bound_data_asset_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    config_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    updated_at: Mapped[datetime] = mapped_column(default=_now)
