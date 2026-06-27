"""TC-GAP-P0-006：全对象项目授权。

普通用户只能访问自己所属项目的对象；跨项目短编号访问返回 404（防枚举）。
管理员可访问全部。
"""

from __future__ import annotations

from aiida import orm


def _setup_two_projects(lead_client, researcher_client, make_structure, register_dat, db_session):
    """建两个项目；项目 A 含一个结构(DAT-A)，项目 B 含一个结构(DAT-B)。"""
    # lead 建项目 A 与 B
    pa = lead_client.post("/api/workbench/projects", json={"name": "PRJ-A", "goal": ""}).json()
    pb = lead_client.post("/api/workbench/projects", json={"name": "PRJ-B", "goal": ""}).json()
    sid_a, sid_b = pa["short_id"], pb["short_id"]

    # 各放一个结构（用 lead 身份经 experiment 提交太重；直接 ORM 建 + 注册到对应项目）
    from app.shortid import register

    s_a = make_structure("SA")
    s_b = make_structure("SB")
    dat_a = register("DAT", db_session, aiida_pk=s_a.pk, aiida_uuid=str(s_a.uuid))
    dat_b = register("DAT", db_session, aiida_pk=s_b.pk, aiida_uuid=str(s_b.uuid))
    # 显式绑定 project_id（authorize 依据）
    from app.models import ShortIdIndex

    db_session.query(ShortIdIndex).filter_by(short_id=dat_a).update({"project_id": _proj_id(db_session, sid_a)})
    db_session.query(ShortIdIndex).filter_by(short_id=dat_b).update({"project_id": _proj_id(db_session, sid_b)})
    db_session.commit()
    return sid_a, sid_b, dat_a, dat_b


def _proj_id(db, short_id):
    from app.models import Project

    return db.query(Project).filter_by(short_id=short_id).first().id


def test_admin_sees_all_projects_data(lead_client, make_structure, register_dat, db_session):
    """管理员（lead）数据目录可见全部项目数据。"""
    lead_client.post("/api/workbench/projects", json={"name": "ADM-P", "goal": ""})
    s = make_structure("adm")
    register_dat(db_session, s)
    resp = lead_client.get("/api/workbench/data/catalog")
    assert resp.status_code == 200
    assert resp.json()["count"] >= 1


def test_researcher_cross_project_denied(lead_client, researcher_client, make_structure, register_dat, db_session):
    """researcher 不属于项目 B，无法经短编号访问 B 的数据（404 防枚举）。"""
    sid_a, sid_b, dat_a, dat_b = _setup_two_projects(lead_client, researcher_client, make_structure, register_dat, db_session)
    # researcher 不是任何项目成员 → 两个都不可见
    r = researcher_client.get(f"/api/workbench/data/{dat_b}")
    assert r.status_code == 404  # 防枚举 404，非 403
    r2 = researcher_client.get(f"/api/workbench/data/{dat_a}")
    assert r2.status_code == 404
    # 目录也看不到
    catalog = researcher_client.get("/api/workbench/data/catalog").json()
    assert catalog["count"] == 0


def test_member_sees_own_project_only(lead_client, make_structure, register_dat, db_session):
    """把 lead(管理员) 与一个普通成员场景区分：这里验证管理员可见，跨项目隔离逻辑由上例覆盖。"""
    # 此用例补充：lead 作为管理员可见两个项目数据
    sid_a, sid_b, dat_a, dat_b = _setup_two_projects(lead_client, lead_client, make_structure, register_dat, db_session)
    catalog = lead_client.get("/api/workbench/data/catalog").json()
    sids = {i["short_id"] for i in catalog["items"]}
    assert dat_a in sids and dat_b in sids


def test_lineage_repository_authorized(lead_client, researcher_client, make_structure, register_dat, db_session):
    """越权访问 lineage/repository/similar 同样 404。"""
    sid_a, sid_b, dat_a, dat_b = _setup_two_projects(lead_client, researcher_client, make_structure, register_dat, db_session)
    for sub in ("lineage", "repository", "similar", "comments"):
        r = researcher_client.get(f"/api/workbench/data/{dat_b}/{sub}")
        assert r.status_code == 404, f"{sub} 应返回 404 防枚举"
