"""实验提交路由：预检、参数扫描矩阵、提交。PRD §6.6/§8.2，用例 TC-EXP-01..08。"""

from __future__ import annotations

import itertools
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id
from ..auth import get_current_user, user_can_access_project, write_audit
from ..daemon_runner import submit_run
from ..db import get_db
from ..models import Project, User
from ..shortid import register, resolve
from ..templates_registry import get_template

router = APIRouter(tags=["experiments"])


class ExperimentInput(BaseModel):
    template_id: str
    project_short_id: str
    data_inputs: dict[str, str] = {}  # 端口名 -> 数据资产短编号
    parameters: dict[str, Any] = {}  # 可能含列表值用于扫描
    name: str = ""
    # GAP-P0-004：计算软件/资源选择（MVP 无短编号，传 Code/Computer 的 label）
    code_short_id: str | None = None
    computer_short_id: str | None = None
    queue: str | None = None


def _expand_matrix(parameters: dict) -> list[dict]:
    """参数扫描：值为列表则做笛卡尔积，单值保持。"""
    keys = list(parameters.keys())
    value_lists = []
    for k in keys:
        v = parameters[k]
        value_lists.append(v if isinstance(v, list) else [v])
    combos = []
    for combo in itertools.product(*value_lists):
        combos.append(dict(zip(keys, combo, strict=False)))
    return combos or [{}]


def _load_project(db: Session, short_id: str, user: User) -> Project:
    project = db.query(Project).filter(Project.short_id == short_id).first()
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "项目不存在"))
    if not user_can_access_project(db, user, project.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=errors.err(errors.AUTH_FORBIDDEN, "无权访问该项目"))
    return project


def _resolve_data_inputs(data_inputs: dict[str, str], db: Session) -> dict:
    """端口名 -> aiida 节点；缺失抛预检错误。"""
    resolved = {}
    for port_name, short_id in data_inputs.items():
        row = resolve(short_id, db)
        if row is None or row.aiida_pk is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=errors.err(errors.PREFLIGHT_INPUT_INCOMPLETE, f"输入数据不存在: {short_id}"),
            )
        from aiida import orm

        resolved[port_name] = orm.load_node(row.aiida_pk)
    return resolved


@router.post("/experiments/preflight")
def preflight(body: ExperimentInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    template = get_template(body.template_id)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "方案不存在"))
    _load_project(db, body.project_short_id, user)
    data_nodes = _resolve_data_inputs(body.data_inputs, db)  # 缺失会抛 PREFLIGHT_INPUT_INCOMPLETE
    matrix = _expand_matrix(body.parameters)
    # STEP2 §9.1 提交前复用决策：检测等价历史计算
    equivalent = _find_equivalent_runs(data_nodes, db)

    # GAP-P0-004：Code/Computer 选择与可用性预检
    from aiida.orm import Code, Computer, QueryBuilder

    codes = [row[0] for row in QueryBuilder().append(Code).iterall()]
    computers = [row[0] for row in QueryBuilder().append(Computer).iterall()]
    checks: list[dict] = []

    def add(code: str, status: str, message: str) -> None:
        checks.append({"code": code, "status": status, "message": message})

    has_fail = False
    # CODE_SELECTED：未选 Code 时，dev（无 Code）标 skip 不阻断，真实环境标 fail
    if body.code_short_id:
        add("CODE_SELECTED", "pass", "已选择计算软件")
    elif codes:
        add("CODE_SELECTED", "fail", "请选择计算软件")
        has_fail = True
    else:
        add("CODE_SELECTED", "skip", "dev 环境无真实 Code，内置 calcfunction")
    # COMPUTER_SELECTED
    if body.computer_short_id:
        add("COMPUTER_SELECTED", "pass", "已选择计算资源")
    elif computers:
        add("COMPUTER_SELECTED", "fail", "请选择计算资源")
        has_fail = True
    else:
        add("COMPUTER_SELECTED", "skip", "dev 环境无真实 Computer，内置 calcfunction")
    # CODE_COMPATIBLE：MVP 模板为 calcfunction，无 calcjob 插件约束；真实部署按模板插件过滤
    if body.code_short_id:
        matched = next((c for c in codes if c.label == body.code_short_id), None)
        if matched is None:
            add("CODE_COMPATIBLE", "fail", f"Code 不存在: {body.code_short_id}")
            has_fail = True
        else:
            add("CODE_COMPATIBLE", "pass", "Code 与方案兼容")
    else:
        add("CODE_COMPATIBLE", "skip", "未选择 Code，跳过兼容性检查")
    # COMPUTER_AVAILABLE
    if body.computer_short_id:
        matched = next((c for c in computers if c.label == body.computer_short_id), None)
        if matched is None:
            add("COMPUTER_AVAILABLE", "fail", f"Computer 不可用: {body.computer_short_id}")
            has_fail = True
        else:
            add("COMPUTER_AVAILABLE", "pass", "Computer 可用")
    else:
        add("COMPUTER_AVAILABLE", "skip", "未选择 Computer，跳过可用性检查")

    can_submit = not has_fail
    return {
        "pass": can_submit,
        "can_submit": can_submit,
        "template_id": body.template_id,
        "estimated_runs": len(matrix),
        "matrix": matrix,
        "cost": template["estimated_cost"],
        "equivalent_runs": equivalent,
        "has_cache_hit": len(equivalent) > 0,
        "checks": checks,
        "summary": f"将运行 {len(matrix)} 次 {template['name']}"
        + ("（存在可复用的等价计算）" if equivalent else ""),
    }


