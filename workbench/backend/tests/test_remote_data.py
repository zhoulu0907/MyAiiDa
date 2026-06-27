"""远程数据生命周期路由测试。PRD STEP2 §10。"""

from __future__ import annotations


def test_check_non_remote_node(admin_client, db_session, make_structure, register_dat):
    """非远程节点 check：accessible 为 null。"""
    node = make_structure(label="Si-check")
    short_id = register_dat(db_session, node)

    resp = admin_client.post(f"/api/workbench/remote-data/{short_id}/check")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["accessible"] is None
    assert body["reason"] == "非远程数据节点"
    assert "checked_at" in body


def test_retrieve_returns_operation_id(admin_client, db_session, make_structure, register_dat):
    """retrieve 降级登记：返回 operation_id（任意数据资产即可）。"""
    node = make_structure(label="Si-retrieve")
    short_id = register_dat(db_session, node)

    resp = admin_client.post(f"/api/workbench/remote-data/{short_id}/retrieve")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["kind"] == "retrieve"
    assert body["target"] == short_id
    assert body["operation_id"].startswith("retrieve-")
    assert "降级" in body["message"]


def test_clean_role_restriction(researcher_client, admin_client, db_session, make_structure, register_dat):
    """clean 仅 data_admin：researcher 403，admin 200。"""
    node = make_structure(label="Si-clean")
    short_id = register_dat(db_session, node)

    denied = researcher_client.post(f"/api/workbench/remote-data/{short_id}/clean")
    assert denied.status_code == 403, denied.text

    ok = admin_client.post(f"/api/workbench/remote-data/{short_id}/clean")
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["kind"] == "clean"
    assert "清理" in body["impact"]


def test_check_remote_node(admin_client, db_session, register_dat):
    """RemoteData 节点 check：尝试触达 computer（无真实 transport → accessible False）。"""
    from aiida import orm

    try:
        computer = orm.Computer(
            label="t-remote",
            hostname="localhost",
            transport_type="core.local",
            scheduler_type="core.direct",
            workdir="/tmp/aiida-workbench",
        ).store()
    except Exception:  # noqa: BLE001  本地 computer 配置失败则跳过
        import pytest

        pytest.skip("无法配置 core.local computer，跳过远程节点检查用例")

    remote = orm.RemoteData(computer=computer, remote_path="/tmp")
    remote.label = "remote-test"
    remote.store()
    short_id = register_dat(db_session, remote)

    resp = admin_client.post(f"/api/workbench/remote-data/{short_id}/check")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # 可访问性是 bool（无远程真实 transport 时通常 False，但本地目录若存在也可能 True）
    assert body["accessible"] is None or isinstance(body["accessible"], bool)
    assert body["accessible"] is not None  # RemoteData 不会返回 null
    assert "checked_at" in body
