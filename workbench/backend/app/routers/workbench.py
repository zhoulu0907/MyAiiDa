"""工作台首页摘要。PRD-MVP §5.1，TC-MVP-WB-001/003。

指标分离：实验运行中 / 任务运行中 / 失败需处理 / 待判读。
活动文案：audit action → 业务文案。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..aiida_client import ensure_profile
from ..auth import get_current_user
from ..db import get_db
from ..models import AuditLog, Experiment, ResearchTask, User

router = APIRouter(tags=["workbench"])


# audit action → 业务文案（TC-MVP-WB-003 / PRD-MVP §9.2）
_ACTION_TEXT = {
    "experiment.submit": "提交了实验",
    "run.clone": "克隆并重跑了运行",
    "judgement.set": "设置了结果判读",
    "project.create": "创建了项目",
    "dataset.release": "发布了数据集",
    "task.create": "创建了任务",
    "task.node.start": "启动了任务节点",
    "task.node.fail": "任务节点失败",
    "archive.export": "导出了归档包",
    "archive.import": "导入了归档包",
    "run.kill": "终止了运行",
}


@router.get("/workbench/summary")
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()

    # 指标分离（TC-MVP-WB-001）
    running_experiments = db.query(Experiment).filter(Experiment.status == "运行中").count()
    running_tasks = db.query(ResearchTask).filter(ResearchTask.status == "运行中").count()
    failed = db.query(Experiment).filter(Experiment.status == "需关注").count()
    pending_judgement = db.query(Experiment).filter(Experiment.judgement == "待判读").count()

    # 近期活动（业务文案）
    activity_rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(10).all()
    activity = [
        {
            "actor": a.actor_username,
            "business_action": _ACTION_TEXT.get(a.action, "更新了对象"),
            "action_code": a.action,  # 技术详情可见，主文案用 business_action
            "target": a.target_id,
            "at": a.created_at.isoformat(),
        }
        for a in activity_rows
    ]

    return {
        "running_experiments": running_experiments,
        "running_tasks": running_tasks,
        "failed": failed,
        "pending_judgement": pending_judgement,
        # 兼容旧前端字段
        "running": running_experiments,
        "todo": 0,
        "activity": activity,
    }
