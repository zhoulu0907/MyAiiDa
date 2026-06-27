"""数据导入路由。PRD §6.12/§8.5，用例 TC-IMP-01..08。

统一向导：上传文件 → 类型识别(候选) → 去重检测 → 入库 → 注册短编号。
MVP：.cif → CifData，其余 → SinglefileData；相同内容 hash 检测重复。
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..auth import get_current_user
from ..db import get_db
from ..models import User
from ..shortid import register

router = APIRouter(tags=["imports"])


def _candidate_types(filename: str) -> list[str]:
    """按扩展名给候选类型（置信度由高到低）；扩展名仅作候选，不决定类型。"""
    suffix = Path(filename).suffix.lower()
    if suffix in (".cif", ".xyz", ".poscar", ".vasp"):
        return ["StructureData", "CifData", "SinglefileData"]
    return ["SinglefileData"]


def _content_hash(node) -> str | None:
    """文件类节点的内容 sha256（与文件名无关，避免 filename 影响 dedup）。"""
    import hashlib

    try:
        content = node.get_content()
    except Exception:  # noqa: BLE001
        return None
    if isinstance(content, str):
        content = content.encode()
    return hashlib.sha256(content).hexdigest()


def _find_duplicate(stored_node):
    """在已存储的同类型节点中按内容 hash 查找重复。返回 (duplicate|None, own_hash)。"""
    from aiida.orm import QueryBuilder

    own = _content_hash(stored_node)
    if own is None:
        try:
            own = stored_node.get_hash()
        except Exception:  # noqa: BLE001
            return None, None
    if own is None:
        return None, None

    for (other,) in QueryBuilder(limit=200).append(stored_node.__class__).iterall():
        if other.pk == stored_node.pk:
            continue
        try:
            other_hash = _content_hash(other) or other.get_hash()
            if other_hash == own:
                return other, own
        except Exception:  # noqa: BLE001
            continue
    return None, own


@router.post("/imports")
def import_data(
    file: UploadFile = File(...),
    confirmed_type: str = Form("SinglefileData"),
    source_uri: str = Form(""),
    license: str = Form(""),  # noqa: A002
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    from aiida import orm

    candidates = _candidate_types(file.filename or "")
    # 用户确认的类型优先；无法识别/未确认则降级 SinglefileData
    chosen = confirmed_type if confirmed_type in candidates else "SinglefileData"

    # 写临时文件
    suffix = Path(file.filename or "").suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(file.file.read())
        tmp_path = tmp.name

    try:
        if chosen == "StructureData":
            try:
                from ase.io import read as ase_read

                atoms = ase_read(tmp_path)
                node = orm.StructureData(ase=atoms)
            except Exception:  # noqa: BLE001  解析失败降级 SinglefileData
                node = orm.SinglefileData(file=tmp_path)
                chosen = "SinglefileData"
        elif chosen == "CifData":
            try:
                node = orm.CifData(file=tmp_path)
            except Exception:  # noqa: BLE001  解析失败降级
                node = orm.SinglefileData(file=tmp_path)
                chosen = "SinglefileData"
        else:
            node = orm.SinglefileData(file=tmp_path)
        node.label = Path(file.filename or "imported").stem

        # 入库（unstored 节点 get_hash 为 None，需先 store 才能比对内容 hash）
        node.store()

        # 去重检测：在已存同类型节点中按 hash 查找；命中则推荐复用已有节点
        duplicate, own_hash = _find_duplicate(node)
        if duplicate is not None:
            from ..aiida_helpers import short_id_of

            dup_sid = short_id_of(db, duplicate) or register("DAT", db, aiida_pk=duplicate.pk, aiida_uuid=str(duplicate.uuid))
            return {
                "operation_id": None,
                "dedup": "完全相同",
                "reused_short_id": dup_sid,
                "message": "检测到内容完全相同的已有节点，已推荐复用",
                "type": chosen,
            }

        if source_uri or license:
            node.base.extras.set("source", {"uri": source_uri, "license": license})
        short = register("DAT", db, aiida_pk=node.pk, aiida_uuid=str(node.uuid))
        return {
            "operation_id": short,
            "dedup": "无重复",
            "short_id": short,
            "type": chosen,
            "candidates": candidates,
            "hash": own_hash,
            "message": f"已作为 {chosen} 导入",
        }
    finally:
        Path(tmp_path).unlink(missing_ok=True)
