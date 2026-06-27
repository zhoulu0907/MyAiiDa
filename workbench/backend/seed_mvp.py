"""MVP 种子数据：量子计算业务的实验 + 任务（含阶段节点），可跳转联动。

数据链：
  项目(量子材料) → 独立实验(结构弛豫) → RUN → 弛豫结构 Data → 判读
  项目(量子材料) → 任务(硅能带分析) → 阶段1(结构弛豫实验节点) → 阶段2(能带计算实验节点)
    节点绑定对应实验，实验产生 Data，可从任务节点跳实验、从实验跳运行/数据

幂等：检测已 seed 则跳过。运行：PYTHONPATH=. ../../.venv/bin/python -m seed_mvp
"""
from __future__ import annotations

import dev_profile  # noqa: F401  加载 workbench-dev profile

from aiida import orm
from aiida.orm import QueryBuilder

from app.db import get_session_factory
from app.models import (
    AuditLog, Experiment, ExperimentBatch, Project, ProjectMember, ResearchTask,
    ShortIdIndex, TaskNode, TaskStage, User,
)
from app.shortid import register
from app.example_workflow import compute_bands, relax_structure
from app.aiida_helpers import set_judgement

PROJECTS = [
    ("硅基量子点能带研究", "扫描硅量子点结构的应变与尺寸，筛选可用能带结果"),
    ("拓扑绝缘体表面态分析", "对比 Bi2Se3 等拓扑绝缘体的体相/表面能带特征"),
]


def make_structure(name: str, a: float, species: list[str]):
    s = orm.StructureData(cell=[[a, 0, 0], [0, a, 0], [0, 0, a]])
    sp = species[0]
    s.append_atom(position=(0, 0, 0), symbols=sp, name=sp)
    s.append_atom(position=(a / 2, a / 2, a / 2), symbols=sp, name=sp)
    s.label = name
    s.store()
    return s


