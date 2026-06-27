"""TC-GAP-P1-013-01/02/03：受控全局搜索路由。

- 01 受控解析：白名单键解析 + 类型过滤（items 只含 StructureData）。
- 02 非法拒绝：含危险符号 → 400。
- 03 权限过滤：researcher 仅见自己项目数据，不见他人项目（visible_aiida_pks）。
"""

from __future__ import annotations


def test_search_controlled_parse(lead_client, make_structure, register_dat, db_session):
    """TC-01 受控解析：类型:StructureData 本周 → parsed 含 node_type/this_week，items 只含 StructureData。"""
    from aiida import orm

    s = make_structure("Si-search")
    sid_s = register_dat(db_session, s)
    d = orm.Dict({"k": 1})
    d.label = "dict-search"
    d.store()
    sid_d = register_dat(db_session, d)

    resp = lead_client.post("/api/workbench/search", json={"query": "类型:StructureData 本周"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["parsed"]["node_type"] == "StructureData"
    assert body["parsed"]["this_week"] is True
    sids = {i["short_id"] for i in body["items"]}
    assert sid_s in sids
    assert sid_d not in sids
    # 类型过滤生效：结果只含 StructureData
    assert all(i["type"] == "StructureData" for i in body["items"])


def test_search_rejects_injection(lead_client):
    """TC-02 非法拒绝：含危险符号 → 400 受控校验错误。"""
    for poison in ("__import__('os').system('ls')", "eval(1)"):
        r = lead_client.post("/api/workbench/search", json={"query": poison})
        assert r.status_code == 400, f"{poison!r} 应被拒绝: {r.text}"


def test_search_permission_filtered(lead_client, researcher_client, make_structure, register_dat, db_session):
    """TC-03 权限过滤：researcher 见自己项目数据，不见他人项目数据。"""
    from app.models import Project, ProjectMember, ShortIdIndex, User

    # 先连续创建两个项目（HTTP 写），避免与 db_session 的事务交叉导致 SQLite 锁库
    proj_lead = lead_client.post("/api/workbench/projects", json={"name": "PRJ-LEAD-S", "goal": ""}).json()
    proj_res = lead_client.post("/api/workbench/projects", json={"name": "PRJ-RES-S", "goal": ""}).json()
    pid_lead = db_session.query(Project).filter_by(short_id=proj_lead["short_id"]).first().id
    pid_res = db_session.query(Project).filter_by(short_id=proj_res["short_id"]).first().id

    # researcher 加入自己的项目
    res_user = db_session.query(User).filter_by(username="researcher1").first()
    db_session.add(ProjectMember(project_id=pid_res, user_id=res_user.id, role_in_project="member"))

    # 各项目放一个结构并绑定 project_id
    s_lead = make_structure("Si-lead-private")
    sid_lead = register_dat(db_session, s_lead)
    db_session.query(ShortIdIndex).filter_by(short_id=sid_lead).update({"project_id": pid_lead})
    s_res = make_structure("Si-res-own")
    sid_res = register_dat(db_session, s_res)
    db_session.query(ShortIdIndex).filter_by(short_id=sid_res).update({"project_id": pid_res})
    db_session.commit()  # 提交后再发起查询请求，避免事务交叉锁库

    r = researcher_client.post("/api/workbench/search", json={"query": "类型:StructureData"})
    assert r.status_code == 200, r.text
    sids = {i["short_id"] for i in r.json()["items"]}
    assert sid_res in sids  # 自己项目可见
    assert sid_lead not in sids  # 他人项目不可见
