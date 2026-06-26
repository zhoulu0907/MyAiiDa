"""参数集路由（PRD §4.9 / §7.4）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ParameterSet
from app.schemas import ParameterSetCreate
from app.services.hashing import content_hash
from app.services.serialize import serialize

router = APIRouter(tags=["parameter_sets"])


@router.post("/parameter-sets")
def create_parameter_set(req: ParameterSetCreate, db: Session = Depends(get_db)) -> dict:
    h = content_hash(req.parameters)
    existing = db.execute(select(ParameterSet).where(ParameterSet.hash == h)).scalar_one_or_none()
    if existing is not None:
        return serialize(existing)
    ps = ParameterSet(
        parameter_set_id=req.parameter_set_id,
        name=req.name,
        version=req.version,
        parameters=req.parameters,
        hash=h,
        created_by=req.created_by,
    )
    db.add(ps)
    db.commit()
    return serialize(ps)


@router.get("/parameter-sets/compare")
def compare_parameter_sets(
    left: str, right: str, db: Session = Depends(get_db)
) -> dict:
    a = db.execute(select(ParameterSet).where(ParameterSet.parameter_set_id == left)).scalar_one_or_none()
    b = db.execute(select(ParameterSet).where(ParameterSet.parameter_set_id == right)).scalar_one_or_none()
    if a is None or b is None:
        raise HTTPException(status_code=404, detail="parameter set not found")
    return _diff(a.parameters, b.parameters)


@router.get("/parameter-sets/{parameter_set_id}")
def get_parameter_set(parameter_set_id: str, db: Session = Depends(get_db)) -> dict:
    ps = db.execute(
        select(ParameterSet).where(ParameterSet.parameter_set_id == parameter_set_id)
    ).scalar_one_or_none()
    if ps is None:
        raise HTTPException(status_code=404, detail="parameter set not found")
    return serialize(ps)


def _diff(left: dict, right: dict) -> dict:
    keys = set(left) | set(right)
    return {
        "added": {k: right[k] for k in keys if k not in left},
        "removed": {k: left[k] for k in keys if k not in right},
        "changed": {
            k: {"left": left[k], "right": right[k]}
            for k in keys
            if k in left and k in right and left[k] != right[k]
        },
    }
