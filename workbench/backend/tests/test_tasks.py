"""TC-TASK-01..02：任务列表 + SSE 事件。"""

from __future__ import annotations

import uuid


def _make_task(db, user_id, kind="export", status="done", progress=100):
    from app.models import TaskRecord

    op_id = f"op-{uuid.uuid4().hex[:8]}"
    db.add(
        TaskRecord(
            operation_id=op_id,
            user_id=user_id,
            kind=kind,
            status=status,
            progress=progress,
        )
    )
    db.commit()
    return op_id


def test_list_tasks(lead_client, db_session):
    # Given：当前 lead 用户有一条任务登记
    from app.models import User

    lead = db_session.query(User).filter(User.username == "lead1").first()
    op_id = _make_task(db_session, lead.id)

    # When：GET /tasks
    resp = lead_client.get("/api/workbench/tasks")
    # Then：返回包含该任务
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] >= 1
    assert any(item["operation_id"] == op_id for item in body["items"])


def test_task_events(lead_client, db_session):
    # Given：一条任务登记
    from app.models import User

    lead = db_session.query(User).filter(User.username == "lead1").first()
    op_id = _make_task(db_session, lead.id, kind="dump", status="running", progress=50)

    # When：订阅 SSE 事件（TestClient 同步拉取 body）
    resp = lead_client.get(f"/api/workbench/tasks/{op_id}/events")
    # Then：200 且 body 含 operation_id
    assert resp.status_code == 200
    assert op_id in resp.text


def test_task_events_not_found(lead_client):
    # When：订阅不存在的任务
    resp = lead_client.get("/api/workbench/tasks/op-does-not-exist/events")
    # Then：404
    assert resp.status_code == 404
