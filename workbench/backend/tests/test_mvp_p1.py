"""P1 端点测试：人工确认节点（TC-MVP-TP1-001/002）+ 归档校验（TC-MVP-ARC-005）。

直接 ORM 造 ResearchTask/TaskStage/TaskNode（manual_approval/失败），验证审批/重试状态迁移；
归档校验：先 create_archive 造 archive → 上传 /archive/validate 校验有效性与真实 SHA-256。
"""

from __future__ import annotations


# ---- 测试辅助 ----


def _lead_id(db) -> int:
    from app.models import User

    return db.query(User).filter(User.username == "lead1").first().id


def _make_project(db, owner_id: int, short_id: str = "PRJ-test", name: str = "测试项目") -> int:
    from app.models import Project, ProjectMember

    proj = Project(short_id=short_id, name=name, owner_id=owner_id, aiida_group_label=f"g-{short_id}")
    db.add(proj)
    db.flush()
    db.add(ProjectMember(project_id=proj.id, user_id=owner_id, role_in_project="lead"))
    db.commit()
    return proj.id


def _backfill_pk(db, short_id: str, pk: int) -> None:
    """将业务主键回填到 register 预生成的 ShortIdIndex 行。"""
    from app.shortid import resolve

    row = resolve(short_id, db)
    if row is not None:
        row.aiida_pk = pk
        db.flush()


def _make_task_node(
    db,
    project_id: int,
    owner_id: int,
    node_type: str = "manual_approval",
    status: str = "人工确认中",
    name: str = "人工确认节点",
):
    """直接 ORM 造 任务/阶段/节点 并注册短编号；返回 (tsk_short, nod_short, node)。"""
    from app.models import ResearchTask, TaskNode, TaskStage
    from app.shortid import register

    tsk_short = register("TSK", db, aiida_pk=None, project_id=project_id)
    task = ResearchTask(
        short_id=tsk_short,
        name="审批任务",
        project_id=project_id,
        status="运行中",
        node_count=1,
        owner_id=owner_id,
    )
    db.add(task)
    db.flush()
    _backfill_pk(db, tsk_short, task.id)

    stg_short = register("STG", db, aiida_pk=None, project_id=project_id)
    stage = TaskStage(short_id=stg_short, task_id=task.id, name="阶段1", order=0, status="运行中", node_count=1)
    db.add(stage)
    db.flush()
    _backfill_pk(db, stg_short, stage.id)

    nod_short = register("NOD", db, aiida_pk=None, project_id=project_id)
    node = TaskNode(
        short_id=nod_short,
        task_id=task.id,
        stage_id=stage.id,
        name=name,
        order=0,
        node_type=node_type,
        predecessor_ids=[],
        status=status,
    )
    db.add(node)
    db.flush()
    _backfill_pk(db, nod_short, node.id)

    db.commit()
    db.refresh(node)
    return tsk_short, nod_short, node


def _make_experiment(db, project_id: int, owner_id: int, name: str = "重试实验") -> tuple[str, int]:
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
    db.refresh(exp)
    return exp_short, exp.id


# ---- TC-MVP-TP1-001 人工确认：通过 ----


