"""STEP2 §9：等价计算复用查询（TC-CACHE）。"""

from __future__ import annotations

from aiida import orm


def _setup_and_run_relax(lead_client, make_structure, register_dat, db_session):
    """建项目 + 结构资产，提交一次 relax，返回 (structure_dat, run_short_id, run_pk)。"""
    proj = lead_client.post("/api/workbench/projects", json={"name": "P", "goal": ""}).json()
    structure = make_structure("Si-cache")
    sid = register_dat(db_session, structure)
    resp = lead_client.post(
        "/api/workbench/experiments",
        json={
            "template_id": "relax",
            "project_short_id": proj["short_id"],
            "data_inputs": {"structure": sid},
            "parameters": {"scale": 1.0},
        },
    )
    assert resp.status_code == 200
    run = resp.json()["runs"][0]
    return sid, run["short_id"], run["pk"]


def test_find_equivalent_returns_history_run(lead_client, make_structure, register_dat, db_session):
    sid, run_short, run_pk = _setup_and_run_relax(lead_client, make_structure, register_dat, db_session)

    resp = lead_client.post(
        "/api/workbench/caching/equivalent",
        json={"template_id": "relax", "data_inputs": {"structure": sid}, "parameters": {}},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["has_equivalent"] is True
    assert len(body["candidates"]) >= 1
    run_shorts = [c["run_short_id"] for c in body["candidates"]]
    assert run_short in run_shorts
    cand = next(c for c in body["candidates"] if c["run_short_id"] == run_short)
    assert cand["exit_status"] == 0
    assert cand["cached_from_explain"]
    assert "复用" in body["message"]


def test_invalid_cache_excluded(lead_client, make_structure, register_dat, db_session):
    sid, run_short, run_pk = _setup_and_run_relax(lead_client, make_structure, register_dat, db_session)

    # 标记该 run 为无效缓存
    node = orm.load_node(run_pk)
    node.base.extras.set("lab", {"cache": {"invalid": True}})

    resp = lead_client.post(
        "/api/workbench/caching/equivalent",
        json={"template_id": "relax", "data_inputs": {"structure": sid}, "parameters": {}},
    )
    assert resp.status_code == 200
    body = resp.json()
    run_shorts = [c["run_short_id"] for c in body["candidates"]]
    assert run_short not in run_shorts


def test_no_equivalent_for_unseen_input(lead_client, make_structure, register_dat, db_session):
    lead_client.post("/api/workbench/projects", json={"name": "P", "goal": ""}).json()
    structure = make_structure("Si-fresh")
    sid = register_dat(db_session, structure)

    resp = lead_client.post(
        "/api/workbench/caching/equivalent",
        json={"template_id": "relax", "data_inputs": {"structure": sid}, "parameters": {}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["has_equivalent"] is False
    assert body["candidates"] == []