def _find_equivalent_runs(data_nodes: dict, db: Session) -> list[dict]:
    """沿 data 节点的 outgoing INPUT_CALC/INPUT_WORK 链查找成功的等价历史计算。

    排除 extras lab.cache.invalid==true 的节点（缓存治理）。
    """
    from aiida.common.links import LinkType
    from aiida.orm import ProcessNode

    from ..aiida_helpers import get_judgement, get_quality, short_id_of

    candidates: set[int] = set()
    for port, node in data_nodes.items():
        for link in node.get_outgoing(link_type=(LinkType.INPUT_CALC, LinkType.INPUT_WORK)).all():
            if isinstance(link.node, ProcessNode):
                candidates.add(link.node.pk)
    # 多输入取交集：每个等价运行必须以全部 data 输入为输入
    if len(data_nodes) > 1:
        per_input = []
        for node in data_nodes.values():
            pks = {
                link.node.pk
                for link in node.get_outgoing(link_type=(LinkType.INPUT_CALC, LinkType.INPUT_WORK)).all()
                if isinstance(link.node, ProcessNode)
            }
            per_input.append(pks)
        candidates = set.intersection(*per_input) if per_input else set()

    from aiida import orm

    result = []
    for pk in candidates:
        proc = orm.load_node(pk)
        if proc.exit_status != 0:
            continue
        lab = dict(proc.extras.get("lab") or {})
        if lab.get("cache", {}).get("invalid") is True:
            continue
        result.append(
            {
                "run_short_id": short_id_of(db, proc),
                "exit_status": proc.exit_status,
                "judgement": get_judgement(proc),
                "quality": get_quality(proc),
                "ctime": proc.ctime.isoformat(),
            }
        )
    result.sort(key=lambda r: r["ctime"], reverse=True)
    return result


@router.post("/experiments")
def submit_experiment(
    body: ExperimentInput,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    # 幂等：同一 Idempotency-Key 复用（MVP 用内存缓存）
    idem_key = request.headers.get("idempotency-key")
    if idem_key and idem_key in _SUBMIT_CACHE:
        return _SUBMIT_CACHE[idem_key]

    template = get_template(body.template_id)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "方案不存在"))
    project = _load_project(db, body.project_short_id, user)
    data_nodes = _resolve_data_inputs(body.data_inputs, db)
    matrix = _expand_matrix(body.parameters)

    from aiida.orm import Group, QueryBuilder

    exp_short = register("EXP", db, project_id=project.id)
    batch_group = Group(label=f"batch-{exp_short}")
    batch_group.store()
    batch_group.base.extras.set(
        "workbench", {"kind": "batch", "exp_short_id": exp_short, "project_id": project.id, "template": template["id"]}
    )

    project_group_row = QueryBuilder().append(Group, filters={"label": project.aiida_group_label}).first()
    project_group = project_group_row[0] if project_group_row else None

    runs = []
    for idx, combo in enumerate(matrix):
        run_inputs = dict(data_nodes)
        run_inputs["parameters"] = combo
        # 真实异步 submit（有 broker 且模板为可 submit 的 Process 类），
        # 否则同步降级 run_get_node（dev 无 broker / calcfunction 模板）。
        # 现有 relax/bands 为 calcfunction，故当前走同步降级；接入真实 CalcJob/WorkChain
        # 模板并向 submit_run 传入其 Process 类后即在 prod 自动异步化。详见 daemon_runner。
        outputs, node, _mode = submit_run(template["id"], run_inputs)
        run_short = register("RUN", db, aiida_pk=node.pk, aiida_uuid=str(node.uuid), project_id=project.id)
        node.label = f"{template['name']} #{idx + 1}"
        batch_group.add_nodes(node)
        if project_group is not None:
            project_group.add_nodes(node)
        runs.append(
            {
                "short_id": run_short,
                "name": node.label,
                "pk": node.pk,
                "exit_status": node.exit_status,
                # 同步降级=finished，异步=created/waiting（提交后立即返回，不等计算结束）
                "process_state": node.process_state.value if node.process_state else None,
            }
        )

    write_audit(db, user, "experiment.submit", "experiment", exp_short, after={"runs": len(runs)})
    result = {"batch_short_id": exp_short, "template": template["id"], "runs": runs, "count": len(runs)}
    if idem_key:
        _SUBMIT_CACHE[idem_key] = result
    return result


_SUBMIT_CACHE: dict[str, dict] = {}
