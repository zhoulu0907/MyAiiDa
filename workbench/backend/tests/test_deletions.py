"""TC-DEL-01..04：删除预演 + 执行。"""

from __future__ import annotations


def test_deletions_plan_and_execute(lead_client, make_structure, register_dat, db_session):
    # Given：一个已注册的结构资产
    struct = make_structure("del-target")
    sid = register_dat(db_session, struct)

    # When：负责人 plan 删除
    plan = lead_client.post("/api/workbench/deletions/plan", json={"short_ids": [sid]})
    # Then：返回 direct 清单 + token
    assert plan.status_code == 200
    body = plan.json()
    assert any(d["short_id"] == sid for d in body["direct"])
    assert body["token"]

    # When：用 token 执行删除
    execute = lead_client.post("/api/workbench/deletions/execute", json={"token": body["token"]})
    # Then：成功删除至少 1 个对象
    assert execute.status_code == 200
    assert execute.json()["deleted"] >= 1


def test_deletions_researcher_forbidden(researcher_client, make_structure, register_dat, db_session):
    # Given：一个结构资产
    struct = make_structure("del-forbidden")
    sid = register_dat(db_session, struct)

    # When：普通成员尝试 plan
    resp = researcher_client.post("/api/workbench/deletions/plan", json={"short_ids": [sid]})
    # Then：403 角色权限不足
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "AUTH_ROLE_FORBIDDEN"


def test_deletions_empty_selection_rejected(lead_client):
    # When：plan 不选任何对象
    resp = lead_client.post("/api/workbench/deletions/plan", json={"short_ids": []})
    # Then：400
    assert resp.status_code == 400


def test_deletions_execute_invalid_token(lead_client):
    # When：用不存在的 token 执行
    resp = lead_client.post("/api/workbench/deletions/execute", json={"token": "no-such-token"})
    # Then：400 stale token
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "DELETE_STALE_TOKEN"
