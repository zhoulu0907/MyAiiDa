"""任务（ResearchTask）路由测试：TC-MVP-TASKM-001~006, TC-TASK-001/004。"""

from __future__ import annotations


def _make_project(db, owner_id: int, short_id: str = "PRJ-test", name: str = "测试项目") -> int:
    from app.models import Project, ProjectMember

    proj = Project(short_id=short_id, name=name, owner_id=owner_id, aiida_group_label=f"g-{short_id}")
    db.add(proj)
    db.flush()
    db.add(ProjectMember(project_id=proj.id, user_id=owner_id, role_in_project="lead"))
    db.commit()
    return proj.id


def _make_experiment(db, project_id: int, owner_id: int, name: str = "实验") -> str:
    from app.models import Experiment
    from app.shortid import register

    exp = Experiment(
        short_id="",
        name=name,
        project_id=project_id,
        template_id="relax",
        experiment_type="relax",
        status="草稿",
        owner_id=owner_id,
        is_standalone=True,
    )
    db.add(exp)
    db.flush()
    exp_short = register("EXP", db, aiida_pk=exp.id, project_id=project_id)
    exp.short_id = exp_short
    db.commit()
    return exp_short


# ---- TC-TASKM-001 创建任务草稿 ----


def test_tc_taskm_001_create_draft(lead_client, db_session):
    from app.models import ResearchTask

    project_id = _make_project(db_session, owner_id=_lead_id(db_session))
    resp = lead_client.post(
        "/api/workbench/research-tasks",
        json={"name": "弛豫+能带", "project_short_id": "PRJ-test", "objective": "测带隙"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "草稿"
    assert data["created_process_node"] is False
    tsk_short = data["short_id"]
    # 状态草稿，无 root_process_uuid
    task = db_session.query(ResearchTask).filter(ResearchTask.short_id == tsk_short).first()
    assert task is not None
    assert task.status == "草稿"
    assert task.root_process_uuid is None


# ---- TC-TASKM-002 模板生成阶段节点 ----


def test_tc_taskm_002_template_stages_nodes(lead_client, db_session):
    from app.models import TaskNode, TaskStage

    _make_project(db_session, owner_id=_lead_id(db_session))
    resp = lead_client.post(
        "/api/workbench/research-tasks",
        json={"name": "模板任务", "project_short_id": "PRJ-test", "template_id": "relax_bands"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert len(data["stages"]) == 2
    # 阶段顺序
    assert data["stages"][0]["name"] == "结构准备"
    assert data["stages"][1]["name"] == "能带分析"
    # 每阶段一节点
    assert len(data["stages"][0]["nodes"]) == 1
    assert len(data["stages"][1]["nodes"]) == 1
    # 节点类型与模板
    assert data["stages"][0]["nodes"][0]["node_type"] == "experiment"
    assert data["stages"][1]["nodes"][0]["node_type"] == "experiment"

    from app.models import ResearchTask

    task_id = (
        db_session.query(ResearchTask).filter_by(short_id=data["short_id"]).first().id
    )
    stages = db_session.query(TaskStage).filter(TaskStage.task_id == task_id).order_by(TaskStage.order).all()
    assert [s.order for s in stages] == [0, 1]
    nodes = db_session.query(TaskNode).filter(TaskNode.task_id == task_id).order_by(TaskNode.order).all()
    assert len(nodes) == 2
    assert all(n.node_type == "experiment" for n in nodes)


# ---- TC-TASKM-003 绑定已有实验 ----


def test_tc_taskm_003_bind_experiment(lead_client, db_session):
    from app.models import ResearchTask, TaskNode

    owner = _lead_id(db_session)
    project_id = _make_project(db_session, owner_id=owner)
    # 先建任务（模板）
    resp = lead_client.post(
        "/api/workbench/research-tasks",
        json={"name": "绑定任务", "project_short_id": "PRJ-test", "template_id": "relax_bands"},
    )
    tsk_short = resp.json()["short_id"]
    task = db_session.query(ResearchTask).filter_by(short_id=tsk_short).first()
    first_node = db_session.query(TaskNode).filter(TaskNode.task_id == task.id).order_by(TaskNode.order).first()
    # 建 Experiment（直接 ORM）
    exp_short = _make_experiment(db_session, project_id=project_id, owner_id=owner, name="弛豫实验")

    resp = lead_client.post(
        f"/api/workbench/research-tasks/{tsk_short}/nodes/{first_node.short_id}/bind-experiment",
        json={"experiment_short_id": exp_short},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["bound_experiment_short_id"] == exp_short
    db_session.refresh(first_node)
    assert first_node.bound_experiment_id is not None


# ---- TC-TASKM-006 DAG 防环 ----


def test_tc_taskm_006_dag_cycle(lead_client, db_session):
    from app.models import ResearchTask, TaskNode

    owner = _lead_id(db_session)
    _make_project(db_session, owner_id=owner)
    resp = lead_client.post(
        "/api/workbench/research-tasks",
        json={"name": "环任务", "project_short_id": "PRJ-test", "template_id": "relax_bands"},
    )
    tsk_short = resp.json()["short_id"]
    task = db_session.query(ResearchTask).filter_by(short_id=tsk_short).first()
    nodes = db_session.query(TaskNode).filter(TaskNode.task_id == task.id).order_by(TaskNode.order).all()
    a, b = nodes[0], nodes[1]
    # 构造 A 依赖 B、B 依赖 A
    a.predecessor_ids = [b.id]
    b.predecessor_ids = [a.id]
    db_session.commit()

    resp = lead_client.post(f"/api/workbench/research-tasks/{tsk_short}/validate")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["valid"] is False
    assert any("循环依赖" in e for e in data["errors"])


# ---- TC-TASK-001 列表字段 ----


def test_tc_task_001_list_fields(lead_client, db_session):
    _make_project(db_session, owner_id=_lead_id(db_session))
    lead_client.post(
        "/api/workbench/research-tasks",
        json={"name": "列表任务", "project_short_id": "PRJ-test"},
    )
    resp = lead_client.get("/api/workbench/research-tasks")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["count"] >= 1
    item = data["items"][0]
    for field in ("short_id", "name", "project", "task_type", "status", "node_count",
                  "completed_count", "failed_count", "owner", "created_at"):
        assert field in item, f"缺少字段 {field}"


# ---- TC-TASK-004 任务/批次分离 ----


def test_tc_task_004_batch_separation(lead_client, db_session):
    from app.models import ExperimentBatch, ResearchTask

    owner = _lead_id(db_session)
    project_id = _make_project(db_session, owner_id=owner)
    # 建任务
    lead_client.post(
        "/api/workbench/research-tasks",
        json={"name": "分离任务", "project_short_id": "PRJ-test"},
    )
    # 直接 ORM 建批次
    from app.shortid import register

    bat = ExperimentBatch(short_id="", name="扫描批次", project_id=project_id, owner_id=owner, experiment_ids=[])
    db_session.add(bat)
    db_session.flush()
    bat_short = register("BAT", db_session, aiida_pk=bat.id, project_id=project_id)
    bat.short_id = bat_short
    db_session.commit()

    resp = lead_client.get("/api/workbench/research-tasks")
    data = resp.json()
    # 列表只含任务，不含批次
    all_short_ids = [it["short_id"] for it in data["items"]]
    assert bat_short not in all_short_ids
    assert any(db_session.query(ResearchTask).filter_by(short_id=s).first() is not None for s in all_short_ids)


# ---- 附加：start 与 replay/results 烟测 ----


def test_start_replay_results(lead_client, db_session):
    owner = _lead_id(db_session)
    project_id = _make_project(db_session, owner_id=owner)
    resp = lead_client.post(
        "/api/workbench/research-tasks",
        json={"name": "全链路", "project_short_id": "PRJ-test", "template_id": "relax_bands"},
    )
    tsk_short = resp.json()["short_id"]
    # 绑定实验到两个节点使校验通过
    from app.models import ResearchTask, TaskNode

    task = db_session.query(ResearchTask).filter_by(short_id=tsk_short).first()
    nodes = db_session.query(TaskNode).filter(TaskNode.task_id == task.id).order_by(TaskNode.order).all()
    for n in nodes:
        exp_short = _make_experiment(db_session, project_id=project_id, owner_id=owner, name=n.name)
        lead_client.post(
            f"/api/workbench/research-tasks/{tsk_short}/nodes/{n.short_id}/bind-experiment",
            json={"experiment_short_id": exp_short},
        )

    resp = lead_client.post(f"/api/workbench/research-tasks/{tsk_short}/start")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "已完成"

    resp = lead_client.get(f"/api/workbench/research-tasks/{tsk_short}/replay")
    assert resp.status_code == 200
    events = resp.json()["events"]
    assert any(e["event"] == "task.started" for e in events)
    assert any(e["event"] == "task.completed" for e in events)

    resp = lead_client.get(f"/api/workbench/research-tasks/{tsk_short}/results")
    assert resp.status_code == 200
    assert len(resp.json()["node_results"]) == 2


# ---- 辅助 ----


def _lead_id(db) -> int:
    from app.models import User

    return db.query(User).filter(User.username == "lead1").first().id
