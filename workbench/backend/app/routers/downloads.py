"""下载令牌路由（GAP-P0-007：文件下载不暴露服务器路径，令牌绑定权限）。

POST /data/{short_id}/downloads：创建令牌（绑定用户+对象+文件+过期）
GET  /downloads/{token}：流式下载，再次校验令牌与用户

不返回任何服务器临时目录、repository 物理路径或 transport 路径。
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import errors
from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id
from ..auth import get_current_user
from ..authz import authorize_short_id
from ..db import get_db
from ..models import User

router = APIRouter(tags=["downloads"])

_EXPIRES_SECONDS = 600
# 模块级令牌存储（MVP 内存；生产应持久化到业务库，支持多实例）
_TOKENS: dict[str, dict] = {}


class DownloadCreate(BaseModel):
    file_key: str
    kind: str = "repository"  # repository | archive


@router.post("/data/{short_id}/downloads")
def create_download(
    body: DownloadCreate,
    short_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    authorize_short_id(db, user, short_id)  # GAP-P0-006：下载也走对象授权
    token = secrets.token_urlsafe(24)
    _TOKENS[token] = {
        "user_id": user.id,
        "short_id": short_id,
        "file_key": body.file_key,
        "kind": body.kind,
        "expires_at": datetime.now(timezone.utc) + timedelta(seconds=_EXPIRES_SECONDS),
    }
    return {"download_id": token, "expires_in": _EXPIRES_SECONDS}


@router.get("/downloads/{token}")
def fetch_download(token: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    ensure_profile()
    rec = _TOKENS.get(token)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "下载不存在或已过期"))
    if rec["user_id"] != user.id:
        # 令牌绑定权限：他人/匿名不可用（防枚举统一 404）
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "下载不存在或已过期"))
    if datetime.now(timezone.utc) > rec["expires_at"]:
        _TOKENS.pop(token, None)
        raise HTTPException(status.HTTP_410_GONE, detail=errors.err(errors.NOT_FOUND, "下载令牌已过期"))

    # 再次校验对象授权（防止令牌签发后被撤销权限）
    authorize_short_id(db, user, rec["short_id"])
    node, _ = load_node_by_short_id(db, rec["short_id"])
    try:
        content = node.base.repository.get_object_content(rec["file_key"])
    except Exception:  # noqa: BLE001
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=errors.err(errors.NOT_FOUND, "文件不存在"))
    raw = content if isinstance(content, bytes) else (content.encode() if isinstance(content, str) else b"")

    import mimetypes
    from urllib.parse import quote

    mime = mimetypes.guess_type(rec["file_key"])[0] or "application/octet-stream"
    filename = quote(rec["file_key"])
    return Response(
        content=raw,
        media_type=mime,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )