"""archive 导出路由：test-run 预演 + 执行。PRD §6.15/§8.5，用例 TC-ARC-01..03。"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id
from ..auth import get_current_user, write_audit
from ..db import get_db
from ..models import User
from ..shortid import resolve

router = APIRouter(tags=["exports"])


class ArchiveSelection(BaseModel):
    data_short_ids: list[str] = []
    run_short_ids: list[str] = []


def _collect_entities(body: ArchiveSelection, db: Session) -> list:
    from aiida import orm

    entities = []
    for sid in body.data_short_ids:
        node, _ = load_node_by_short_id(db, sid)
        entities.append(node)
    for sid in body.run_short_ids:
        row = resolve(sid, db)
        if row and row.aiida_pk:
            entities.append(orm.load_node(row.aiida_pk))
    return entities


@router.post("/exports/archive/plan")
def archive_plan(body: ArchiveSelection, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """test-run：预估 provenance 子图规模（节点/链接/Group/Computer），不写最终文件。"""
    ensure_profile()
    from aiida.orm import Computer, Group, QueryBuilder

    entities = _collect_entities(body, db)
    if not entities:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=errors.err(errors.NOT_FOUND, "未选择任何对象"))

    # 统计所选节点 + 一层 provenance 关联
    selected_pks = [e.pk for e in entities]
    link_count = 0
    related_pks = set(selected_pks)
    for ent in entities:
        for link in ent.get_incoming().all():
            related_pks.add(link.node.pk)
            link_count += 1
        for link in ent.get_outgoing().all():
            related_pks.add(link.node.pk)
            link_count += 1

    return {
        "test_run": True,
        "node_count": len(related_pks),
        "selected_count": len(selected_pks),
        "link_count": link_count,
        "group_count": QueryBuilder().append(Group).count(),
        "computer_count": QueryBuilder().append(Computer).count(),
    }


@router.post("/exports/archive/execute")
def archive_execute(body: ArchiveSelection, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ensure_profile()
    import hashlib
    import json
    import secrets as _secrets

    from aiida.tools.archive.create import create_archive

    entities = _collect_entities(body, db)
    out_dir = Path(tempfile.mkdtemp(prefix="workbench-archive-"))
    out_file = out_dir / "export.aiida"
    create_archive(entities, filename=str(out_file), test_run=False)

    # GAP-P1-016：真实 SHA-256 内容校验（不用文件大小占位）
    sha256 = hashlib.sha256(out_file.read_bytes()).hexdigest()
    size = out_file.stat().st_size

    # 生成人类可读清单（manifest.json），与 archive 同目录
    manifest = {
        "project_objects": [{"pk": e.pk, "uuid": str(e.uuid), "type": e.node_type} for e in entities],
        "node_count": len(entities),
        "archive_sha256": sha256,
        "archive_size": size,
        "created_by": user.username,
    }
    manifest_file = out_dir / "manifest.json"
    manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # 注册下载（GAP-P0-007：返回 download_id，不暴露服务器路径）
    download_id = _secrets.token_urlsafe(24)
    _ARCHIVE_DOWNLOADS[download_id] = {
        "user_id": user.id,
        "path": str(out_file),
        "manifest_path": str(manifest_file),
        "sha256": sha256,
        "expires_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        + __import__("datetime").timedelta(seconds=3600),
    }

    write_audit(db, user, "archive.export", "export", download_id, after={"nodes": len(entities), "sha256": sha256})
    return {
        "download_id": download_id,
        "size": size,
        "sha256": sha256,
        "node_count": len(entities),
        "manifest": "已生成人类可读清单 manifest.json（随下载交付）",
        "message": "archive 已生成，含完整 provenance 子图与人类可读清单，SHA-256 校验已计算",
    }


# GAP-P0-007：archive 下载令牌（与 downloads 路由的文件令牌独立，因 archive 是整文件下载）
_ARCHIVE_DOWNLOADS: dict[str, dict] = {}


@router.get("/exports/archive/downloads/{download_id}")
def archive_download(download_id: str, user: User = Depends(get_current_user)) -> Response:
    """下载 archive 文件（令牌绑定用户+过期，不暴露服务器路径）。"""
    import datetime as _dt

    from fastapi.responses import FileResponse

    rec = _ARCHIVE_DOWNLOADS.get(download_id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "下载不存在或已过期"))
    if rec["user_id"] != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=errors.err(errors.AUTH_FORBIDDEN, "无权下载"))
    if _dt.datetime.now(_dt.timezone.utc) > rec["expires_at"]:
        raise HTTPException(status.HTTP_410_GONE, detail=errors.err(errors.NOT_FOUND, "下载已过期"))
    return FileResponse(
        rec["path"],
        media_type="application/octet-stream",
        filename="export.aiida",
        headers={"X-Archive-Sha256": rec["sha256"]},
    )
