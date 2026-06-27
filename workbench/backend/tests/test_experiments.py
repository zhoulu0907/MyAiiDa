"""TC-TPL-01..03 / TC-EXP-01..08 / TC-BAT-01..08：实验生命周期。"""

from __future__ import annotations

from aiida import orm


def _setup(lead_client, make_structure, register_dat, db_session):
    """建项目 + 一个结构资产，返回 (project_short_id, structure_dat)。"""
    proj = lead_client.post("/api/workbench/projects", json={"name": "P", "goal": ""}).json()
    structure = make_structure("Si-seed")
    sid = register_dat(db_session, structure)
    return proj["short_id"], sid


def test_list_templates(lead_client):
    resp = lead_client.get("/api/workbench/templates")
    assert resp.status_code == 200
    ids = [t["id"] for t in resp.json()["items"]]
    assert "relax" in ids and "bands" in ids


def test_form_schema(lead_client):
    resp = lead_client.get("/api/workbench/templates/relax/form-schema")
    assert resp.status_code == 200
    fields = {f["name"]: f for f in resp.json()["fields"]}
    assert fields["structure"]["required"] is True
    assert fields["structure"]["widget"] == "data-asset"
    assert resp.json()["version"]  # 模板版本固定


def test_preflight_matrix(lead_client, make_structure, register_dat, db_session):
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    resp = lead_client.post(
        "/api/workbench/experiments/preflight",
        json={
            "template_id": "relax",
            "project_short_id": proj,
            "data_inputs": {"structure": sid},
            "parameters": {"scale": [0.95, 1.0, 1.05]},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["pass"] is True
    assert body["estimated_runs"] == 3
    assert len(body["matrix"]) == 3


def test_submit_relax_single(lead_client, make_structure, register_dat, db_session):
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    resp = lead_client.post(
        "/api/workbench/experiments",
        json={
            "template_id": "relax",
            "project_short_id": proj,
            "data_inputs": {"structure": sid},
            "parameters": {"scale": 1.0},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["batch_short_id"].startswith("EXP-")
    assert body["count"] == 1
    assert body["runs"][0]["exit_status"] == 0  # 成功


def _submit_relax_and_get_output(lead_client, proj, sid, db_session, register_dat):
    resp = lead_client.post(
        "/api/workbench/experiments",
        json={"template_id": "relax", "project_short_id": proj, "data_inputs": {"structure": sid}, "parameters": {}},
    )
    run_pk = resp.json()["runs"][0]["pk"]
    relaxed = orm.load_node(run_pk).outputs["relaxed_structure"]
    return register_dat(db_session, relaxed)


def test_submit_bands_failure_then_diagnosis(lead_client, make_structure, register_dat, db_session):
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    relaxed_sid = _submit_relax_and_get_output(lead_client, proj, sid, db_session, register_dat)

    resp = lead_client.post(
        "/api/workbench/experiments",
        json={
            "template_id": "bands",
            "project_short_id": proj,
            "data_inputs": {"relaxed_structure": relaxed_sid},
            "parameters": {"fail": True},
        },
    )
    run = resp.json()["runs"][0]
    assert run["exit_status"] != 0  # 失败

    detail = lead_client.get(f"/api/workbench/runs/{run['short_id']}").json()
    assert detail["is_failed"] is True
    assert detail["diagnosis"] is not None
    assert detail["diagnosis"]["reason"]  # 面向人的原因
    assert detail["outputs"] == [] or detail["outputs"] == []  # 无输出


def test_batch_summary_and_runs(lead_client, make_structure, register_dat, db_session):
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    submit = lead_client.post(
        "/api/workbench/experiments",
        json={
            "template_id": "relax",
            "project_short_id": proj,
            "data_inputs": {"structure": sid},
            "parameters": {"scale": [0.95, 1.0, 1.05]},
        },
    )
    exp = submit.json()["batch_short_id"]

    summary = lead_client.get(f"/api/workbench/batches/{exp}").json()
    assert summary["batch_short_id"] == exp
    assert sum(summary["status_counts"].values()) == 3

    runs = lead_client.get(f"/api/workbench/batches/{exp}/runs").json()
    assert runs["count"] == 3


def test_clone_run(lead_client, make_structure, register_dat, db_session):
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    submit = lead_client.post(
        "/api/workbench/experiments",
        json={"template_id": "relax", "project_short_id": proj, "data_inputs": {"structure": sid}, "parameters": {}},
    )
    original = submit.json()["runs"][0]["short_id"]
    clone = lead_client.post(f"/api/workbench/runs/{original}/clone", json={"parameter_overrides": {"scale": 0.9}})
    assert clone.status_code == 200
    body = clone.json()
    assert body["cloned_from"] == original
    assert body["short_id"] != original


def test_submit_idempotent(lead_client, make_structure, register_dat, db_session):
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    payload = {"template_id": "relax", "project_short_id": proj, "data_inputs": {"structure": sid}, "parameters": {}}
    headers = {"Idempotency-Key": "key-1"}
    r1 = lead_client.post("/api/workbench/experiments", json=payload, headers=headers)
    r2 = lead_client.post("/api/workbench/experiments", json=payload, headers=headers)
    assert r1.json()["batch_short_id"] == r2.json()["batch_short_id"]  # 同 key 复用
