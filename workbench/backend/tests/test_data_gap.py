"""TC-GAP-P0-008/009/010：文件页、provenance 图、相似项。"""

from __future__ import annotations


def test_repository_file_tree_no_path(lead_client, make_structure, register_dat, db_session):
    """TC-GAP-P0-008-01：文件页返回虚拟树（含 hash/mime），不暴露服务器路径。"""
    import io
    from aiida import orm

    sf = orm.SinglefileData(file=io.BytesIO(b"hello-content"))
    sf.label = "with-file"
    sf.store()
    sid = register_dat(db_session, sf)
    resp = lead_client.get(f"/api/workbench/data/{sid}/repository")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] >= 1
    f = body["files"][0]
    assert "hash" in f and f["hash"]  # sha256
    assert "mime" in f
    assert "download" in f  # 令牌引用，非裸路径
    # 不含服务器绝对路径
    assert "/tmp/" not in resp.text and "/Users/" not in resp.text


def test_lineage_link_text(lead_client, make_structure, register_dat, db_session):
    """TC-GAP-P0-009-02：LinkType 文案区分（CREATE→生成 等）。"""
    from aiida import orm
    from app.example_workflow import relax_structure

    s = make_structure("Si-l")
    out, node = relax_structure.run_get_node(structure=s, parameters=orm.Dict({"scale": 1.0}))
    relaxed = node.outputs["relaxed_structure"]
    sid = register_dat(db_session, relaxed)
    resp = lead_client.get(f"/api/workbench/data/{sid}/lineage")
    assert resp.status_code == 200
    body = resp.json()
    # 弛豫结构 incoming 来自 relax 过程的 CREATE 链
    assert body["incoming"]
    texts = {l["link_text"] for l in body["incoming"]}
    assert "生成" in texts or "使用" in texts  # CREATE/INPUT 文案
    assert all("link_text" in l for l in body["incoming"])
    # 可展开参数
    assert "depth" in body and "max_nodes" in body


def test_lineage_direction_filter(lead_client, make_structure, register_dat, db_session):
    """lineage 支持 direction=in 只取来源。"""
    from aiida import orm
    from app.example_workflow import relax_structure

    s = make_structure("Si-d")
    out, node = relax_structure.run_get_node(structure=s, parameters=orm.Dict({}))
    sid = register_dat(db_session, node.outputs["relaxed_structure"])
    r_in = lead_client.get(f"/api/workbench/data/{sid}/lineage?direction=in")
    assert r_in.status_code == 200
    assert r_in.json()["incoming"] != []
    assert r_in.json()["outgoing"] == []


def test_similar_same_hash_and_same_name(lead_client, make_structure, register_dat, db_session):
    """TC-GAP-P0-010-01：相同 hash 与同名不同内容分组。"""
    import io
    from aiida import orm

    a = orm.SinglefileData(file=io.BytesIO(b"identical"))
    a.label = "dup-file"
    a.store()
    b = orm.SinglefileData(file=io.BytesIO(b"identical"))  # 相同内容 → same_hash
    b.label = "dup-file"
    b.store()
    c = orm.SinglefileData(file=io.BytesIO(b"different"))
    c.label = "dup-file"  # 同名不同内容 → same_name
    c.store()
    sid = register_dat(db_session, a)
    resp = lead_client.get(f"/api/workbench/data/{sid}/similar")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["same_hash"]) >= 1  # b
    assert "same_name" in body and "note" in body  # 含说明
