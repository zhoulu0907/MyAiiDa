"""TC-GAP-P0-007：下载令牌（不暴露路径 + 绑定权限 + 过期）。"""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone


def _seed_singlefile(db_session):
    from aiida import orm
    from app.shortid import register

    sf = orm.SinglefileData(file=io.BytesIO(b"hello-content"))
    sf.label = "dl-file"
    sf.store()
    sid = register("DAT", db_session, aiida_pk=sf.pk, aiida_uuid=str(sf.uuid))
    return sf, sid


def _sf_name(sf) -> str:
    """SinglefileData 仓内文件名（repository key）。"""
    return sf.base.attributes.get("filename") or "file"


def test_download_response_no_server_path(lead_client, db_session):
    """TC-GAP-P0-007-01：创建令牌响应只含 download_id/expires_in，无服务器路径。"""
    sf, sid = _seed_singlefile(db_session)
    key = _sf_name(sf)
    r = lead_client.post(f"/api/workbench/data/{sid}/downloads", json={"file_key": key})
    assert r.status_code == 200
    body = r.json()
    assert "download_id" in body and "expires_in" in body
    assert "/tmp" not in r.text and "/Users" not in r.text  # 不暴露路径


def test_download_token_bound_to_user(lead_client, researcher_client, db_session):
    """TC-GAP-P0-007-02：他人令牌不可用，本人可下载真实字节。"""
    sf, sid = _seed_singlefile(db_session)
    key = _sf_name(sf)
    r = lead_client.post(f"/api/workbench/data/{sid}/downloads", json={"file_key": key})
    token = r.json()["download_id"]

    # 本人可下载
    me = lead_client.get(f"/api/workbench/downloads/{token}")
    assert me.status_code == 200
    assert me.content == b"hello-content"

    # 他人用该令牌 → 防枚举 404（不泄露）
    other = researcher_client.get(f"/api/workbench/downloads/{token}")
    assert other.status_code == 404


def test_download_expired(db_session, lead_client):
    """过期令牌返回 410。"""
    sf, sid = _seed_singlefile(db_session)
    key = _sf_name(sf)
    r = lead_client.post(f"/api/workbench/data/{sid}/downloads", json={"file_key": key})
    token = r.json()["download_id"]
    # 把令牌过期时间改为过去
    from app.routers.downloads import _TOKENS

    _TOKENS[token]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    resp = lead_client.get(f"/api/workbench/downloads/{token}")
    assert resp.status_code == 410