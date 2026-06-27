"""TC-ARC-01..02：archive 导出。"""

from __future__ import annotations


def test_archive_plan_and_execute(lead_client, make_structure, register_dat, db_session):
    s1 = make_structure("A")
    s2 = make_structure("B")
    sid1 = register_dat(db_session, s1)
    sid2 = register_dat(db_session, s2)

    plan = lead_client.post("/api/workbench/exports/archive/plan", json={"data_short_ids": [sid1, sid2]})
    assert plan.status_code == 200
    assert plan.json()["test_run"] is True
    assert plan.json()["node_count"] is not None

    execute = lead_client.post("/api/workbench/exports/archive/execute", json={"data_short_ids": [sid1, sid2]})
    assert execute.status_code == 200
    body = execute.json()
    assert body["node_count"] == 2
    assert body["download_id"]  # GAP-P0-007：返回 download_id
    assert body["sha256"]  # GAP-P1-016：真实 SHA-256（非文件大小）
    assert len(body["sha256"]) == 64  # sha256 hex 长度
    assert "/tmp" not in execute.text and "/Users" not in execute.text  # 不暴露服务器路径
