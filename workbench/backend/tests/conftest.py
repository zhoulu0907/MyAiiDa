"""共享测试夹具。

- AiiDA 临时 SQLite profile（disk-objectstore），真实操作 ORM，不 mock。
- 业务读模型库：每测试用独立临时 sqlite 文件，并清理业务表以隔离。
- 种子用户：researcher1 / lead1 / admin1(data_admin) / visitor1。
- 认证客户端夹具：researcher_client / lead_client / admin_client。
"""

from __future__ import annotations

import os
import tempfile

import pytest
from aiida import load_profile

# 必须在导入 app 之前设置，使 settings.database_url 指向临时库
_TMPDIR = tempfile.mkdtemp(prefix="workbench-test-")
os.environ["WORKBENCH_DATABASE_URL"] = f"sqlite:///{_TMPDIR}/readmodels.db"


# 仅测试用：允许 AiiDA sqlite 存储跨线程访问。
# FastAPI TestClient 在线程池执行同步端点，与建 profile 的线程不同；
# 默认 sqlite 连接 check_same_thread=True 会报错。替换 backend 模块全局即可。
def _patch_sqlite_threading() -> None:
    import aiida.storage.sqlite_dos.backend as _backend

    _orig = _backend.create_sqla_engine

    def _engine(path, **kwargs):
        # 文件型 sqlite + check_same_thread=False：连接可跨线程复用（QueuePool 默认），
        # 解决 FastAPI TestClient 线程池与建 profile 线程不同的问题。
        # 注意：勿用 NullPool，否则多 session 会导致 AiiDA ORM 对象跨 session 冲突。
        kwargs.setdefault("connect_args", {})["check_same_thread"] = False
        return _orig(path, **kwargs)

    _backend.create_sqla_engine = _engine


_patch_sqlite_threading()


@pytest.fixture(scope="session", autouse=True)
def aiida_temp_profile():
    """文件型 core.sqlite_dos 临时 profile。

    不用 SqliteTempBackend：它强制 :memory: + SingletonThreadPool（每线程独立空库），
    与 FastAPI TestClient 线程池不兼容。文件型 + NullPool + check_same_thread=False
    可让所有线程共享同一 DB。
    """
    from aiida.manage.configuration import Profile
    from aiida.orm import User
    from aiida.storage.sqlite_dos.backend import SqliteDosStorage

    storage_dir = os.path.join(_TMPDIR, "sqlite_dos")
    profile = Profile(
        "workbench-test",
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

    # 关键：AiiDA 用 thread-local scoped_session，每线程一个 session；TestClient 在
    # 线程池执行同步端点，跨线程复用缓存的 ORM 对象会报 "already attached to session"。
    # 用常量 scopefunc 重建 scoped_session → 所有线程共享同一 session。
    # 测试内访问顺序（非并发），单 session 安全。
    from aiida.manage.manager import get_manager
    from sqlalchemy.orm import scoped_session, sessionmaker

    backend = get_manager().get_profile_storage()
    factory = getattr(backend, "_session_factory", None)
    if factory is not None:
        engine = factory.bind
        backend._session_factory = scoped_session(
            sessionmaker(bind=engine, future=True, expire_on_commit=False),
            scopefunc=lambda: "workbench-shared",
        )

    User(email="user@email.com", first_name="Test").store()
    yield profile


@pytest.fixture(scope="session", autouse=True)
def _seed_users():
    """会话级：建表并种子用户。"""
    from app.auth import hash_password
    from app.db import init_db, get_session_factory
    from app.models import User

    init_db()
    factory = get_session_factory()
    db = factory()
    users = {
        "researcher1": ("研究员·张", "researcher"),
        "lead1": ("负责人·李", "lead"),
        "admin1": ("数据管理员·王", "data_admin"),
        "visitor1": ("访客·赵", "visitor"),
    }
    for username, (display, role) in users.items():
        if db.query(User).filter(User.username == username).first() is None:
            db.add(User(username=username, password_hash=hash_password("pw-" + username), display_name=display, role=role))
    db.commit()
    db.close()
    yield


@pytest.fixture(autouse=True)
def _clean_readmodels():
    """每测试前清理业务表（保留 users 与 ShortIdIndex）。

    保留 ShortIdIndex 使短编号 seq 单调递增 → AiiDA Group label 全局唯一，
    避免跨测试的 UNIQUE 约束冲突（AiiDA profile 状态会跨测试残留）。
    """
    from app.db import get_session_factory
    from app.models import (
        AuditLog, DatasetRelease, Experiment, ExperimentBatch, Project, ProjectMember,
        ResearchTask, TaskNode, TaskRecord, TaskStage,
    )
    from sqlalchemy import delete

    factory = get_session_factory()
    db = factory()
    for model in (TaskNode, TaskStage, ResearchTask, ExperimentBatch, Experiment, DatasetRelease, TaskRecord, AuditLog, ProjectMember, Project):
        db.execute(delete(model))
    db.commit()
    db.close()
    yield


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from app.main import create_app

    return TestClient(create_app())


def _authed(username: str):
    @pytest.fixture()
    def _fix():
        # 每个认证客户端用独立 TestClient，避免多个 authed 夹具共享同一实例而互相覆盖 Authorization 头
        from fastapi.testclient import TestClient

        from app.main import create_app

        client = TestClient(create_app())
        resp = client.post("/api/workbench/auth/login", json={"username": username, "password": "pw-" + username})
        assert resp.status_code == 200, resp.text
        token = resp.json()["token"]
        client.headers.update({"Authorization": f"Bearer {token}"})
        return client

    return _fix


researcher_client = _authed("researcher1")
lead_client = _authed("lead1")
admin_client = _authed("admin1")
visitor_client = _authed("visitor1")


@pytest.fixture()
def db_session():
    from app.db import get_session_factory

    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


# ---- AiiDA 节点测试辅助 ----


@pytest.fixture()
def make_structure():
    """工厂：创建并存储一个 StructureData。"""
    from aiida import orm

    def _make(label: str = "Si-test"):
        structure = orm.StructureData(cell=[[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
        structure.append_atom(position=(0, 0, 0), symbols="Si", name=label)
        structure.label = label
        structure.store()
        return structure

    return _make


@pytest.fixture()
def register_dat():
    """工厂：为节点注册 DAT 短编号。"""
    from app.shortid import register

    def _register(db, node, project_id=None):
        return register("DAT", db, aiida_pk=node.pk, aiida_uuid=str(node.uuid), project_id=project_id)

    return _register
