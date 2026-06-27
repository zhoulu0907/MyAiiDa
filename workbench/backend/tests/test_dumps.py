"""TC-DMP-01..02：dump 导出（process / group）。"""

from __future__ import annotations


def test_process_dump_plan_and_execute(lead_client, make_structure, register_dat, db_session):
    # Given：一个结构资产（作为 process dump 的目标）
    struct = make_structure("dump-proc")
    sid = register_dat(db_session, struct)

    # When：plan process dump
    plan = lead_client.post("/api/workbench/dumps/plan", json={"short_id": sid, "kind": "process"})
    # Then：返回 kind/count
    assert plan.status_code == 200
    assert plan.json()["kind"] == "process"
    assert plan.json()["count"] >= 1

    # When：执行 dump
    execute = lead_client.post("/api/workbench/dumps/execute", json={"short_id": sid, "kind": "process"})
    # Then：返回 path + note
    assert execute.status_code == 200
    body = execute.json()
    assert body["path"]
    assert body["note"]


def test_group_dump(lead_client, make_structure, register_dat, db_session):
    # Given：一个含成员的数据集（group）
    struct = make_structure("dump-grp")
    member_sid = register_dat(db_session, struct)
    create = lead_client.post(
        "/api/workbench/datasets", json={"name": "DS-dump", "member_short_ids": [member_sid]}
    )
    assert create.status_code == 200
    ds_sid = create.json()["short_id"]

    # When：plan group dump
    plan = lead_client.post("/api/workbench/dumps/plan", json={"short_id": ds_sid, "kind": "group"})
    # Then：成员数 = 1
    assert plan.status_code == 200
    assert plan.json()["count"] == 1

    # When：执行 group dump
    execute = lead_client.post("/api/workbench/dumps/execute", json={"short_id": ds_sid, "kind": "group"})
    # Then：返回 path + count
    assert execute.status_code == 200
    assert execute.json()["count"] == 1
    assert execute.json()["path"]
