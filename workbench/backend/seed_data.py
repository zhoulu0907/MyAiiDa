"""模拟数据 seeding：生成 ≥100 条联动业务数据链（真实 AiiDA provenance）。

数据链（不割裂，逐层派生）：
  量子材料项目 → 初始结构 → 结构弛豫(运行,第一性原理) → 弛豫结构 → 能带计算(运行) → 能带结果 → 判读 → 项目数据集 → 发布快照

全部经 example_workflow calcfunction 真实运行，节点间有合法 provenance 链接。
重复运行会检测到已 seed 并跳过，避免重复。

运行：PYTHONPATH=. ../../.venv/bin/python -m seed_data
"""
from __future__ import annotations

import dev_profile  # noqa: F401  触发 workbench-dev profile 加载 + 种子用户

from aiida import orm
from aiida.orm import Group, QueryBuilder

from app.aiida_helpers import set_judgement, set_quality
from app.db import get_session_factory
from app.models import AuditLog, DatasetRelease, Project, ProjectMember, User
from app.shortid import register
from app.example_workflow import compute_bands, relax_structure

# 量子计算语境的项目：超导/拓扑/量子点/低维量子材料的第一性原理研究
PROJECTS = [
    ("高温超导铜氧化物机理研究", "基于 VCA/超胞的第一性原理能带，扫描 Sr 掺杂与应变对 La2CuO4 体系超导性的影响"),
    ("拓扑绝缘体表面态筛选", "对比 Bi2Se3/Bi2Te3 等拓扑绝缘体的体相能带，识别体相绝缘+表面金属候选"),
    ("低维量子材料能带工程", "评估单层 MoS2/WSe2 及其异质结的带边位置与量子点束缚态"),
]
# 量子材料结构：(展示名, 近似晶格常数 Å, 占位点)
MATERIALS = [
    ("La2CuO4 超胞", 5.36, ["La", "Cu", "O"]),      # 高温超导母体
    ("La2CuO4-Sr掺杂", 5.42, ["La", "Sr", "Cu", "O"]),  # Sr 掺杂超导
    ("Bi2Se3", 5.38, ["Bi", "Se"]),                   # 拓扑绝缘体
    ("MoS2-单层", 3.16, ["Mo", "S"]),                 # 低维量子材料
    ("WSe2-单层", 3.28, ["W", "Se"]),                 # 低维量子材料
]
# 弛豫晶胞缩放：模拟晶格应变对量子相的影响
SCALES = [0.98, 1.0, 1.04]  # 1.04 的过应变模拟破坏拓扑/超导相 → 能带失败
NBANDS_LIST = [3, 6]  # 能带数扫描（6=spin-orbit 耦合更全谱）


def make_structure(name: str, a: float, species: list[str]):
    s = orm.StructureData(cell=[[a, 0, 0], [0, a, 0], [0, 0, a]])
    if len(species) == 1:
        sp = species[0]
        s.append_atom(position=(0, 0, 0), symbols=sp, name=sp)
        s.append_atom(position=(a / 2, a / 2, a / 2), symbols=sp, name=sp)
    else:
        for i, sp in enumerate(species):
            s.append_atom(position=(i * a / 4, i * a / 4, i * a / 4), symbols=sp, name=sp)
    s.label = name
    s.store()
    return s


def _hash(node):
    try:
        return node.get_hash()
    except Exception:  # noqa: BLE001
        return None


