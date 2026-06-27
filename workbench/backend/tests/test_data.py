"""TC-CAT / TC-JUDGE / TC-CMP：数据资产。"""

from __future__ import annotations


def test_catalog_and_detail(researcher_client, make_structure, register_dat, db_session):
    s = make_structure("Si-cat")
    sid = register_dat(db_session, s)
    resp = researcher_client.get("/api/workbench/data/catalog")
    assert resp.status_code == 200
    assert any(i["short_id"] == sid for i in resp.json()["items"])

    detail = researcher_client.get(f"/api/workbench/data/{sid}")
    assert detail.status_code == 200
    assert detail.json()["short_id"] == sid
    assert detail.json()["type"]  # 有类型


def test_quality_and_judgement(researcher_client, make_structure, register_dat, db_session):
    s = make_structure("Si-q")
    sid = register_dat(db_session, s)
    q = researcher_client.put(f"/api/workbench/data/{sid}/quality", json={"status": "可用"})
    assert q.status_code == 200
    assert q.json()["quality"] == "可用"
    j = researcher_client.put(f"/api/workbench/data/{sid}/judgement", json={"status": "可用"})
    assert j.json()["judgement"] == "可用"


def test_compare_compatible(researcher_client, make_structure, register_dat, db_session):
    s1 = make_structure("A")
    s2 = make_structure("B")
    sid1 = register_dat(db_session, s1)
    sid2 = register_dat(db_session, s2)
    resp = researcher_client.post("/api/workbench/data/compare", json={"short_ids": [sid1, sid2]})
    assert resp.status_code == 200
    assert resp.json()["compatible"] is True
    assert len(resp.json()["items"]) == 2


def test_lineage_after_run(lead_client, make_structure, register_dat, db_session):
    from aiida import orm

    proj = lead_client.post("/api/workbench/projects", json={"name": "P", "goal": ""}).json()
    s = make_structure("Si-l")
    sid = register_dat(db_session, s)
    submit = lead_client.post(
        "/api/workbench/experiments",
        json={"template_id": "relax", "project_short_id": proj["short_id"], "data_inputs": {"structure": sid}, "parameters": {}},
    )
    run_pk = submit.json()["runs"][0]["pk"]
    relaxed = orm.load_node(run_pk).outputs["relaxed_structure"]
    relaxed_sid = register_dat(db_session, relaxed)

    resp = lead_client.get(f"/api/workbench/data/{relaxed_sid}/lineage")
    assert resp.status_code == 200
    # 弛豫结构有 incoming（来自 relax 过程）
    assert resp.json()["incoming"]
