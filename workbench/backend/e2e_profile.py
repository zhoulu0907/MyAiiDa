"""E2E 专用后端启动入口。

复用 tests/conftest 的隔离配置（文件型 sqlite_dos profile + 跨线程共享 session +
check_same_thread），并预置种子用户（与 conftest 一致），使 Playwright 可登录并
跑通金丝雀流程，且不触碰真实 profile。

启动：PYTHONPATH=. ../../.venv/bin/python -m e2e_profile
"""
from __future__ import annotations

import os
import tempfile

# 必须在导入 app 前：业务读模型库指向临时文件
_TMPDIR = tempfile.mkdtemp(prefix="workbench-e2e-")
os.environ["WORKBENCH_DATABASE_URL"] = f"sqlite:///{_TMPDIR}/readmodels.db"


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

    storage_dir = os.path.join(_TMPDIR, "sqlite_dos")
    profile = Profile(
        "workbench-e2e",
        {
            "default_user_email": "user@email.com",
            "storage": {"backend": "core.sqlite_dos", "config": {"filepath": storage_dir}},
            "process_control": {"backend": None, "config": {}},
            "options": {},
        },
    )
    SqliteDosStorage.initialise(profile, reset=True)
    load_profile(profile, allow_switch=True)
    SqliteDosStorage.migrate(profile)

    backend = get_manager().get_profile_storage()
    engine = backend._session_factory.bind
    backend._session_factory = scoped_session(
        sessionmaker(bind=engine, future=True, expire_on_commit=False),
        scopefunc=lambda: "workbench-shared",
    )
    User(email="user@email.com", first_name="Test").store()

    # 预置种子用户（与 tests 一致）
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

import uvicorn  # noqa: E402

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