def main() -> None:
    db = get_session_factory()()
    if db.query(Experiment).count() > 0 or db.query(ResearchTask).count() > 0:
        print("检测到已存在 MVP seed 数据，跳过")
        return

    lead = db.query(User).filter_by(username="lead1").first()
    researcher = db.query(User).filter_by(username="researcher1").first()

    for pname, pgoal in PROJECTS:
        # 建项目
        from aiida.orm import Group

        pid = register("PRJ", db)
        proj = Project(short_id=pid, name=pname, goal=pgoal, owner_id=lead.id)
        db.add(proj); db.flush()
        db.add(ProjectMember(project_id=proj.id, user_id=lead.id, role_in_project="lead"))
        db.add(ProjectMember(project_id=proj.id, user_id=researcher.id, role_in_project="member"))
        pgroup = Group(label=f"prj-{pid}")
        pgroup.store()
        pgroup.base.extras.set("workbench", {"kind": "project", "project_id": proj.id, "seed": True})
        proj.aiida_group_label = pgroup.label
        db.commit()

        # 初始结构
        a = 5.43 if "硅" in pname else 5.38
        species = ["Si"] if "硅" in pname else ["Bi", "Se"]
        struct = make_structure(f"{pname}-初始结构", a, species)
        struct_sid = register("DAT", db, aiida_pk=struct.pk, aiida_uuid=str(struct.uuid), project_id=proj.id)
        pgroup.add_nodes(struct)

        # 独立实验 1：结构弛豫
        exp1_short = register("EXP", db, project_id=proj.id)
        exp1 = Experiment(
            short_id=exp1_short, name=f"{pname}-结构弛豫", project_id=proj.id,
            template_id="relax", template_version="1.0", is_standalone=True,
            experiment_type="结构弛豫", status="草稿", judgement="待判读",
            owner_id=researcher.id, parameter_snapshot={"scale": 1.0},
        )
        db.add(exp1); db.flush()
        # 提交运行（真实 calcfunction）
        _, rnode = relax_structure.run_get_node(structure=struct, parameters=orm.Dict({"scale": 1.0}))
        rnode.label = f"{pname} 弛豫运行"
        run_short = register("RUN", db, aiida_pk=rnode.pk, aiida_uuid=str(rnode.uuid), project_id=proj.id)
        pgroup.add_nodes(rnode)
        relaxed = rnode.outputs["relaxed_structure"]
        relaxed.label = f"{pname} 弛豫结构"
        relaxed_sid = register("DAT", db, aiida_pk=relaxed.pk, aiida_uuid=str(relaxed.uuid), project_id=proj.id)
        pgroup.add_nodes(relaxed)
        exp1.latest_run_short_id = run_short
        exp1.run_count = 1
        exp1.output_data_ids = [relaxed_sid]
        exp1.status = "已完成"
        exp1.judgement = "可用"  # 实验业务判读字段（与 RUN extras 同步）
        set_judgement(rnode, "可用", by="researcher1")
        db.add(AuditLog(actor_id=lead.id, actor_username=lead.username, action="experiment.submit",
                        target_kind="experiment", target_id=exp1_short, after={"run": run_short}))
        db.commit()

        # 独立实验 2：能带计算（用弛豫结构，一个失败演示）
        exp2_short = register("EXP", db, project_id=proj.id)
        exp2 = Experiment(
            short_id=exp2_short, name=f"{pname}-能带计算", project_id=proj.id,
            template_id="bands", template_version="1.0", is_standalone=True,
            experiment_type="能带计算", status="草稿", judgement="待判读",
            owner_id=researcher.id, parameter_snapshot={"nbands": 6},
        )
        db.add(exp2); db.flush()
        _, bnode = compute_bands.run_get_node(relaxed_structure=relaxed, parameters=orm.Dict({"nbands": 6}))
        bnode.label = f"{pname} 能带运行"
        brun_short = register("RUN", db, aiida_pk=bnode.pk, aiida_uuid=str(bnode.uuid), project_id=proj.id)
        pgroup.add_nodes(bnode)
        exp2.latest_run_short_id = brun_short
        exp2.run_count = 1
        exp2.status = "已完成" if bnode.exit_status == 0 else "需关注"
        if bnode.exit_status == 0:
            bands = bnode.outputs["bands"]
            bands.label = f"{pname} 能带结果"
            bands_sid = register("DAT", db, aiida_pk=bands.pk, aiida_uuid=str(bands.uuid), project_id=proj.id)
            pgroup.add_nodes(bands)
            exp2.output_data_ids = [bands_sid]
            exp2.judgement = "可用"
            set_judgement(bnode, "可用", by="researcher1")
        else:
            exp2.judgement = "存疑"
            set_judgement(bnode, "存疑", by="researcher1")
        db.add(AuditLog(actor_id=lead.id, actor_username=lead.username, action="experiment.submit",
                        target_kind="experiment", target_id=exp2_short, after={"run": brun_short}))
        db.commit()

        # 任务：硅能带分析（两阶段两实验节点，绑定上面的实验）
        tsk_short = register("TSK", db, project_id=proj.id)
        task = ResearchTask(
            short_id=tsk_short, name=f"{pname}-能带分析任务", project_id=proj.id,
            objective=pgoal, task_type="analysis", template_id="relax_bands", template_version="1.0",
            status="已完成", owner_id=lead.id, node_count=2, completed_count=2,
        )
        db.add(task); db.flush()

        stg1_short = register("STG", db, project_id=proj.id)
        stg1 = TaskStage(short_id=stg1_short, task_id=task.id, name="结构准备", order=1, status="已完成", node_count=1, completed_count=1)
        db.add(stg1); db.flush()
        stg2_short = register("STG", db, project_id=proj.id)
        stg2 = TaskStage(short_id=stg2_short, task_id=task.id, name="能带分析", order=2, status="已完成", node_count=1, completed_count=1)
        db.add(stg2); db.flush()

        nod1_short = register("NOD", db, project_id=proj.id)
        db.add(TaskNode(short_id=nod1_short, task_id=task.id, stage_id=stg1.id, name="结构弛豫实验",
                       order=1, node_type="experiment", predecessor_ids=[], status="已完成",
                       bound_experiment_id=exp1.id, bound_run_short_id=run_short,
                       bound_data_asset_ids=[relaxed_sid]))
        nod2_short = register("NOD", db, project_id=proj.id)
        db.add(TaskNode(short_id=nod2_short, task_id=task.id, stage_id=stg2.id, name="能带计算实验",
                       order=1, node_type="experiment", predecessor_ids=[nod1_short], status="已完成",
                       bound_experiment_id=exp2.id, bound_run_short_id=brun_short,
                       bound_data_asset_ids=exp2.output_data_ids or []))
        task.current_stage_id = stg2.id
        task.result_data_ids = exp2.output_data_ids or []
        db.add(AuditLog(actor_id=lead.id, actor_username=lead.username, action="task.create",
                        target_kind="task", target_id=tsk_short, after={"stages": 2}))
        db.commit()

    db.close()
    print("\n=== MVP Seed 完成 ===")
    print(f"  项目: {db.query(Project).count()}")
    print(f"  实验(EXP): {db.query(Experiment).count()}")
    print(f"  任务(TSK): {db.query(ResearchTask).count()}")
    print(f"  阶段(STG): {db.query(TaskStage).count()}")
    print(f"  节点(NOD): {db.query(TaskNode).count()}")


if __name__ == "__main__":
    main()
