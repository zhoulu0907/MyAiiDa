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
    assert execute.json()["node_count"] == 2
    assert execute.json()["path"].endswith(".aiida")
