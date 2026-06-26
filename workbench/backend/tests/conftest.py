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
from aiida.storage.sqlite_temp import SqliteTempBackend

# 必须在导入 app 之前设置，使 settings.database_url 指向临时库
_TMPDIR = tempfile.mkdtemp(prefix="workbench-test-")
os.environ["WORKBENCH_DATABASE_URL"] = f"sqlite:///{_TMPDIR}/readmodels.db"


@pytest.fixture(scope="session", autouse=True)
def aiida_temp_profile():
    profile = SqliteTempBackend.create_profile("workbench-test")
    load_profile(profile, allow_switch=True)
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
    """每测试前清理业务表（保留 users），保证隔离与确定性短编号。"""
    from app.db import get_session_factory
    from app.models import AuditLog, DatasetRelease, Project, ProjectMember, ShortIdIndex, TaskRecord
    from sqlalchemy import delete

    factory = get_session_factory()
    db = factory()
    for model in (DatasetRelease, TaskRecord, AuditLog, ShortIdIndex, ProjectMember, Project):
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
    def _fix(client):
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
