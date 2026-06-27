"""GAP-P0-004：设计器 Code/Computer 选择 + 预检验证（dev 环境）。

- TC-P0-004-01：未选 Code（dev）→ CODE_SELECTED=skip，can_submit=true（不阻断）。
- TC-P0-004-02：GET /codes/compatible → 200 + items 字段（dev 为空）。
- TC-P0-004-03：GET /computers/compatible → 200 + items 字段（dev 为空）。
"""

from __future__ import annotations


def _setup(lead_client, make_structure, register_dat, db_session):
    """建项目 + 一个结构资产，返回 (project_short_id, structure_dat)。"""
    proj = lead_client.post("/api/workbench/projects", json={"name": "P", "goal": ""}).json()
    structure = make_structure("Si-seed")
    sid = register_dat(db_session, structure)
    return proj["short_id"], sid


def test_preflight_no_code_dev_skip(lead_client, make_structure, register_dat, db_session):
    """TC-P0-004-01：dev 无真实 Code/Computer，未选时 preflight 标 skip 且不阻断。"""
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    resp = lead_client.post(
        "/api/workbench/experiments/preflight",
        json={
            "template_id": "relax",
            "project_short_id": proj,
            "data_inputs": {"structure": sid},
            "parameters": {},
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # dev 不阻断：可提交
    assert body["can_submit"] is True
    assert body["pass"] is True
    # checks 结构完整
    checks = {c["code"]: c for c in body["checks"]}
    for c in body["checks"]:
        assert set(c.keys()) == {"code", "status", "message"}
    # 未选 Code/Computer 且 dev 无资源 → skip
    assert checks["CODE_SELECTED"]["status"] == "skip"
    assert "dev" in checks["CODE_SELECTED"]["message"]
    assert checks["COMPUTER_SELECTED"]["status"] == "skip"
    assert checks["CODE_COMPATIBLE"]["status"] == "skip"
    assert checks["COMPUTER_AVAILABLE"]["status"] == "skip"
    # 保留原字段
    assert body["estimated_runs"] == 1
    assert body["template_id"] == "relax"


def test_compatible_codes_endpoint(lead_client):
    """TC-P0-004-02：/codes/compatible 返回 200 + items（dev 无 Code → 空）。"""
    resp = lead_client.get("/api/workbench/codes/compatible", params={"template_id": "relax"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "items" in body
    assert isinstance(body["items"], list)
    assert body["count"] == len(body["items"])
    assert body["count"] == 0  # dev 无 Code
    assert body["template_id"] == "relax"


def test_compatible_computers_endpoint(lead_client):
    """TC-P0-004-03：/computers/compatible 返回 200 + items（dev 无 Computer → 空）。"""
    resp = lead_client.get("/api/workbench/computers/compatible", params={"code_id": "some-code"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "items" in body
    assert isinstance(body["items"], list)
    assert body["count"] == len(body["items"])
    assert body["count"] == 0  # dev 无 Computer
    assert body["code_id"] == "some-code"
