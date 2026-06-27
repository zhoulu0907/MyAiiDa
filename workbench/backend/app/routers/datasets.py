"""数据集与发布快照路由。PRD §6.11/§8.4，用例 TC-GRP-01..04。

数据集 = typed/普通 Group（extras workbench.kind=dataset）+ 业务元数据。
发布快照：固定成员 UUID + 节点 hash 清单（不可变，后续增删须新版本）。
"""

from __future__ import annotations

from fastapi import HTTPException, status
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id
from ..auth import get_current_user, write_audit
from ..db import get_db
from ..models import DatasetRelease, User
from ..shortid import register, resolve

router = APIRouter(tags=["datasets"])


class DatasetCreate(BaseModel):
    name: str
    purpose: str = ""
    quality_gate: str = ""
    member_short_ids: list[str] = []


@router.get("/datasets")
def list_datasets(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    from aiida.orm import Group, QueryBuilder

    builder = QueryBuilder().append(Group, filters={"extras.workbench.kind": "dataset"})
    items = []
    for (group,) in builder.iterall():
        wb = group.base.extras.get("workbench", {}) or {}
        items.append(
            {
                "short_id": wb.get("short_id"),
                "name": group.label,
                "purpose": wb.get("purpose", ""),
                "quality_gate": wb.get("quality_gate", ""),
                "members": group.count(),
                "type": wb.get("dataset_type", "project"),
            }
        )
    return {"items": items, "count": len(items)}


@router.post("/datasets")
def create_dataset(
    body: DatasetCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    from aiida import orm
    from aiida.orm import Group

    sid = register("GRP", db)
    group = Group(label=f"dataset-{sid}")
    group.store()
    group.base.extras.set(
        "workbench",
        {
            "kind": "dataset",
            "short_id": sid,
            "purpose": body.purpose,
            "quality_gate": body.quality_gate,
            "dataset_type": "project",
            "owner_id": user.id,
        },
    )

    added = []
    for member_sid in body.member_short_ids:
        node, _ = load_node_by_short_id(db, member_sid)
        group.add_nodes(node)
        added.append(member_sid)

    write_audit(db, user, "dataset.create", "dataset", sid, after={"name": body.name, "members": added})
    return {"short_id": sid, "name": body.name, "members": len(added)}


def _node_hash(node) -> str | None:
    """尽力获取节点内容 hash；不可得则返回 None（绝不臆造）。"""
    try:
        h = node.get_hash()
        return h
    except Exception:  # noqa: BLE001
        return None


@router.post("/datasets/{short_id}/releases")
def create_release(
    short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    from aiida.orm import Group, QueryBuilder

    row = QueryBuilder().append(Group, filters={"extras.workbench.short_id": short_id}).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "数据集不存在"))
    group = row[0]

    members = list(group.nodes)
    member_uuids = [str(m.uuid) for m in members]
    member_hashes = {str(m.uuid): _node_hash(m) for m in members}

    # 版本号 = 该数据集已有发布数 + 1
    version = db.query(DatasetRelease).filter(DatasetRelease.dataset_short_id == short_id).count() + 1

    release = DatasetRelease(
        dataset_short_id=short_id,
        version=version,
        member_uuids=member_uuids,
        member_hashes=member_hashes,
        selection_criteria={"source": "dataset", "count": len(members)},
        created_by=user.id,
        notes=f"发布快照 v{version}",
    )
    db.add(release)
    db.commit()
    db.refresh(release)

    write_audit(db, user, "dataset.release", "dataset", short_id, after={"version": version, "members": len(member_uuids)})
    return {
        "dataset_short_id": short_id,
        "version": version,
        "member_uuids": member_uuids,
        "member_hashes": member_hashes,
        "created_by": user.id,
    }
