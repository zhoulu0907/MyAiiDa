"""MVP 实验/批次路由测试（TC-MVP-EXPM/EXP/EXPD）。

- TC-EXPM-001：创建独立实验
- TC-EXPM-005：批次不是任务（参数扫描 BAT 聚合 EXP，不创建 ResearchTask）
- TC-EXPD-002：状态判读分离（提交后 status=已完成 但 judgement=待判读）
- TC-EXP-001：列表字段
- 越权：researcher 无项目 → 列表空
"""

from __future__ import annotations

import pytest


@pytest.fixture()
def _project(lead_client):
    """lead 创建项目并返回 short_id。"""
    resp = lead_client.post("/api/workbench/projects", json={"name": "PRJ-EXPM", "goal": "实验路由测试"})
    assert resp.status_code == 200, resp.text
    return resp.json()["short_id"]


def test_expm_001_create_standalone_experiment(lead_client, _project):
    """TC-EXPM-001：创建独立实验，is_standalone=true，task 字段为"独立实验"。"""
    resp = lead_client.post(
        "/api/workbench/mvp/experiments",
        json={
            "name": "独立弛豫实验",
            "project_short_id": _project,
            "template_id": "relax",
            "is_standalone": True,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["short_id"].startswith("EXP-")
    assert body["is_standalone"] is True
    assert body["task"] == "独立实验"
    assert body["template_id"] == "relax"
    assert body["status"] == "草稿"
    assert body["judgement"] == "待判读"
    assert body["stage"] is None
    assert body["node"] is None


def test_expm_get_experiment_detail(lead_client, _project):
    """详情端点返回完整字段。"""
    create = lead_client.post(
        "/api/workbench/mvp/experiments",
        json={"name": "详情实验", "project_short_id": _project, "template_id": "relax"},
    ).json()
    got = lead_client.get(f"/api/workbench/mvp/experiments/{create['short_id']}")
    assert got.status_code == 200, got.text
    detail = got.json()
    assert detail["short_id"] == create["short_id"]
    assert detail["template_id"] == "relax"
    assert "runs" in detail
    assert detail["runs"] == []
    assert detail["owner_id"] is not None


def test_expm_get_experiment_not_found(lead_client):
    """越权/不存在的实验返回 404（防枚举统一错误码）。"""
    resp = lead_client.get("/api/workbench/mvp/experiments/EXP-20990101-999")
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "NOT_FOUND"


def test_expm_005_batch_is_not_task(lead_client, _project):
    """TC-EXPM-005：参数扫描 BAT 聚合 3 个 EXP，但不创建任何 ResearchTask。"""
    exp_ids = []
    for i in range(3):
        r = lead_client.post(
            "/api/workbench/mvp/experiments",
            json={"name": f"扫描-{i}", "project_short_id": _project, "template_id": "relax"},
        )
        assert r.status_code == 200, r.text
        exp_ids.append(r.json()["short_id"])

    resp = lead_client.post(
        "/api/workbench/mvp/experiment-batches",
        json={
            "name": "参数扫描批次",
            "project_short_id": _project,
            "template_id": "relax",
            "experiment_ids": exp_ids,
            "matrix": {"scale": [0.95, 1.0, 1.05]},
        },
    )
    assert resp.status_code == 200, resp.text
    bat = resp.json()
    assert bat["short_id"].startswith("BAT-")
    assert bat["experiment_ids"] == exp_ids
    assert bat["matrix"] == {"scale": [0.95, 1.0, 1.05]}

    # 批次监控：聚合 3 个草稿实验
    monitor = lead_client.get(f"/api/workbench/mvp/experiment-batches/{bat['short_id']}").json()
    assert monitor["status_counts"].get("草稿") == 3
    assert len(monitor["experiments"]) == 3

    # 关键断言：批次不是任务——ResearchTask 表无任何行
    from app.db import get_session_factory
    from app.models import ResearchTask

    db = get_session_factory()()
    try:
        assert db.query(ResearchTask).count() == 0
    finally:
        db.close()


def test_expm_batch_cross_project_denied(lead_client, _project):
    """实验不属于该项目时拒绝聚合。"""
    # 在项目内建一个实验
    r = lead_client.post(
        "/api/workbench/mvp/experiments",
        json={"name": "x", "project_short_id": _project, "template_id": "relax"},
    )
    exp_in = r.json()["short_id"]

    # lead 再建第二个项目，把不属于它的实验塞进批次
    p2 = lead_client.post("/api/workbench/projects", json={"name": "PRJ-OTHER"}).json()["short_id"]
    resp = lead_client.post(
        "/api/workbench/mvp/experiment-batches",
        json={"name": "跨项目", "project_short_id": p2, "experiment_ids": [exp_in]},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "NOT_FOUND"


def test_expd_002_status_judgement_separation(lead_client, make_structure, register_dat, db_session, _project):
    """TC-EXPD-002：提交实验后 status=已完成（calcfunction 同步）但 judgement=待判读。"""
    # 创建独立实验
    exp = lead_client.post(
        "/api/workbench/mvp/experiments",
        json={"name": "弛豫", "project_short_id": _project, "template_id": "relax"},
    ).json()

    # 准备输入数据
    struct = make_structure("Si-relax")
    dat = register_dat(db_session, struct, project_id=None)

    # 提交
    resp = lead_client.post(
        f"/api/workbench/mvp/experiments/{exp['short_id']}/submit",
        json={"data_inputs": {"structure": dat}, "parameters": {"scale": 1.0}},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # 同步降级：calcfunction 已 finished → status="已完成"
    assert body["status"] == "已完成"
    # 但判读仍待人工：judgement="待判读"
    assert body["judgement"] == "待判读"
    assert body["run_count"] == 1
    assert body["latest_run_short_id"].startswith("RUN-")
    assert len(body["runs"]) == 1
    assert body["runs"][0]["short_id"] == body["latest_run_short_id"]


def test_exp_001_list_fields(lead_client, _project):
    """TC-EXP-001：列表返回字段完整，且能筛出独立实验。"""
    lead_client.post(
        "/api/workbench/mvp/experiments",
        json={"name": "列表项", "project_short_id": _project, "template_id": "relax", "is_standalone": True},
    )

    resp = lead_client.get("/api/workbench/mvp/experiments")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] >= 1
    item = body["items"][0]
    for key in ("short_id", "name", "project_id", "task", "stage", "node", "is_standalone", "status", "judgement", "run_count", "created_at"):
        assert key in item, f"缺少字段 {key}"
    assert item["task"] == "独立实验"
    assert item["is_standalone"] is True

    # standalone 筛选
    only_standalone = lead_client.get("/api/workbench/mvp/experiments?standalone=true").json()
    assert all(it["is_standalone"] for it in only_standalone["items"])

    # project 筛选
    by_project = lead_client.get(f"/api/workbench/mvp/experiments?project={_project}").json()
    assert by_project["count"] >= 1


def test_exp_list_researcher_no_project_empty(researcher_client):
    """越权：researcher 无项目成员关系 → 列表为空。"""
    resp = researcher_client.get("/api/workbench/mvp/experiments")
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "count": 0}


def test_exp_compare(lead_client, _project):
    """实验对比：同模板兼容。"""
    a = lead_client.post(
        "/api/workbench/mvp/experiments",
        json={"name": "A", "project_short_id": _project, "template_id": "relax"},
    ).json()["short_id"]
    b = lead_client.post(
        "/api/workbench/mvp/experiments",
        json={"name": "B", "project_short_id": _project, "template_id": "relax"},
    ).json()["short_id"]

    resp = lead_client.post("/api/workbench/mvp/experiments/compare", json={"experiment_ids": [a, b]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["compatible"] is True
    assert len(body["diffs"]) == 2
