"""项目路由：列表、新建、驾驶舱聚合。PRD §6.3/§6.4/§8.1，用例 TC-PROJ-01..04。

项目 = AiiDA Group（extras workbench.kind=project）+ Project 行 + 成员。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import get_judgement, run_status_of, short_id_of
from ..auth import get_current_user, user_can_access_project, write_audit
from ..db import get_db
from ..models import AuditLog, Project, ProjectMember, User
from ..schemas import Role
from ..shortid import register

router = APIRouter(tags=["projects"])


class ProjectCreate(BaseModel):
    name: str
    goal: str = ""


def _load_project(db: Session, short_id: str) -> Project:
    p = db.query(Project).filter(Project.short_id == short_id).first()
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "项目不存在"))
    return p


def _project_group(p: Project):
    from aiida.orm import Group, QueryBuilder

    if not p.aiida_group_label:
        return None
    row = QueryBuilder().append(Group, filters={"label": p.aiida_group_label}).first()
    return row[0] if row else None


@router.get("/projects")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    items = []
    for p in db.query(Project).all():
        if user_can_access_project(db, user, p.id):
            member_count = db.query(ProjectMember).filter(ProjectMember.project_id == p.id).count()
            items.append(
                {
                    "short_id": p.short_id,
                    "name": p.name,
                    "goal": p.goal,
                    "owner_id": p.owner_id,
                    "members": member_count,
                }
            )
    return {"items": items, "count": len(items)}


@router.post("/projects")
def create_project(
    body: ProjectCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    if user.role not in (Role.LEAD.value, Role.DATA_ADMIN.value, Role.RESOURCE_ADMIN.value):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail=errors.err(errors.AUTH_ROLE_FORBIDDEN, "仅负责人/管理员可创建项目"),
        )
    from aiida.orm import Group

    sid = register("PRJ", db, project_id=None)
    project = Project(short_id=sid, name=body.name, goal=body.goal, owner_id=user.id)
    db.add(project)
    db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=user.id, role_in_project="lead"))
    # 更新短编号索引的 project_id
    db.flush()

    group = Group(label=f"prj-{sid}")
    group.store()
    group.base.extras.set("workbench", {"kind": "project", "project_id": project.id})
    project.aiida_group_label = group.label
    db.commit()

    write_audit(db, user, "project.create", "project", sid, after={"name": body.name})
    return {"short_id": sid, "name": project.name, "aiida_group": group.label}


@router.get("/projects/{short_id}")
def project_dashboard(
    short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    project = _load_project(db, short_id)
    if not user_can_access_project(db, user, project.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=errors.err(errors.AUTH_FORBIDDEN, "无权访问该项目"))

    # 以"批次/运行"而非裸 ProcessNode 呈现：聚合项目 Group 内的 ProcessNode
    from aiida.orm import ProcessNode

    group = _project_group(project)
    status_counts: dict[str, int] = {}
    judgement_board: dict[str, int] = {}
    runs: list[dict] = []
    if group is not None:
        for node in group.nodes:
            if isinstance(node, ProcessNode):
                rs = run_status_of(node)
                status_counts[rs] = status_counts.get(rs, 0) + 1
                j = get_judgement(node)
                judgement_board[j] = judgement_board.get(j, 0) + 1
                runs.append(
                    {
                        "short_id": short_id_of(db, node),
                        "name": node.label or node.process_type or "运行",
                        "status": rs,
                        "judgement": j,
                        "pk": node.pk,
                    }
                )

    members = [
        {"user_id": m.user_id, "role": m.role_in_project}
        for m in db.query(ProjectMember).filter(ProjectMember.project_id == project.id).all()
    ]
    activity = (
        db.query(AuditLog)
        .filter(AuditLog.target_id == project.short_id)
        .order_by(AuditLog.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "short_id": project.short_id,
        "name": project.name,
        "goal": project.goal,
        "status_counts": status_counts,
        "judgement_board": judgement_board,
        "runs": runs,
        "members": members,
        "activity": [
            {"action": a.action, "actor": a.actor_username, "at": a.created_at.isoformat(), "reason": a.reason}
            for a in activity
        ],
    }
