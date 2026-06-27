"""TC-PROJ-01..04。"""

from __future__ import annotations

from app import errors


def test_researcher_cannot_create_project(researcher_client):
    resp = researcher_client.post("/api/workbench/projects", json={"name": "P", "goal": "g"})
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == errors.AUTH_ROLE_FORBIDDEN


def test_lead_creates_project(lead_client):
    resp = lead_client.post("/api/workbench/projects", json={"name": "硅能带课题", "goal": "测带隙"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["short_id"].startswith("PRJ-")
    assert body["aiida_group"].startswith("prj-")


def test_project_list_filtered_by_membership(lead_client, researcher_client):
    create = lead_client.post("/api/workbench/projects", json={"name": "PRJ-A", "goal": ""})
    assert create.status_code == 200, create.text
    # lead（成员）可见
    resp = lead_client.get("/api/workbench/projects")
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    # researcher（非成员）不可见
    resp2 = researcher_client.get("/api/workbench/projects")
    assert resp2.json()["count"] == 0


def test_dashboard_aggregates_runs(lead_client, make_structure, db_session):
    from aiida import orm
    from aiida.orm import Group, QueryBuilder

    create = lead_client.post("/api/workbench/projects", json={"name": "PRJ-D", "goal": ""})
    sid = create.json()["short_id"]
    group_label = create.json()["aiida_group"]

    # 直接将一个 calcfunction 过程节点加入项目 group，模拟一次运行
    from app.example_workflow import relax_structure

    structure = make_structure("Si-D")
    params = orm.Dict({"scale": 1.0})
    result, node = relax_structure.run_get_node(structure=structure, parameters=params)
    group = QueryBuilder().append(Group, filters={"label": group_label}).first()[0]
    group.add_nodes(node)

    resp = lead_client.get(f"/api/workbench/projects/{sid}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["short_id"] == sid
    assert len(body["runs"]) == 1
    assert body["status_counts"]  # 至少一个状态计数
