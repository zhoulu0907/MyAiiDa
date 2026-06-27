"""任务知识图谱端点测试：基于 AiiDA provenance 聚合。"""

from __future__ import annotations


def _make_task_with_experiment(lead_client, db_session):
    """建一个任务+阶段+节点+绑定实验（实验有真实 RUN+Data）。"""
    from aiida import orm
    from app.shortid import register
    from app.models import Experiment, Project, ResearchTask, TaskNode, TaskStage, ShortIdIndex

    proj = lead_client.post("/api/workbench/projects", json={"name": "PRJ-GRAPH", "goal": ""}).json()
    pid = db_session.query(Project).filter_by(short_id=proj["short_id"]).first().id

    # 造结构 + 弛豫 RUN（真实 calcfunction）
    from app.example_workflow import relax_structure

    s = orm.StructureData(cell=[[5.43, 0, 0], [0, 5.43, 0], [0, 0, 5.43]])
    s.append_atom(position=(0, 0, 0), symbols="Si", name="Si")
    s.store()
    register("DAT", db_session, aiida_pk=s.pk, aiida_uuid=str(s.uuid), project_id=pid)
    _, rnode = relax_structure.run_get_node(structure=s, parameters=orm.Dict({"scale": 1.0}))
    run_short = register("RUN", db_session, aiida_pk=rnode.pk, aiida_uuid=str(rnode.uuid), project_id=pid)
    relaxed = rnode.outputs["relaxed_structure"]
    relaxed_sid = register("DAT", db_session, aiida_pk=relaxed.pk, aiida_uuid=str(relaxed.uuid), project_id=pid)

    # 实验
    exp_short = register("EXP", db_session, project_id=pid)
    exp = Experiment(short_id=exp_short, name="图谱实验", project_id=pid, template_id="relax",
                    is_standalone=True, status="已完成", judgement="可用", owner_id=1,
                    latest_run_short_id=run_short, run_count=1, output_data_ids=[relaxed_sid])
    db_session.add(exp); db_session.flush()

    # 任务+阶段+节点
    tsk_short = register("TSK", db_session, project_id=pid)
    task = ResearchTask(short_id=tsk_short, name="图谱任务", project_id=pid, status="已完成",
                       owner_id=1, node_count=1, completed_count=1)
    db_session.add(task); db_session.flush()
    stg_short = register("STG", db_session, project_id=pid)
    stg = TaskStage(short_id=stg_short, task_id=task.id, name="阶段1", order=1, status="已完成", node_count=1, completed_count=1)
    db_session.add(stg); db_session.flush()
    nod_short = register("NOD", db_session, project_id=pid)
    db_session.add(TaskNode(short_id=nod_short, task_id=task.id, stage_id=stg.id, name="弛豫节点",
                           order=1, node_type="experiment", predecessor_ids=[], status="已完成",
                           bound_experiment_id=exp.id, bound_run_short_id=run_short))
    db_session.commit()
    return tsk_short


def test_task_graph_includes_provenance(lead_client, db_session):
    """图谱应含 任务→阶段→节点→实验→RUN→输入/输出 Data（真实 AiiDA links）。"""
    tsk = _make_task_with_experiment(lead_client, db_session)
    r = lead_client.get(f"/api/workbench/research-tasks/{tsk}/graph-data")
    assert r.status_code == 200
    body = r.json()
    types = {n["type"] for n in body["nodes"]}
    # 应含 task/stage/experiment/run/data 各类
    assert "task" in types and "stage" in types and "run" in types and "data" in types
    # 边应含 包含/绑定/执行/输入/输出
    edge_labels = {e["label"] for e in body["edges"]}
    assert any("包含" in l for l in edge_labels)
    assert any("绑定" in l for l in edge_labels)
    assert any("执行" in l for l in edge_labels)


def test_task_graph_cross_project_denied(lead_client, researcher_client, db_session):
    """越权访问任务图谱 → 404 防枚举。"""
    tsk = _make_task_with_experiment(lead_client, db_session)
    r = researcher_client.get(f"/api/workbench/research-tasks/{tsk}/graph-data")
    assert r.status_code == 404
