"""pytest 公共夹具。

策略：
- session 级 engine 指向独立 test 库（provenance_test），create_all 建表。
- 每用例独立 session；autouse 夹具在用例后 TRUNCATE 全表实现隔离。
- client 夹具 override get_db 使用 test engine，用于 API 集成测试。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import models  # noqa: F401  注册所有模型到 Base.metadata
from app.config import settings
from app.db import Base, get_db, make_engine
from app.main import create_app


@pytest.fixture(scope="session")
def engine():
    eng = make_engine(settings.test_database_url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture(autouse=True)
def _truncate_tables(engine):
    """每用例结束后清空所有表，保证用例间隔离。"""
    yield
    with engine.connect() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
        conn.commit()


@pytest.fixture
def db(engine):
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(engine):
    app = create_app()
    TestSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    def override_get_db():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def as_researcher():
    return {"X-User-Id": "u_researcher", "X-Role": "researcher"}


@pytest.fixture
def as_engineer():
    return {"X-User-Id": "u_engineer", "X-Role": "engineer"}


@pytest.fixture
def as_data_manager():
    return {"X-User-Id": "u_dm", "X-Role": "data_manager"}


@pytest.fixture
def as_admin():
    return {"X-User-Id": "u_admin", "X-Role": "admin"}


@pytest.fixture
def as_agent():
    return {"X-User-Id": "u_agent", "X-Role": "agent"}