def main() -> None:
    db = get_session_factory()()

    # 幂等：已 seed 则跳过
    if QueryBuilder().append(Group, filters={"extras.workbench.seed": True}).count() > 0:
        print("检测到已存在 seed 数据，跳过（如需重新生成请删除 workbench/dev-data/ 后重跑）")
        return

    lead = db.query(User).filter_by(username="lead1").first()
    researcher = db.query(User).filter_by(username="researcher1").first()
    counts = {
        k: 0
        for k in (
            "projects",
            "structures",
            "relax_runs",
            "relaxed",
            "bands_runs",
            "bands_results",
            "judged",
            "failed",
            "datasets",
            "releases",
            "audits",
        )
    }

    def audit(action, target_id, after):
        db.add(
            AuditLog(
                actor_id=lead.id,
                actor_username=lead.username,
                action=action,
                target_kind="seed",
                target_id=target_id,
                after=after,
            )
        )
        counts["audits"] += 1

    for pname, pgoal in PROJECTS:
        pid = register("PRJ", db)
        proj = Project(
            short_id=pid,
            name=pname,
            goal=pgoal,
            owner_id=lead.id,
            aiida_group_label=f"prj-{pid}",
        )
        db.add(proj)
        db.flush()
        db.add(ProjectMember(project_id=proj.id, user_id=lead.id, role_in_project="lead"))
        db.add(ProjectMember(project_id=proj.id, user_id=researcher.id, role_in_project="member"))
        pgroup = Group(label=f"prj-{pid}")
        pgroup.store()
        pgroup.base.extras.set("workbench", {"kind": "project", "project_id": proj.id, "seed": True})
        proj.aiida_group_label = pgroup.label
        db.commit()
        counts["projects"] += 1
        audit("project.create", pid, {"name": pname})

        usable: list[tuple[str, object]] = []  # (short_id, bands_result_node)

        for mname, a, species in MATERIALS:
            struct = make_structure(f"{mname}-initial", a, species)
            register("DAT", db, aiida_pk=struct.pk, aiida_uuid=str(struct.uuid), project_id=proj.id)
            pgroup.add_nodes(struct)
            counts["structures"] += 1

            for scale in SCALES:
                _, rnode = relax_structure.run_get_node(structure=struct, parameters=orm.Dict({"scale": scale}))
                rnode.label = f"{mname} 弛豫 scale={scale}"
                rsid = register("RUN", db, aiida_pk=rnode.pk, aiida_uuid=str(rnode.uuid), project_id=proj.id)
                pgroup.add_nodes(rnode)
                counts["relax_runs"] += 1
                audit("experiment.submit", rsid, {"template": "relax", "scale": scale, "material": mname})

                relaxed = rnode.outputs["relaxed_structure"]
                relaxed.label = f"{mname} 弛豫结构 s={scale}"
                register("DAT", db, aiida_pk=relaxed.pk, aiida_uuid=str(relaxed.uuid), project_id=proj.id)
                pgroup.add_nodes(relaxed)
                counts["relaxed"] += 1

                # scale=1.04（过应变）破坏超导/拓扑相，能带计算模拟失败，演示诊断链
                do_fail = scale == 1.04
                for nbands in NBANDS_LIST:
                    _, bnode = compute_bands.run_get_node(
                        relaxed_structure=relaxed,
                        parameters=orm.Dict({"nbands": nbands, "fail": do_fail}),
                    )
                    bnode.label = f"{mname} 能带 nbands={nbands}" + ("（相变失败）" if do_fail else "")
                    bsid = register("RUN", db, aiida_pk=bnode.pk, aiida_uuid=str(bnode.uuid), project_id=proj.id)
                    pgroup.add_nodes(bnode)
                    counts["bands_runs"] += 1
                    audit("experiment.submit", bsid, {"template": "bands", "nbands": nbands, "fail": do_fail, "material": mname})

                    if bnode.is_failed:
                        set_judgement(bnode, "排除", by="lead1")
                        counts["failed"] += 1
                        counts["judged"] += 1
                        audit("judgement.set", bsid, {"status": "排除", "reason": "过应变破坏目标量子相，能带计算异常"})
                    else:
                        bands_result = bnode.outputs["bands"]
                        bands_result.label = f"{mname} 能带结果 nbands={nbands} s={scale}"
                        br_sid = register(
                            "DAT", db, aiida_pk=bands_result.pk, aiida_uuid=str(bands_result.uuid), project_id=proj.id
                        )
                        pgroup.add_nodes(bands_result)
                        counts["bands_results"] += 1
                        # 能带数足够(spin-orbit 全谱,...) → 可用；否则存疑待复核量子相
                        status = "可用" if nbands >= 6 else "存疑"
                        set_judgement(bnode, status, by="researcher1")
                        set_quality(bands_result, "可用" if nbands >= 6 else "待人工确认")
                        counts["judged"] += 1
                        audit("judgement.set", bsid, {"status": status, "reason": "能带数是否覆盖 spin-orbit 耦合谱"})
                        if status == "可用":
                            usable.append((br_sid, bands_result))
                    db.commit()

        # 项目数据集：汇集"可用"能带结果（鉴赏认可的量子候选相）→ 发布快照
        if usable:
            dsid = register("GRP", db, project_id=proj.id)
            dgroup = Group(label=f"dataset-{dsid}")
            dgroup.store()
            dgroup.base.extras.set(
                "workbench",
                {"kind": "dataset", "short_id": dsid, "purpose": f"{pname} 可用量子相能带结果集", "dataset_type": "project", "owner_id": lead.id, "seed": True},
            )
            for _sid, node in usable:
                dgroup.add_nodes(node)
            counts["datasets"] += 1
            member_uuids = [str(n.uuid) for _sid, n in usable]
            db.add(
                DatasetRelease(
                    dataset_short_id=dsid,
                    version=1,
                    member_uuids=member_uuids,
                    member_hashes={str(n.uuid): _hash(n) for _sid, n in usable},
                    selection_criteria={"source": "seed", "count": len(member_uuids)},
                    created_by=lead.id,
                    notes=f"{pname} 首次发布（不可变快照）",
                )
            )
            audit("dataset.release", dsid, {"version": 1, "members": len(member_uuids)})
            counts["releases"] += 1
            db.commit()

    db.close()
    print("\n=== Seed 完成 ===")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    print(f"  运行链(实验任务)合计: {counts['relax_runs'] + counts['bands_runs']}")
    print(f"  数据资产合计: {counts['structures'] + counts['relaxed'] + counts['bands_results']}")


if __name__ == "__main__":
    main()
