"""任务流程编排端点测试：增删节点/阶段/边 + DAG 防环。"""

from __future__ import annotations


def _make_draft_task(lead_client, db_session):
    from app.shortid import register
    from app.models import Project, ResearchTask

    proj = lead_client.post("/api/workbench/projects", json={"name": "PRJ-DESIGN", "goal": ""}).json()
    pid = db_session.query(Project).filter_by(short_id=proj["short_id"]).first().id
    tsk_short = register("TSK", db_session, project_id=pid)
    db_session.add(ResearchTask(short_id=tsk_short, name="编排任务", project_id=pid, status="草稿", owner_id=1))
    db_session.commit()
    return tsk_short


def test_add_stage_and_node(lead_client, db_session):
    tsk = _make_draft_task(lead_client, db_session)
    # 增阶段
    stg = lead_client.post(f"/api/workbench/research-tasks/{tsk}/stages", json={"name": "阶段1", "order": 1}).json()
    assert stg["short_id"].startswith("STG-")
    # 增节点
    nod = lead_client.post(f"/api/workbench/research-tasks/{tsk}/nodes",
                           json={"stage_short_id": stg["short_id"], "name": "节点A", "node_type": "experiment"}).json()
    assert nod["short_id"].startswith("NOD-")


def test_edge_and_dag_cycle(lead_client, db_session):
    tsk = _make_draft_task(lead_client, db_session)
    s1 = lead_client.post(f"/api/workbench/research-tasks/{tsk}/stages", json={"name": "S1"}).json()
    s2 = lead_client.post(f"/api/workbench/research-tasks/{tsk}/stages", json={"name": "S2"}).json()
    a = lead_client.post(f"/api/workbench/research-tasks/{tsk}/nodes", json={"stage_short_id": s1["short_id"], "name": "A"}).json()
    b = lead_client.post(f"/api/workbench/research-tasks/{tsk}/nodes", json={"stage_short_id": s2["short_id"], "name": "B"}).json()
    # A→B
    r = lead_client.post(f"/api/workbench/research-tasks/{tsk}/edges", json={"source_nod_short_id": a["short_id"], "target_nod_short_id": b["short_id"]})
    assert r.status_code == 200
    # B→A 应形成环 → 400
    r2 = lead_client.post(f"/api/workbench/research-tasks/{tsk}/edges", json={"source_nod_short_id": b["short_id"], "target_nod_short_id": a["short_id"]})
    assert r2.status_code == 400


def test_position_persist(lead_client, db_session):
    tsk = _make_draft_task(lead_client, db_session)
    stg = lead_client.post(f"/api/workbench/research-tasks/{tsk}/stages", json={"name": "S"}).json()
    nod = lead_client.post(f"/api/workbench/research-tasks/{tsk}/nodes", json={"stage_short_id": stg["short_id"], "name": "N"}).json()
    r = lead_client.put(f"/api/workbench/research-tasks/{tsk}/nodes/{nod['short_id']}/position", json={"x": 100.5, "y": 200})
    assert r.status_code == 200
    assert r.json()["position"] == {"x": 100.5, "y": 200}


def test_delete_node(lead_client, db_session):
    tsk = _make_draft_task(lead_client, db_session)
    stg = lead_client.post(f"/api/workbench/research-tasks/{tsk}/stages", json={"name": "S"}).json()
    nod = lead_client.post(f"/api/workbench/research-tasks/{tsk}/nodes", json={"stage_short_id": stg["short_id"], "name": "N"}).json()
    r = lead_client.delete(f"/api/workbench/research-tasks/{tsk}/nodes/{nod['short_id']}")
    assert r.status_code == 200
    assert r.json()["deleted"] == nod["short_id"]


def test_editable_after_start_blocked(lead_client, db_session):
    """启动后结构只读。"""
    from app.shortid import register
    from app.models import Project, ResearchTask

    proj = lead_client.post("/api/workbench/projects", json={"name": "PRJ-LOCK", "goal": ""}).json()
    pid = db_session.query(Project).filter_by(short_id=proj["short_id"]).first().id
    tsk_short = register("TSK", db_session, project_id=pid)
    db_session.add(ResearchTask(short_id=tsk_short, name="已启动任务", project_id=pid, status="运行中", owner_id=1))
    db_session.commit()
    r = lead_client.post(f"/api/workbench/research-tasks/{tsk_short}/stages", json={"name": "S"})
    assert r.status_code == 400  # 只读
