"""TC-IMP-01..04：导入与去重。"""

from __future__ import annotations


def _upload(client, content: bytes, name: str = "sample.txt", confirmed: str = "SinglefileData"):
    return client.post(
        "/api/workbench/imports",
        files={"file": (name, content, "application/octet-stream")},
        data={"confirmed_type": confirmed, "source_uri": "test://src", "license": "CC-BY"},
    )


def test_import_singlefile(researcher_client):
    resp = _upload(researcher_client, b"hello-world-data")
    assert resp.status_code == 200
    body = resp.json()
    assert body["short_id"].startswith("DAT-")
    assert body["type"] == "SinglefileData"


def test_import_dedup_same_content(researcher_client, db_session):
    """相同内容应被检测为完全相同并推荐复用。

    注：现有节点在主线程预建（主线程→工作线程的 QueryBuilder 可见性可靠）。
    AiiDA sqlite 共享 session 下，同请求内连续写-读的跨请求可见性受限，
    故此处验证去重逻辑本身。
    """
    import io
    from aiida import orm
    from app.shortid import register

    existing = orm.SinglefileData(file=io.BytesIO(b"identical-content-xyz"))
    existing.label = "sample"
    existing.store()
    existing_sid = register("DAT", db_session, aiida_pk=existing.pk, aiida_uuid=str(existing.uuid))

    r = _upload(researcher_client, b"identical-content-xyz")
    assert r.status_code == 200
    body = r.json()
    assert body["dedup"] == "完全相同"
    assert body["reused_short_id"] == existing_sid  # 推荐复用已有节点
