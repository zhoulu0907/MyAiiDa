"""archive 导入路由：plan 预演 + execute 正式导入。PRD §11.2（archive 导出的对称能力）。

- /imports/archive/plan：test_run 校验归档可被 aiida 解析，返回统计占位（防御性 getattr）。
- /imports/archive/execute：正式 import_archive，返回导入前后新增节点数。
仅 lead / data_admin 可执行。
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..auth import get_current_user, require_role, write_audit
from ..db import get_db
from ..models import User

router = APIRouter(tags=["imports"])


def _save_upload(file: UploadFile) -> Path:
    """将上传的 archive 落到临时文件，返回路径。"""
    suffix = Path(file.filename or "").suffix or ".aiida"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(file.file.read())
        return Path(tmp.name)


def _stats_from_archive(path: Path) -> dict:
    """尝试用 import_archive test_run 校验归档可解析。

    AiiDA 的 import_archive 不直接返回 ArchiveStats，test_run 仅做模拟导入；
    若模拟成功则视为可解析。任何字段都无法可靠提取时返回 None，由调用方降级。
    """
    from aiida.tools.archive.imports import import_archive

    import_archive(str(path), test_run=True)
    return {}


@router.post("/imports/archive/plan")
def archive_import_plan(
    file: UploadFile = File(...),
    user: User = Depends(require_role("lead", "data_admin")),
    db: Session = Depends(get_db),  # noqa: ARG001  仅用于校验 DB 与角色链
) -> dict:
    """plan：校验 .aiida 归档可被 aiida 识别（test_run 模拟导入）。"""
    ensure_profile()
    path = _save_upload(file)
    try:
        size_bytes = path.stat().st_size
        try:
            stats = _stats_from_archive(path)
            message = "归档可解析，已模拟导入（test_run）"
        except Exception as exc:  # noqa: BLE001  解析失败降级：仅返回文件大小
            stats = {}
            message = f"无法预解析归档：{exc}"
        return {
            "test_run": True,
            "node_count": stats.get("node_count"),
            "link_count": stats.get("link_count"),
            "group_count": stats.get("group_count"),
            "computer_count": stats.get("computer_count"),
            "user_count": stats.get("user_count"),
            "comment_count": stats.get("comment_count"),
            "log_count": stats.get("log_count"),
            "size_bytes": size_bytes,
            "message": message,
        }
    finally:
        path.unlink(missing_ok=True)


@router.post("/imports/archive/execute")
def archive_import_execute(
    file: UploadFile = File(...),
    merge_mode: str = Form("none"),
    user: User = Depends(require_role("lead", "data_admin")),
    db: Session = Depends(get_db),
) -> dict:
    """execute：正式 import_archive，返回导入前后新增节点数与统计。"""
    ensure_profile()
    from aiida import orm
    from aiida.tools.archive.imports import import_archive

    path = _save_upload(file)
    try:
        before = orm.QueryBuilder().append(orm.Node).count()
        group_pk = import_archive(str(path), test_run=False, create_group=True)
        after = orm.QueryBuilder().append(orm.Node).count()
        new_nodes = max(after - before, 0)

        report = {
            "new_nodes": new_nodes,
            "import_group_pk": group_pk,
            "merge_mode": merge_mode,
        }
        write_audit(
            db,
            user,
            action="archive.import",
            target_kind="import",
            target_id=str(path.name),
            after=report,
        )
        return {
            "imported": True,
            "report": report,
            "message": f"已导入归档，新增 {new_nodes} 个节点",
        }
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=errors.err(errors.AIIDA_NOT_READY, f"归档导入失败：{exc}"),
        ) from exc
    finally:
        path.unlink(missing_ok=True)
