"""TC-GAP-P1-006：批量运行控制。

calcfunction 同步运行多为已终结；批量 kill 全部已结束的 run → 全 skipped("进程已结束")。
"""

from __future__ import annotations


def _setup(lead_client, make_structure, register_dat, db_session):
    """建项目 + 一个结构资产，返回 (project_short_id, structure_dat)。"""
    proj = lead_client.post("/api/workbench/projects", json={"name": "P", "goal": ""}).json()
    structure = make_structure("Si-seed")
    sid = register_dat(db_session, structure)
    return proj["short_id"], sid


def test_bulk_kill_all_terminated(lead_client, make_structure, register_dat, db_session):
    """3 个 relax run（calcfunction 同步执行，提交即终态）批量 kill → 全 skipped。"""
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    submit = lead_client.post(
        "/api/workbench/experiments",
        json={
            "template_id": "relax",
            "project_short_id": proj,
            "data_inputs": {"structure": sid},
            "parameters": {"scale": [0.95, 1.0, 1.05]},  # 笛卡尔积 → 3 个 run
        },
    )
    assert submit.status_code == 200
    run_short_ids = [r["short_id"] for r in submit.json()["runs"]]
    assert len(run_short_ids) == 3

    resp = lead_client.post(
        "/api/workbench/runs/bulk-control",
        json={"run_short_ids": run_short_ids, "action": "kill"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"] == {"killed": 0, "skipped": 3}
    assert len(body["results"]) == 3
    for item in body["results"]:
        assert item["status"] == "skipped"
        assert item["reason"] == "进程已结束"


def test_bulk_kill_unauthorized_skipped(lead_client, researcher_client, make_structure, register_dat, db_session):
    """researcher 不属于项目 → 批量内该条 skipped("无权限")，不致整批 400。"""
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    submit = lead_client.post(
        "/api/workbench/experiments",
        json={"template_id": "relax", "project_short_id": proj, "data_inputs": {"structure": sid}, "parameters": {}},
    )
    run_short_id = submit.json()["runs"][0]["short_id"]

    resp = researcher_client.post(
        "/api/workbench/runs/bulk-control",
        json={"run_short_ids": [run_short_id], "action": "kill"},
    )
    assert resp.status_code == 200  # 批量不整体 400
    body = resp.json()
    assert body["summary"] == {"killed": 0, "skipped": 1}
    assert body["results"][0]["status"] == "skipped"
    assert body["results"][0]["reason"] == "无权限"
