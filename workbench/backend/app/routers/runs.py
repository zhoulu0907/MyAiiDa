"""运行详情与控制路由。PRD §6.8/§8.2，用例 TC-BAT-05..08。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id, node_ref, node_type_short, run_status_of, short_id_of
from ..auth import get_current_user, write_audit
from ..authz import authorize_short_id
from ..db import get_db
from ..models import Project, User

router = APIRouter(tags=["runs"])

# exit_status -> 面向人的诊断（diagnostic_rules 的 MVP 内置版）
_DIAGNOSIS = {
    None: {"reason": "运行正常完成", "impact": "无", "action": "查看结果并判读"},
    0: {"reason": "运行正常完成", "impact": "无", "action": "查看结果并判读"},
    307: {"reason": "输入数据不完整或不兼容", "impact": "本次运行无有效输出", "action": "检查输入结构与参数"},
}
_DEFAULT_FAIL = {
    "reason": "运行异常退出（演示用人为异常）",
    "impact": "本次运行未产生结果",
    "action": "克隆并修改参数后重试",
}


@router.get("/runs/{run_short_id}")
def run_detail(run_short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    from aiida.orm import ProcessNode

    node, _ = load_node_by_short_id(db, run_short_id)
    if not isinstance(node, ProcessNode):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "非运行节点"))

    status_value = run_status_of(node)
    failed = node.is_failed

    # 输入输出引用（provenance links）—— node.inputs/outputs 用 for-label 迭代
    inputs = []
    for label in node.inputs:
        v = getattr(node.inputs, label)
        inputs.append({"name": label, "ref": {"pk": v.pk, "type": node_type_short(v), "short_id": short_id_of(db, v)}})
    outputs = []
    for label in node.outputs:
        v = getattr(node.outputs, label)
        outputs.append({"name": label, "ref": {"pk": v.pk, "type": node_type_short(v), "short_id": short_id_of(db, v)}})

    diagnosis = None
    if failed:
        diag = _DIAGNOSIS.get(node.exit_status, _DEFAULT_FAIL)
        diagnosis = {
            "stage": node.label or "执行",
            "reason": diag["reason"],
            "impact": diag["impact"],
            "action": diag["action"],
            "exit_status": node.exit_status,
        }

    return {
        "short_id": run_short_id,
        "name": node.label or node.process_type or "运行",
        "status": status_value,
        "exit_status": node.exit_status,
        "is_failed": failed,
        "timeline": [
            {"step": "提交", "time": node.ctime.isoformat()},
            {"step": "状态", "time": node.mtime.isoformat(), "value": status_value},
        ],
        "inputs": inputs,
        "outputs": outputs,
        "diagnosis": diagnosis,
        # 技术详情（折叠区）
        "technical": {"process_state": str(node.process_state), "process_type": node.process_type, "pk": node.pk},
    }


class ControlAction(BaseModel):
    action: str  # kill（MVP；pause/continue 后续阶段）


@router.post("/runs/{run_short_id}/control")
def control_run(
    run_short_id: str,
    body: ControlAction,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    authorize_short_id(db, user, run_short_id)  # GAP-P0-006：控制也走对象授权
    from aiida.orm import ProcessNode

    node, _ = load_node_by_short_id(db, run_short_id)
    if not isinstance(node, ProcessNode):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "非运行节点"))

    if body.action == "kill":
        # GAP-P0-005：已结束进程不伪造 killed，返回当前终态+不可操作原因
        if node.is_terminated:
            write_audit(db, user, "run.kill", "run", run_short_id, before={"status": run_status_of(node)}, after={"result": "skipped", "reason": "进程已结束"})
            return {"short_id": run_short_id, "action": "kill", "result": "skipped", "reason": "进程已结束", "status": run_status_of(node)}
        # 运行中：调用真实 AiiDA process control 终止（需 broker；无 broker 的 dev 环境降级）
        from aiida import get_profile

        has_broker = get_profile().process_control_backend == "core.rabbitmq"
        if has_broker:
            from aiida.engine.processes.control import kill_processes

            try:
                kill_processes([node.pk], timeout=5)
            except Exception as e:  # noqa: BLE001  控制失败保持原状态并显示原因
                write_audit(db, user, "run.kill", "run", run_short_id, before={"status": run_status_of(node)}, after={"result": "failed", "reason": str(e)})
                raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=errors.err(errors.NOT_FOUND, f"终止失败：{e}"))
            after = run_status_of(node)
            write_audit(db, user, "run.kill", "run", run_short_id, before={"status": run_status_of(node)}, after={"result": "killed", "status": after})
            return {"short_id": run_short_id, "action": "kill", "result": "killed", "status": after}
        # 无 broker（dev sqlite 环境）：calcfunction 同步已多为终结，运行中无法真实 kill
        write_audit(db, user, "run.kill", "run", run_short_id, before={"status": run_status_of(node)}, after={"result": "degraded", "reason": "无 broker，未真实终止"})
        return {"short_id": run_short_id, "action": "kill", "result": "degraded", "reason": "当前环境无 RabbitMQ broker，未真实终止进程", "status": run_status_of(node)}
    raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "不支持的操作"))


class CloneInput(BaseModel):
    parameter_overrides: dict = {}
    name: str | None = None


@router.post("/runs/{run_short_id}/clone")
def clone_run(
    run_short_id: str,
    body: CloneInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """克隆并重跑：复用原输入，按 overrides 修改参数；保留两次运行关系（克隆来源记 extras）。"""
    ensure_profile()
    from aiida import orm
    from aiida.orm import ProcessNode

    node, _ = load_node_by_short_id(db, run_short_id)
    if not isinstance(node, ProcessNode):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "非运行节点"))

    # 推断原模板与输入（通过 process_type 匹配模板）
    from ..templates_registry import TEMPLATES, run_template

    template = next(
        (t for t in TEMPLATES if t["entry_point"].split(".")[-1] in (node.process_type or "")),
        TEMPLATES[0],
    )

    # 重构输入：data 节点 + parameters（node.inputs 用 for-label 迭代，勿用 .get/.items）
    structure_input = None
    params: dict = {}
    for label in node.inputs:
        inp_node = getattr(node.inputs, label)
        if label == "parameters":
            params = dict(inp_node.get_dict())
        elif structure_input is None:
            structure_input = inp_node
    params.update(body.parameter_overrides)

    data_port = template["ports"][0]["name"]
    outputs, new_node = run_template(template["id"], {data_port: structure_input, "parameters": params})
    new_short = register_clone(db, new_node)
    new_node.label = body.name or f"{node.label}（克隆）" if node.label else "克隆运行"
    # 记录克隆关系（extras 嵌套）
    lab = dict(new_node.extras.get("lab") or {})
    lab["cloned_from"] = run_short_id
    new_node.base.extras.set("lab", lab)

    write_audit(db, user, "run.clone", "run", new_short, after={"cloned_from": run_short_id})
    return {"short_id": new_short, "cloned_from": run_short_id, "pk": new_node.pk, "exit_status": new_node.exit_status}


def register_clone(db: Session, node) -> str:
    from ..shortid import register

    return register("RUN", db, aiida_pk=node.pk, aiida_uuid=str(node.uuid))
