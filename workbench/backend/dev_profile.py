"""开发/手动测试用后端启动入口（持久化数据）。

与 e2e_profile 不同：数据存于 workbench/dev-data/（持久，重启不丢），
首次启动自动初始化 profile + 种子用户；后续启动复用已有数据。
不触碰用户真实 AiiDA profile。

启动：PYTHONPATH=. ../../.venv/bin/python -m dev_profile
访问：后端 http://localhost:8000 ，前端 http://localhost:5174
账号：researcher1/pw-researcher1、lead1/pw-lead1、admin1/pw-admin1
"""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
WORKBENCH_DIR = BACKEND_DIR.parent
DEV_DATA = WORKBENCH_DIR / "dev-data"
DEV_DATA.mkdir(parents=True, exist_ok=True)

# 业务读模型库（持久）
os.environ["WORKBENCH_DATABASE_URL"] = f"sqlite:///{DEV_DATA / 'readmodels.db'}"


def _setup() -> None:
    import aiida.storage.sqlite_dos.backend as _backend

    _orig = _backend.create_sqla_engine

    def _engine(path, **kwargs):
        kwargs.setdefault("connect_args", {})["check_same_thread"] = False
        return _orig(path, **kwargs)

    _backend.create_sqla_engine = _engine

    from aiida.manage.configuration import Profile
    from aiida.orm import User
    from aiida.storage.sqlite_dos.backend import SqliteDosStorage
    from aiida import load_profile
    from aiida.manage.manager import get_manager
    from sqlalchemy.orm import scoped_session, sessionmaker

    storage_dir = str(DEV_DATA / "sqlite_dos")
    profile = Profile(
        "workbench-dev",
        {
            "default_user_email": "user@email.com",
            "storage": {"backend": "core.sqlite_dos", "config": {"filepath": storage_dir}},
            "process_control": {"backend": None, "config": {}},
            "options": {},
        },
    )

    db_file = Path(storage_dir) / "database.sqlite"
    fresh = not db_file.exists()
    if fresh:
        SqliteDosStorage.initialise(profile, reset=True)
    load_profile(profile, allow_switch=True)
    SqliteDosStorage.migrate(profile)

    backend = get_manager().get_profile_storage()
    engine = backend._session_factory.bind
    backend._session_factory = scoped_session(
        sessionmaker(bind=engine, future=True, expire_on_commit=False),
        scopefunc=lambda: "workbench-shared",
    )

    if fresh:
        try:
            User(email="user@email.com", first_name="Test").store()
        except Exception:  # noqa: BLE001  已存在
            pass

    # 种子业务用户（仅首次创建；后续复用）
    from app.auth import hash_password
    from app.db import init_db, get_session_factory
    from app.models import User as WbUser

    init_db()
    db = get_session_factory()()
    users = {
        "researcher1": ("研究员·张", "researcher"),
        "lead1": ("负责人·李", "lead"),
        "admin1": ("数据管理员·王", "data_admin"),
        "visitor1": ("访客·赵", "visitor"),
    }
    for username, (display, role) in users.items():
        if db.query(WbUser).filter(WbUser.username == username).first() is None:
            db.add(WbUser(username=username, password_hash=hash_password("pw-" + username), display_name=display, role=role))
    db.commit()
    db.close()


_setup()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
