"""编号迁移服务（TC-MVP-ID-002/003）。

旧 EXP-* 实际指向批次 → 迁移为 BAT-*，旧 EXP 作 legacy alias。
旧 GRP-* 数据集 → 迁移为 DST-*，旧 GRP 作 legacy alias。
不修改 AiiDA UUID/PK，只重建业务索引映射。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from .models import ShortIdIndex


def migrate_legacy_ids(db: Session) -> dict:
    """迁移旧 EXP(批次)→BAT 和 GRP(数据集)→DST，保留旧短编号为 alias。

    返回 {exp_to_bat: {old_exp: new_bat}, grp_to_dst: {old_grp: new_dst}}。
    幂等：已迁移的跳过。
    """
    from .shortid import register

    stats = {"exp_to_bat": {}, "grp_to_dst": {}}

    # 旧 EXP 指向批次的：EXP kind 的 ShortIdIndex 中，那些实际是 batch Group 的
    # 判据：aiida_pk 对应的 aiida 节点是 Group 且 extras.workbench.kind==batch
    # MVP 简化：所有旧 EXP（aiida_pk 不为 None 且 kind==EXP）迁移为 BAT alias
    from aiida.orm import Group, QueryBuilder

    for row in db.query(ShortIdIndex).filter(ShortIdIndex.kind == "EXP").all():
        if row.aiida_pk is None:
            continue
        # 检查是否是 batch Group（旧批次用 Group extras workbench.exp_short_id）
        is_batch = False
        try:
            g = QueryBuilder().append(Group, filters={"id": row.aiida_pk}).first()
            if g:
                wb = g[0].base.extras.get("workbench", {}) or {}
                is_batch = wb.get("kind") == "batch" or "exp_short_id" in wb
        except Exception:  # noqa: BLE001
            pass
        if not is_batch:
            continue  # 新 EXP（实验）不迁移
        old_exp = row.short_id
        # 生成 BAT alias（指向同一 aiida_pk）
        new_bat = register("BAT", db, aiida_pk=row.aiida_pk, aiida_uuid=row.aiida_uuid, project_id=row.project_id)
        # 旧 EXP 标记为 legacy alias
        row.kind = "EXP_LEGACY"  # 保留行但不作为有效 EXP
        stats["exp_to_bat"][old_exp] = new_bat

    # 旧 GRP 数据集 → DST alias
    for row in db.query(ShortIdIndex).filter(ShortIdIndex.kind == "GRP").all():
        if row.aiida_pk is None:
            continue
        old_grp = row.short_id
        new_dst = register("DST", db, aiida_pk=row.aiida_pk, aiida_uuid=row.aiida_uuid, project_id=row.project_id)
        row.kind = "GRP_LEGACY"
        stats["grp_to_dst"][old_grp] = new_dst

    db.commit()
    return stats


def resolve_alias(db: Session, short_id: str) -> str | None:
    """旧短编号 alias → 新短编号；非 alias 返回原值，不存在返回 None。"""
    row = db.query(ShortIdIndex).filter(ShortIdIndex.short_id == short_id).first()
    if row is None:
        return None
    if row.kind in ("EXP_LEGACY", "GRP_LEGACY"):
        # 找同 aiida_pk 的新编号
        new = db.query(ShortIdIndex).filter(
            ShortIdIndex.aiida_pk == row.aiida_pk,
            ShortIdIndex.kind.in_(["BAT", "DST"]),
        ).first()
        return new.short_id if new else short_id
    return short_id
