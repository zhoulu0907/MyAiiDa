"""复现包生成服务（PRD §4.7 / §7.10）。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ExecutionNode, ExperimentRun, Task
from app.models.enums import ActorType, AuditAction
from app.services import audit_service, query_service


def generate(
    db: Session,
    *,
    target_type: str,
    target_id: str,
    include_files: bool = False,
    include_logs: bool = True,
    include_state_summary: bool = True,
    actor_id: str = "system",
    actor_type: str = "user",
) -> dict:
    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generated_by": actor_id,
        "version": "1",
        "target_type": target_type,
        "target_id": target_id,
        "include_files": include_files,
        "include_logs": include_logs,
        "include_state_summary": include_state_summary,
    }
    content: dict = {}
    graph: dict = {"nodes": [], "edges": []}

    if target_type == "task":
        task = db.execute(select(Task).where(Task.task_id == target_id)).scalar_one_or_none()
        content["experiment_meta"] = _serialize_task(task)
        graph = query_service.task_graph(
            db,
            target_id,
            include_artifacts=True,
            include_state=include_state_summary,
            include_logs=include_logs,
        )
    elif target_type == "experiment":
        detail = query_service.experiment_detail(db, target_id)
        content["experiment"] = detail
        if detail and detail.get("node"):
            node = detail["node"]
            content["node"] = node
    elif target_type == "node":
        node = db.execute(
            select(ExecutionNode).where(ExecutionNode.node_id == target_id)
        ).scalar_one_or_none()
        content["node"] = _serialize(node)
        content["upstream"] = query_service.artifact_upstream(db, target_id)

    package = {
        "meta": meta,
        "content": content,
        "graph": graph,
        "note": "大文件仅保存引用，不内联内容" if not include_files else None,
    }

    audit_service.record(
        db,
        actor_id=actor_id,
        actor_type=ActorType(actor_type),
        action=AuditAction.GENERATE_REPRODUCIBILITY_PACKAGE,
        target_type=target_type,
        target_id=target_id,
        detail={"include_files": include_files, "include_state_summary": include_state_summary},
    )
    db.commit()
    return package


def _serialize(obj) -> dict | None:
    if obj is None:
        return None
    import enum

    out: dict = {}
    from sqlalchemy import inspect as sqla_inspect

    for attr in sqla_inspect(obj).mapper.column_attrs:
        v = getattr(obj, attr.key)
        if isinstance(v, enum.Enum):
            v = v.value
        elif isinstance(v, datetime):
            v = v.isoformat()
        out[attr.key] = v
    return out


def _serialize_task(task: Task | None) -> dict | None:
    return _serialize(task)
