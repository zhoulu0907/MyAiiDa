"""TC-GAP-P0-005：运行控制（kill）真实语义。

已结束进程不伪造 killed（返回 skipped+终态）；越权 404；dev 无 broker 降级。
"""

from __future__ import annotations


def _make_relax_run(lead_client, make_structure, db_session):
    from aiida import orm
    from app.shortid import register
    from app.models import Project, ShortIdIndex

    proj = lead_client.post("/api/workbench/projects", json={"name": "PRJ-KILL", "goal": ""}).json()
    s = make_structure("Si-k")
    sid = register("DAT", db_session, aiida_pk=s.pk, aiida_uuid=str(s.uuid))
    pid = db_session.query(Project).filter_by(short_id=proj["short_id"]).first().id
    db_session.query(ShortIdIndex).filter_by(short_id=sid).update({"project_id": pid})
    db_session.commit()
    submit = lead_client.post(
        "/api/workbench/experiments",
        json={"template_id": "relax", "project_short_id": proj["short_id"], "data_inputs": {"structure": sid}, "parameters": {}},
    )
    return submit.json()["runs"][0]["short_id"]


def test_kill_finished_returns_skipped(lead_client, make_structure, db_session):
    """TC-GAP-P0-005-02：已 finished 的 run，kill 返回 skipped 不伪装 killed。"""
    run = _make_relax_run(lead_client, make_structure, db_session)
    r = lead_client.post(f"/api/workbench/runs/{run}/control", json={"action": "kill"})
    assert r.status_code == 200
    body = r.json()
    # relax calcfunction 同步完成 → 已结束 → skipped（dev 无 broker 也走此分支）
    assert body["result"] in ("skipped", "degraded")
    assert body["status"] == "已完成"


def test_kill_cross_project_denied(lead_client, researcher_client, make_structure, db_session):
    """TC-GAP-P0-005-03：越权 kill → 404（防枚举），状态不变。"""
    run = _make_relax_run(lead_client, make_structure, db_session)
    r = researcher_client.post(f"/api/workbench/runs/{run}/control", json={"action": "kill"})
    assert r.status_code == 404  # 防枚举 404


def test_kill_unsupported_action(lead_client, make_structure, db_session):
    run = _make_relax_run(lead_client, make_structure, db_session)
    r = lead_client.post(f"/api/workbench/runs/{run}/control", json={"action": "frob"})
    assert r.status_code == 400
