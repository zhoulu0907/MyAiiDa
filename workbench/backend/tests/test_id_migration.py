"""TC-MVP-ID-002/003：编号迁移（旧 EXP→BAT、GRP→DST）。"""

from __future__ import annotations


def test_migrate_legacy_exp_to_bat(lead_client, db_session):
    """旧 EXP 批次迁移为 BAT，旧 EXP 作 alias。"""
    from aiida.orm import Group
    from app.shortid import register
    from app.models import ShortIdIndex
    from app.id_migration import migrate_legacy_ids, resolve_alias

    # 造一个旧 EXP 批次（Group with workbench.exp_short_id）
    g = Group(label="legacy-batch-test")
    g.store()
    g.base.extras.set("workbench", {"kind": "batch", "exp_short_id": "EXP-old-001"})
    old_exp = register("EXP", db_session, aiida_pk=g.pk, aiida_uuid=str(g.uuid))
    db_session.commit()

    stats = migrate_legacy_ids(db_session)
    assert old_exp in stats["exp_to_bat"]
    new_bat = stats["exp_to_bat"][old_exp]
    assert new_bat.startswith("BAT-")

    # alias 解析
    resolved = resolve_alias(db_session, old_exp)
    assert resolved == new_bat


def test_migrate_legacy_grp_to_dst(lead_client, db_session):
    """旧 GRP 数据集迁移为 DST。"""
    from aiida.orm import Group
    from app.shortid import register
    from app.id_migration import migrate_legacy_ids, resolve_alias

    g = Group(label="legacy-dataset-test")
    g.store()
    g.base.extras.set("workbench", {"kind": "dataset", "short_id": "GRP-old-001"})
    old_grp = register("GRP", db_session, aiida_pk=g.pk, aiida_uuid=str(g.uuid))
    db_session.commit()

    stats = migrate_legacy_ids(db_session)
    assert old_grp in stats["grp_to_dst"]
    new_dst = stats["grp_to_dst"][old_grp]
    assert new_dst.startswith("DST-")

    resolved = resolve_alias(db_session, old_grp)
    assert resolved == new_dst
