"""方案库与表单 schema 路由。PRD §6.5/§8.2，用例 TC-TPL-01..03。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from .. import errors
from ..aiida_client import ensure_profile
from ..auth import get_current_user
from ..models import User
from ..templates_registry import TEMPLATES, get_template

router = APIRouter(tags=["templates"])


@router.get("/templates")
def list_templates(user: User = Depends(get_current_user)) -> dict:
    ensure_profile()
    items = [
        {
            "id": t["id"],
            "name": t["name"],
            "process_type": t["process_type"],
            "version": t["version"],
            "scenario": t["scenario"],
            "estimated_cost": t["estimated_cost"],
            "prerequisites": t["prerequisites"],
            "source": "内置示例",
        }
        for t in TEMPLATES
    ]
    return {"items": items, "count": len(items)}


@router.get("/templates/{template_id}/form-schema")
def form_schema(template_id: str, user: User = Depends(get_current_user)) -> dict:
    ensure_profile()
    template = get_template(template_id)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "方案不存在"))
    # 由 ProcessSpec/端口生成表单 schema（必填优先、分组折叠）
    fields = []
    for port in template["ports"]:
        field = {
            "name": port["name"],
            "label": port["label"],
            "type": port["type"],
            "widget": port["widget"],
            "required": port["required"],
            "group": "必填" if port["required"] else "高级",
        }
        if "fields" in port:
            field["fields"] = port["fields"]
        fields.append(field)
    # 模板版本固定：返回 schema 快照，已有实验不受模板升级影响
    return {"template_id": template["id"], "version": template["version"], "fields": fields}
