"""TC-GRP-01..03。"""

from __future__ import annotations


def test_create_dataset_with_members(researcher_client, make_structure, register_dat, db_session):
    s1 = make_structure("A")
    s2 = make_structure("B")
    sid1 = register_dat(db_session, s1)
    sid2 = register_dat(db_session, s2)

    resp = researcher_client.post(
        "/api/workbench/datasets",
        json={"name": "DS-1", "purpose": "筛选", "member_short_ids": [sid1, sid2]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["short_id"].startswith("GRP-")
    assert body["members"] == 2


def test_list_datasets(researcher_client, make_structure, register_dat, db_session):
    s = make_structure("C")
    sid = register_dat(db_session, s)
    researcher_client.post("/api/workbench/datasets", json={"name": "DS-list", "member_short_ids": [sid]})
    resp = researcher_client.get("/api/workbench/datasets")
    assert resp.status_code == 200
    assert resp.json()["count"] >= 1


def test_release_snapshot_immutable_versioning(researcher_client, make_structure, register_dat, db_session):
    s = make_structure("D")
    sid = register_dat(db_session, s)
    create = researcher_client.post(
        "/api/workbench/datasets", json={"name": "DS-rel", "member_short_ids": [sid]}
    )
    ds_short = create.json()["short_id"]

    r1 = researcher_client.post(f"/api/workbench/datasets/{ds_short}/releases")
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["version"] == 1
    assert len(b1["member_uuids"]) == 1
    assert b1["member_hashes"]  # hash 清单存在（键=uuid）

    r2 = researcher_client.post(f"/api/workbench/datasets/{ds_short}/releases")
    assert r2.json()["version"] == 2
    # v1 成员清单不变（仅成员不变场景）
    assert b1["member_uuids"] == r2.json()["member_uuids"]
