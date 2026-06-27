"""TC-GAP-P1-010：复现环境体检与严格/迁移复现。"""

from __future__ import annotations


def _make_relax_run(lead_client, make_structure, db_session):
    """造一个 relax run，返回 (run_short_id, structure_short_id)。"""
    from aiida import orm
    from app.shortid import register

    proj = lead_client.post("/api/workbench/projects", json={"name": "PRJ-REP", "goal": ""}).json()
    s = make_structure("Si-rep")
    sid = register("DAT", db_session, aiida_pk=s.pk, aiida_uuid=str(s.uuid))
    from app.models import Project, ShortIdIndex

    pid = db_session.query(Project).filter_by(short_id=proj["short_id"]).first().id
    db_session.query(ShortIdIndex).filter_by(short_id=sid).update({"project_id": pid})
    db_session.commit()

    submit = lead_client.post(
        "/api/workbench/experiments",
        json={"template_id": "relax", "project_short_id": proj["short_id"], "data_inputs": {"structure": sid}, "parameters": {}},
    )
    return submit.json()["runs"][0]["short_id"]


def test_reproduce_preflight_strict(lead_client, make_structure, db_session):
    run = _make_relax_run(lead_client, make_structure, db_session)
    r = lead_client.post(f"/api/workbench/runs/{run}/reproduce/preflight")
    assert r.status_code == 200
    body = r.json()
    assert body["can_reproduce"] is True
    assert body["mode_options"] == ["strict", "migrate"]
    codes = {c["code"] for c in body["checks"]}
    assert {"INPUT_ACCESS", "PLUGIN", "CODE", "COMPUTER"} <= codes


def test_reproduce_strict(lead_client, make_structure, db_session):
    run = _make_relax_run(lead_client, make_structure, db_session)
    r = lead_client.post(f"/api/workbench/runs/{run}/reproduce", json={"mode": "strict"})
    assert r.status_code == 200
    body = r.json()
    assert body["reproduced_from"] == run
    assert body["mode"] == "strict"
    assert body["exit_status"] == 0
    # extras 记录复现来源
    from aiida import orm

    new_node = orm.load_node(_pk_by_short(db_session, body["short_id"]))
    lab = new_node.extras.get("lab", {})
    assert lab.get("reproduce", {}).get("from") == run


def test_reproduce_migrate_records_differences(lead_client, make_structure, db_session):
    run = _make_relax_run(lead_client, make_structure, db_session)
    r = lead_client.post(f"/api/workbench/runs/{run}/reproduce", json={"mode": "migrate", "parameter_overrides": {"scale": 0.99}})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "migrate"
    from aiida import orm

    new_node = orm.load_node(_pk_by_short(db_session, body["short_id"]))
    assert new_node.extras.get("lab", {}).get("reproduce", {}).get("mode") == "migrate"


def test_reproduce_cross_project_denied(lead_client, researcher_client, make_structure, db_session):
    run = _make_relax_run(lead_client, make_structure, db_session)
    r = researcher_client.post(f"/api/workbench/runs/{run}/reproduce/preflight")
    assert r.status_code == 404  # 越权防枚举


def _pk_by_short(db, short_id):
    from app.models import ShortIdIndex

    return db.query(ShortIdIndex).filter_by(short_id=short_id).first().aiida_pk