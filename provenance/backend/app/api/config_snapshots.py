"""配置快照路由（PRD §4.9 / §7.4）。"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ConfigSnapshot
from app.schemas import ConfigSnapshotCreate
from app.services.hashing import content_hash
from app.services.serialize import serialize

router = APIRouter(tags=["config_snapshots"])


@router.post("/config-snapshots")
def create_config_snapshot(req: ConfigSnapshotCreate, db: Session = Depends(get_db)) -> dict:
    fields = {
        "hardware_topology": req.hardware_topology,
        "software_versions": req.software_versions,
        "control_parameters": req.control_parameters,
        "device_configs": req.device_configs,
        "environment_config": req.environment_config,
    }
    h = content_hash({k: v for k, v in fields.items() if v is not None})
    existing = db.execute(
        select(ConfigSnapshot).where(ConfigSnapshot.hash == h)
    ).scalar_one_or_none()
    if existing is not None:
        return serialize(existing)
    cs = ConfigSnapshot(
        config_snapshot_id=req.config_snapshot_id,
        snapshot_time=_parse(req.snapshot_time),
        hash=h,
        created_by=req.created_by,
        **{k: v for k, v in fields.items() if v is not None},
    )
    db.add(cs)
    db.commit()
    return serialize(cs)


@router.get("/config-snapshots/compare")
def compare_config_snapshots(
    left: str, right: str, db: Session = Depends(get_db)
) -> dict:
    a = db.execute(
        select(ConfigSnapshot).where(ConfigSnapshot.config_snapshot_id == left)
    ).scalar_one_or_none()
    b = db.execute(
        select(ConfigSnapshot).where(ConfigSnapshot.config_snapshot_id == right)
    ).scalar_one_or_none()
    if a is None or b is None:
        raise HTTPException(status_code=404, detail="config snapshot not found")
    out: dict = {}
    for key in ("hardware_topology", "software_versions", "control_parameters", "device_configs", "environment_config"):
        av = getattr(a, key) or {}
        bv = getattr(b, key) or {}
        keys = set(av) | set(bv)
        diff = {
            "added": {k: bv[k] for k in keys if k not in av},
            "removed": {k: av[k] for k in keys if k not in bv},
            "changed": {
                k: {"left": av[k], "right": bv[k]}
                for k in keys
                if k in av and k in bv and av[k] != bv[k]
            },
        }
        out[key] = diff
    return out


@router.get("/config-snapshots/{config_snapshot_id}")
def get_config_snapshot(config_snapshot_id: str, db: Session = Depends(get_db)) -> dict:
    cs = db.execute(
        select(ConfigSnapshot).where(ConfigSnapshot.config_snapshot_id == config_snapshot_id)
    ).scalar_one_or_none()
    if cs is None:
        raise HTTPException(status_code=404, detail="config snapshot not found")
    return serialize(cs)


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
