"""dump 路由：process / group 的可读交付物导出。

PRD §6.16/§8.5，用例 TC-DMP-01..02。
dump 是人类可读交付物（repository 文件 + attributes JSON），不等价于可恢复 provenance 的 archive。
aiida.tools.dump 在当前 aiida 版本不可用 → 降级为 tempfile + json 手写。
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id
from ..auth import get_current_user, write_audit
from ..db import get_db
from ..models import User

router = APIRouter(tags=["dumps"])

NOTE = "dump 是可读交付物，不等价于可恢复 provenance 的 archive"


class DumpBody(BaseModel):
    short_id: str
    kind: str = "process"  # process | group


def _load_group(short_id: str):
    from aiida.orm import Group, QueryBuilder

    row = QueryBuilder().append(Group, filters={"extras.workbench.short_id": short_id}).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "对象不存在"))
    return row[0]


def _dump_node(node, target_dir: Path) -> None:
    """把单个节点的 repository 文件 + attributes JSON 写到 target_dir。"""
    from aiida import orm

    node_dir = target_dir / f"node-{node.pk}"
    node_dir.mkdir(parents=True, exist_ok=True)

    # attributes / 基础元数据
    meta = {
        "pk": node.pk,
        "uuid": str(node.uuid),
        "node_type": node.node_type,
        "label": node.label,
    }
    try:
        meta["attributes"] = dict(node.attributes or {})
    except Exception:  # noqa: BLE001
        meta["attributes"] = None

    (node_dir / "attributes.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str))

    # repository 文件
    repo_dir = node_dir / "repository"
    repo_dir.mkdir(exist_ok=True)
    try:
        names = node.base.repository.list_object_names()
    except Exception:  # noqa: BLE001
        names = []
    for name in names:
        try:
            content = node.base.repository.get_object_content(name)
            (repo_dir / name).write_bytes(content if isinstance(content, bytes) else str(content).encode())
        except Exception:  # noqa: BLE001
            continue

    # ORM 类引用占位（避免未使用告警）
    assert orm is not None


@router.post("/dumps/plan")
def dumps_plan(
    body: DumpBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """预估将导出的对象数：process→输入/输出/元数据；group→成员数。"""
    ensure_profile()

    if body.kind == "group":
        group = _load_group(body.short_id)
        members = list(group.nodes)
        return {
            "kind": "group",
            "short_id": body.short_id,
            "count": len(members),
            "members": [m.pk for m in members],
        }

    if body.kind == "process":
        node, _ = load_node_by_short_id(db, body.short_id)
        inputs = [l.node.pk for l in node.get_incoming().all()]
        outputs = [l.node.pk for l in node.get_outgoing().all()]
        return {
            "kind": "process",
            "short_id": body.short_id,
            "count": 1 + len(inputs) + len(outputs),
            "inputs": inputs,
            "outputs": outputs,
        }

    raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "kind 必须为 process 或 group"))


@router.post("/dumps/execute")
def dumps_execute(
    body: DumpBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """生成 dump 到临时目录，返回路径。"""
    ensure_profile()

    out_dir = Path(tempfile.mkdtemp(prefix="workbench-dump-"))

    if body.kind == "group":
        group = _load_group(body.short_id)
        members = list(group.nodes)
        for member in members:
            _dump_node(member, out_dir)
        count = len(members)
    elif body.kind == "process":
        node, _ = load_node_by_short_id(db, body.short_id)
        _dump_node(node, out_dir)
        count = 1
    else:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "kind 必须为 process 或 group")
        )

    write_audit(db, user, "dump.execute", "dump", body.short_id, after={"kind": body.kind, "count": count, "path": str(out_dir)})
    return {"path": str(out_dir), "kind": body.kind, "count": count, "note": NOTE}
