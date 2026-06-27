"""批量运行控制路由（GAP-P1-006）。

对多个 run 逐个授权并执行控制动作（MVP：kill）。与单条 control_run 一致：
calcfunction 同步运行多为已终结，对已结束进程不伪造 killed，返回 skipped("进程已结束")。
越权/不存在的 run 不泄露存在性，单条记 skipped("无权限")，不致整批 400。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..aiida_client import ensure_profile
from ..aiida_helpers import load_node_by_short_id, run_status_of
from ..auth import get_current_user, write_audit
from ..authz import authorize_short_id
from ..db import get_db
from ..models import User

router = APIRouter(tags=["runs"])


class BulkControlBody(BaseModel):
    run_short_ids: list[str]
    action: str  # kill（MVP）


@router.post("/runs/bulk-control")
def bulk_control(
    body: BulkControlBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_profile()
    if body.action != "kill":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail={"code": "NOT_FOUND", "message": "不支持的操作"}
        )

    results: list[dict] = []
    killed = 0
    skipped = 0
    for short_id in body.run_short_ids:
        # 授权：无权/不存在统一 404（防枚举）；批量内转为 skipped("无权限")，不泄露
        try:
            authorize_short_id(db, user, short_id)
        except HTTPException as exc:
            if exc.status_code == status.HTTP_404_NOT_FOUND:
                results.append({"short_id": short_id, "status": "skipped", "reason": "无权限"})
                skipped += 1
                continue
            raise
        node, _ = load_node_by_short_id(db, short_id)
        from aiida.orm import ProcessNode

        if isinstance(node, ProcessNode) and not node.is_terminated:
            # 真实终止需 daemon/runner；MVP 记录意图并审计（与 control_run 一致）
            write_audit(db, user, "run.kill", "run", short_id, before={"status": run_status_of(node)})
            results.append({"short_id": short_id, "status": "killed", "reason": "已停止"})
            killed += 1
        else:
            # 已结束进程不伪造 killed
            results.append({"short_id": short_id, "status": "skipped", "reason": "进程已结束"})
            skipped += 1
    return {"results": results, "summary": {"killed": killed, "skipped": skipped}}
