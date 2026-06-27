"""数据资产路由：目录、详情七页签、来源血缘、文件、相似项、评论、质量、比较。

PRD §6.9/§6.10/§6.13/§8.3，用例 TC-CAT-01..09 / TC-CMP / TC-JUDGE。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import (
    cursor_offset,
    get_judgement,
    get_quality,
    load_node_by_short_id,
    node_type_short,
    paginate,
    set_judgement,
    set_quality,
    short_id_of,
)
from ..auth import get_current_user, write_audit
from ..authz import authorize_short_id, visible_aiida_pks
from ..db import get_db
from ..models import User

router = APIRouter(tags=["data"])


def _data_summary(db: Session, node) -> dict:
    return {
        "short_id": short_id_of(db, node),
        "name": node.label or node_type_short(node),
        "type": node_type_short(node),
        "node_type": node.node_type,
        "quality": get_quality(node),
        "judgement": get_judgement(node),
        "creator": str(getattr(node.user, "email", "")) if node.user else None,
        "created": node.ctime.isoformat(),
        "pk": node.pk,
        "uuid": str(node.uuid),
        "is_data": True,
    }


@router.get("/data/catalog")
def catalog(
    cursor: str | None = None,
    limit: int = 50,
    type: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    from aiida.orm import Data, QueryBuilder

    # GAP-P0-006：列表在查询阶段按项目权限过滤（不先取全部再前端过滤）
    pks = visible_aiida_pks(db, user, "DAT")
    filters = {"id": {"in": pks}} if pks else {"id": -1}
    if type:
        filters["node_type"] = {"like": f"%{type}%"}
    builder = QueryBuilder().append(Data, filters=filters)
    items = [_data_summary(db, row[0]) for row in builder.iterall()]
    return paginate(items, cursor_offset(cursor), limit)


@router.get("/data/{short_id}")
def data_detail(short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    authorize_short_id(db, user, short_id)  # GAP-P0-006 统一对象授权
    node, _ = load_node_by_short_id(db, short_id)
    summary = _data_summary(db, node)
    summary.update(
        {
            "description": node.description or "",
            "attributes": dict(node.attributes) if hasattr(node, "attributes") else {},
            "extras": dict(node.extras),
        }
    )
    return summary


@router.get("/data/{short_id}/lineage")
def lineage(
    short_id: str,
    direction: str = "both",
    depth: int = 1,
    max_nodes: int = 100,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """来源与影响：可读因果链 + incoming/outgoing 节点 + LinkType 文案区分（GAP-P0-009）。

    direction: both|in|out；depth 默认 1 层（增量展开由前端逐层请求）；max_nodes 限制规模。
    """
    ensure_profile()
    authorize_short_id(db, user, short_id)
    node, _ = load_node_by_short_id(db, short_id)

    # LinkType → 用户文案（GAP-P0-009-02：CREATE 生成 / RETURN 引用返回 / INPUT 使用 / CALL 调用）
    def _link_text(link_type: str) -> str:
        lt = str(link_type).split(".")[-1] if "." in str(link_type) else str(link_type)
        return {
            "INPUT_CALC": "使用", "INPUT_WORK": "使用",
            "CREATE": "生成", "RETURN": "引用返回",
            "CALL_CALC": "调用", "CALL_WORK": "调用",
        }.get(lt, lt)

    def _refs(d: str) -> list[dict]:
        links = node.get_incoming() if d == "in" else node.get_outgoing()
        out = []
        for link in links.all():
            n = link.node
            out.append(
                {
                    "label": link.link_label,
                    "type": str(link.link_type),
                    "link_text": _link_text(str(link.link_type)),
                    "node": _data_summary(db, n),
                }
            )
            if len(out) >= max_nodes:
                break
        return out

    incoming = _refs("in") if direction in ("both", "in") else []
    outgoing = _refs("out") if direction in ("both", "out") else []
    # 可读因果链：来源侧关键节点 + LinkType 文案
    chain = []
    for link in node.get_incoming().all():
        n = link.node
        name = n.label or node_type_short(n)
        chain.append(f"{name} —{_link_text(str(link.link_type))}→ 当前")
        if len(chain) >= max_nodes:
            break
    return {
        "short_id": short_id,
        "depth": depth,
        "max_nodes": max_nodes,
        "causal_chain": chain,
        "incoming": incoming,
        "outgoing": outgoing,
    }


@router.get("/data/{short_id}/repository")
def repository(short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """文件树与 manifest（GAP-P0-008）。

    返回虚拟文件树（名称/大小/mime/hash），不暴露服务器路径。
    下载走独立令牌端点 POST /data/{id}/downloads + GET /downloads/{token}。
    """
    ensure_profile()
    authorize_short_id(db, user, short_id)
    node, _ = load_node_by_short_id(db, short_id)
    import hashlib
    import mimetypes

    files = []
    try:
        for key in node.base.repository.list_object_names():
            size = node.base.repository.get_object_size(key)
            content = node.base.repository.get_object_content(key)
            raw = content if isinstance(content, bytes) else (content.encode() if isinstance(content, str) else b"")
            files.append(
                {
                    "name": key,
                    "size": size,
                    "mime": mimetypes.guess_type(key)[0] or "application/octet-stream",
                    "hash": hashlib.sha256(raw).hexdigest(),
                    "download": {"endpoint": f"/api/workbench/data/{short_id}/downloads", "file_key": key},
                }
            )
    except Exception:  # noqa: BLE001  某些 Data 无 repository 内容
        pass
    return {"short_id": short_id, "files": files, "count": len(files)}


@router.get("/data/{short_id}/similar")
def similar(short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """相同 hash + 同系列（MVP：同 node_type 的近期节点）。"""
    ensure_profile()
    from aiida.orm import QueryBuilder

    authorize_short_id(db, user, short_id)
    node, _ = load_node_by_short_id(db, short_id)
    same_hash: list[dict] = []
    same_name: list[dict] = []  # 同名不同内容（GAP-P0-010-01）
    own_hash = None
    try:
        own_hash = node.get_hash()
    except Exception:  # noqa: BLE001
        pass
    own_label = node.label or ""
    if own_hash or own_label:
        qb = QueryBuilder().append(type(node), filters={"node_type": node.node_type})
        for (other,) in qb.iterall():
            if other.pk == node.pk:
                continue
            try:
                if own_hash and other.get_hash() == own_hash:
                    same_hash.append(_data_summary(db, other))
                elif (other.label or "") == own_label:
                    # 名称相同但 hash 不同 → 同名不同内容
                    same_name.append(_data_summary(db, other))
            except Exception:  # noqa: BLE001
                pass
    return {
        "short_id": short_id,
        "same_hash": same_hash,
        "series": [],  # 同系列修订（需修订流程产生，MVP 暂空）
        "cache_source": [],  # 缓存来源（后续阶段）
        "same_name": same_name,
        "note": "内容相同（same_hash）不等于来源相同；同名不同内容应创建同系列修订，绝不覆盖旧节点。",
    }


# ---- 评论（AiiDA 原生 comments）----


class CommentIn(BaseModel):
    content: str


@router.get("/data/{short_id}/comments")
def list_comments(short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    authorize_short_id(db, user, short_id)
    node, _ = load_node_by_short_id(db, short_id)
    comments = [
        {"content": c.content, "user": str(c.user.email) if c.user else "", "time": c.ctime.isoformat()}
        for c in node.base.comments.all()
    ]
    return {"items": comments, "count": len(comments)}


@router.post("/data/{short_id}/comments")
def add_comment(body: CommentIn, short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    authorize_short_id(db, user, short_id)
    node, _ = load_node_by_short_id(db, short_id)
    comment = node.base.comments.add(body.content)
    return {"content": comment.content, "time": comment.ctime.isoformat()}


# ---- 质量 / 判读（extras 命名空间）----


class StatusIn(BaseModel):
    status: str
    reason: str = ""


@router.put("/data/{short_id}/quality")
def set_quality_status(
    body: StatusIn, short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    ensure_profile()
    authorize_short_id(db, user, short_id)
    node, _ = load_node_by_short_id(db, short_id)
    before = get_quality(node)
    set_quality(node, body.status)
    write_audit(db, user, "quality.set", "data", short_id, before={"status": before}, after={"status": body.status})
    return {"short_id": short_id, "quality": body.status}


@router.put("/data/{short_id}/judgement")
def set_judgement_status(
    body: StatusIn, short_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    ensure_profile()
    authorize_short_id(db, user, short_id)
    node, _ = load_node_by_short_id(db, short_id)
    before = get_judgement(node)
    set_judgement(node, body.status, by=user.username)
    write_audit(db, user, "judgement.set", "data", short_id, before={"status": before}, after={"status": body.status})
    return {"short_id": short_id, "judgement": body.status}


# ---- 比较 ----


class CompareIn(BaseModel):
    short_ids: list[str]


@router.post("/data/compare")
def compare(body: CompareIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    nodes = []
    types = set()
    for sid in body.short_ids:
        authorize_short_id(db, user, sid)
        node, _ = load_node_by_short_id(db, sid)
        nodes.append(node)
        types.add(node.node_type)
    if len(types) > 1:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=errors.err(errors.NOT_FOUND, f"类型不兼容，无法比较: {types}"),
        )
    diffs = []
    for n in nodes:
        diffs.append({"short_id": short_id_of(db, n), "attributes": dict(n.attributes), "label": n.label})
    return {"compatible": True, "items": diffs}