def test_tc_tp1_001_approve(lead_client, db_session):
    owner = _lead_id(db_session)
    project_id = _make_project(db_session, owner_id=owner)
    tsk_short, nod_short, node = _make_task_node(
        db_session, project_id, owner, node_type="manual_approval", status="人工确认中"
    )

    resp = lead_client.post(
        f"/api/workbench/research-tasks/{tsk_short}/nodes/{nod_short}/approval",
        json={"approved": True, "reason": "结果可信，通过"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["approved"] is True
    assert data["status"] == "已完成"
    assert data["node_short_id"] == nod_short

    db_session.refresh(node)
    assert node.status == "已完成"


# ---- TC-MVP-TP1-001 人工确认：拒绝 ----


def test_tc_tp1_001_reject(lead_client, db_session):
    owner = _lead_id(db_session)
    project_id = _make_project(db_session, owner_id=owner)
    tsk_short, nod_short, node = _make_task_node(
        db_session, project_id, owner, node_type="manual_approval", status="人工确认中"
    )

    resp = lead_client.post(
        f"/api/workbench/research-tasks/{tsk_short}/nodes/{nod_short}/approval",
        json={"approved": False, "reason": "数据异常，拒绝"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["approved"] is False
    assert data["status"] == "失败"

    db_session.refresh(node)
    assert node.status == "失败"


# ---- TC-MVP-TP1-001 非人工确认节点不可审批 ----


def test_tc_tp1_001_non_approval_node_rejected(lead_client, db_session):
    owner = _lead_id(db_session)
    project_id = _make_project(db_session, owner_id=owner)
    tsk_short, nod_short, _ = _make_task_node(
        db_session, project_id, owner, node_type="experiment", status="运行中"
    )

    resp = lead_client.post(
        f"/api/workbench/research-tasks/{tsk_short}/nodes/{nod_short}/approval",
        json={"approved": True},
    )
    assert resp.status_code == 400


# ---- TC-MVP-TP1-002 失败节点重试 ----


def test_tc_tp1_002_retry(lead_client, db_session):
    owner = _lead_id(db_session)
    project_id = _make_project(db_session, owner_id=owner)
    tsk_short, nod_short, node = _make_task_node(
        db_session, project_id, owner, node_type="experiment", status="失败"
    )
    exp_short, exp_id = _make_experiment(db_session, project_id, owner)

    resp = lead_client.post(
        f"/api/workbench/research-tasks/{tsk_short}/nodes/{nod_short}/retry",
        json={"experiment_short_id": exp_short},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "运行中"
    assert data["bound_experiment_id"] == exp_id

    db_session.refresh(node)
    assert node.status == "运行中"
    assert node.bound_experiment_id == exp_id


# ---- 越权：researcher 操作他人项目任务节点 → 404（防枚举）----


def test_approval_forbidden_other_project(researcher_client, db_session):
    lead = _lead_id(db_session)
    project_id = _make_project(db_session, owner_id=lead, short_id="PRJ-lead", name="负责人项目")
    tsk_short, nod_short, _ = _make_task_node(
        db_session, project_id, lead, node_type="manual_approval", status="人工确认中"
    )

    # researcher1 非该项目成员 → 防枚举 404
    resp = researcher_client.post(
        f"/api/workbench/research-tasks/{tsk_short}/nodes/{nod_short}/approval",
        json={"approved": True},
    )
    assert resp.status_code == 404


# ---- TC-MVP-ARC-005 归档校验 ----


def test_tc_arc_005_validate(lead_client, make_structure, register_dat, db_session):
    import hashlib

    # 先造一个 archive 文件（导出两个结构节点）
    s1 = make_structure("ARC1")
    s2 = make_structure("ARC2")
    sid1 = register_dat(db_session, s1)
    sid2 = register_dat(db_session, s2)
    execute = lead_client.post(
        "/api/workbench/exports/archive/execute",
        json={"data_short_ids": [sid1, sid2]},
    )
    assert execute.status_code == 200, execute.text
    download_id = execute.json()["download_id"]

    # 下载 archive 字节
    dl = lead_client.get(f"/api/workbench/exports/archive/downloads/{download_id}")
    assert dl.status_code == 200
    archive_bytes = dl.content

    # 上传校验
    resp = lead_client.post(
        "/api/workbench/archive/validate",
        files={"file": ("export.aiida", archive_bytes, "application/octet-stream")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["valid"] is True
    assert len(data["sha256"]) == 64
    assert data["size_bytes"] > 0
    # sha256 真实计算文件内容
    assert data["sha256"] == hashlib.sha256(archive_bytes).hexdigest()
    # 统计应被提取（2 个节点）
    assert data["node_count"] == 2
    # 不暴露服务器路径
    assert "/tmp" not in resp.text and "/Users" not in resp.text


# ---- TC-MVP-ARC-005 无效归档 ----


def test_tc_arc_005_validate_invalid(lead_client):
    # 上传非归档内容 → valid=False
    resp = lead_client.post(
        "/api/workbench/archive/validate",
        files={"file": ("bad.aiida", b"not an aiida archive", "application/octet-stream")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["valid"] is False
    assert len(data["sha256"]) == 64
    assert data["size_bytes"] > 0
    assert "/tmp" not in resp.text and "/Users" not in resp.text
