"""全局结构化搜索路由（GAP-P1-013 / PRD §9.3）。

受控 DSL → 安全 QueryBuilder：仅认白名单键（项目/类型/状态/创建者/本周），
解析为结构化条件并编译为受限 QueryBuilder。绝不 eval/exec 任意表达式——
含危险符号（import/eval/exec/__/括号 等）的 query 一律 400 受控校验错误。

项目可见性始终经 visible_aiida_pks 兜底（非管理员看不到非成员项目）。
"""

from __future__ import annotations

import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..auth import get_current_user
from ..authz import visible_aiida_pks
from ..db import get_db
from ..models import Project, ShortIdIndex, User
from ..routers.data import _data_summary

router = APIRouter(tags=["search"])

# 受控 DSL 校验错误码（不修改 errors.py：err() 接受任意 code 字符串）
SEARCH_INVALID_DSL = "SEARCH_INVALID_DSL"

# 白名单键（中文 → 解析结果字段名）
_KEY_MAP = {
    "项目": "project",
    "类型": "node_type",
    "状态": "status",
    "创建者": "creator",
}
_KEY_RE = re.compile(r"(项目|类型|状态|创建者):(\S+)")
_THIS_WEEK_RE = re.compile(r"(?:^|\s)本周(?:\s|$)")

# 危险符号/关键字：出现即拒绝（防 Python/QueryBuilder 注入）。
# import/eval/exec 用词边界匹配（不误伤 important/evaluation/executive）；
# __ 与括号/分号为结构性符号，按字面匹配。
_DANGEROUS_RE = re.compile(r"\b(?:import|eval|exec)\b|__|[(){};]")


class SearchIn(BaseModel):
    query: str


def _validate(query: str) -> None:
    """受控校验：含危险符号即 400，绝不进入解析。"""
    if _DANGEROUS_RE.search(query):
        msg = "受控 DSL 校验失败：query 含禁止符号/关键字"
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(SEARCH_INVALID_DSL, msg))


def parse_query(query: str) -> dict:
    """解析受控 DSL 为结构化条件（仅白名单键；不调 eval/exec）。

    :return: ``{project, node_type, status, creator, this_week}``，缺省 None/False。
    """
    parsed: dict = {"project": None, "node_type": None, "status": None, "creator": None, "this_week": False}
    for key, value in _KEY_RE.findall(query):
        parsed[_KEY_MAP[key]] = value
    if _THIS_WEEK_RE.search(query):
        parsed["this_week"] = True
    return parsed


def _scoped_pks(db: Session, user: User, parsed: dict) -> list[int]:
    """权限可见（visible_aiida_pks）+ 可选项目收窄后的 aiida_pk 列表。"""
    visible = set(visible_aiida_pks(db, user, "DAT"))
    project = parsed.get("project")
    if not project:
        return sorted(visible)
    # 项目: 可按 short_id 或 name 命中；不存在 → 无结果（不泄露存在性）
    proj = db.query(Project).filter((Project.short_id == project) | (Project.name == project)).first()
    if proj is None:
        return []
    scoped = {
        r.aiida_pk
        for r in db.query(ShortIdIndex)
        .filter(
            ShortIdIndex.kind == "DAT",
            ShortIdIndex.project_id == proj.id,
            ShortIdIndex.aiida_pk.isnot(None),
        )
        .all()
    }
    # 交集：可见性由 visible_aiida_pks 兜底（非管理员看不到非成员项目）
    return sorted(visible & scoped)


@router.post("/search")
def search(body: SearchIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """受控全局搜索：解析 DSL → 编译受限 QueryBuilder → 返回解析条件与结果。"""
    ensure_profile()
    _validate(body.query)
    parsed = parse_query(body.query)

    from aiida.common import timezone
    from aiida.orm import Data, QueryBuilder
    from aiida.orm import User as AiidaUser

    pks = _scoped_pks(db, user, parsed)
    filters: dict = {"id": {"in": pks}} if pks else {"id": -1}
    if parsed["node_type"]:
        filters["node_type"] = {"like": f"%{parsed['node_type']}%"}
    if parsed["this_week"]:
        filters["ctime"] = {">=": timezone.now() - timedelta(days=7)}

    builder = QueryBuilder().append(Data, filters=filters, tag="data")
    if parsed["creator"]:
        # 创建者 email：经 User join 约束（INNER JOIN，仅留 creator 命中的 Data）
        builder.append(AiidaUser, with_node="data", filters={"email": {"like": f"%{parsed['creator']}%"}})

    items = [_data_summary(db, row[0]) for row in builder.iterall()]
    return {"parsed": parsed, "items": items, "count": len(items)}
