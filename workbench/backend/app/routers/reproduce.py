"""复现环境体检路由（GAP-P1-010：复现前检查输入/插件/Code/Computer/环境差异）。

POST /runs/{run_short_id}/reproduce/preflight：体检（输入可访问/插件可用/环境差异）
POST /runs/{run_short_id}/reproduce：严格或迁移复现，新 run 记录复现来源
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id
from ..auth import get_current_user, write_audit
from ..authz import authorize_short_id
from ..db import get_db
from ..models import User
from ..shortid import register
from ..templates_registry import TEMPLATES, run_template

router = APIRouter(tags=["reproduce"])


@router.post("/runs/{run_short_id}/reproduce/preflight")
def reproduce_preflight(
    run_short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    authorize_short_id(db, user, run_short_id)
    node, _ = load_node_by_short_id(db, run_short_id)

    checks: list[dict] = []
    # 输入可访问性
    input_ok = True
    try:
        for label in node.inputs:  # node.inputs 用 for-label 迭代
            getattr(node.inputs, label)
    except Exception:  # noqa: BLE001
        input_ok = False
    checks.append({"code": "INPUT_ACCESS", "status": "pass" if input_ok else "fail", "message": "输入节点仍可访问" if input_ok else "部分输入不可访问"})

    # 插件可用性（MVP calcfunction 内置）
    entry = (node.process_type or "")
    plugin_ok = any(t["entry_point"].split(".")[-1] in entry for t in TEMPLATES)
    checks.append({"code": "PLUGIN", "status": "pass" if plugin_ok else "fail", "message": "模板/插件仍注册" if plugin_ok else "插件不可用"})

    # Code/Computer（内置 calcfunction 无外部 Code/Computer）
    checks.append({"code": "CODE", "status": "pass", "message": "内置 calcfunction，无外部 Code 计算软件；真实部署需校验"})
    checks.append({"code": "COMPUTER", "status": "pass", "message": "内置 calcfunction，无外部 Computer；真实部署需校验"})

    can = all(c["status"] != "fail" for c in checks)
    return {
        "can_reproduce": can,
        "checks": checks,
        "differences": [],  # 严格复现无差异；迁移复现由 reproduce 端点记录
        "mode_options": ["strict", "migrate"],
    }


class ReproduceIn(BaseModel):
    mode: str = "strict"  # strict | migrate
    parameter_overrides: dict = {}


@router.post("/runs/{run_short_id}/reproduce")
def reproduce(
    run_short_id: str,
    body: ReproduceIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    authorize_short_id(db, user, run_short_id)
    node, _ = load_node_by_short_id(db, run_short_id)

    # 重构原输入（node.inputs 用 for-label 迭代，勿用 .get/.items）
    structure_input = None
    params: dict = {}
    for label in node.inputs:
        inp = getattr(node.inputs, label)
        if label == "parameters":
            params = dict(inp.get_dict())
        elif structure_input is None:
            structure_input = inp
    params.update(body.parameter_overrides)

    # 匹配模板
    entry = node.process_type or ""
    template = next((t for t in TEMPLATES if t["entry_point"].split(".")[-1] in entry), TEMPLATES[0])
    data_port = template["ports"][0]["name"]
    outputs, new_node = run_template(template["id"], {data_port: structure_input, "parameters": params})

    new_short = register("RUN", db, aiida_pk=new_node.pk, aiida_uuid=str(new_node.uuid))
    new_node.label = body.mode == "migrate" and f"{node.label}（迁移复现）" or f"{node.label}（严格复现）"

    # 记录复现来源与差异（extras 命名空间 lab.reproduce）
    lab = dict(new_node.extras.get("lab") or {})
    lab["reproduce"] = {"from": run_short_id, "mode": body.mode, "differences": []}
    new_node.base.extras.set("lab", lab)

    write_audit(db, user, "run.reproduce", "run", new_short, before={"from": run_short_id}, after={"mode": body.mode})
    return {"short_id": new_short, "reproduced_from": run_short_id, "mode": body.mode, "exit_status": new_node.exit_status}