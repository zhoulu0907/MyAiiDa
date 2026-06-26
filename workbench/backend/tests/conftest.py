"""共享测试夹具。

使用 AiiDA 临时 SQLite profile（disk-objectstore 后端），保证测试隔离且不触碰真实 storage。
所有测试通过此 profile 真实操作 AiiDA ORM，不 mock。
"""

from __future__ import annotations

import pytest
from aiida import load_profile
from aiida.storage.sqlite_temp import SqliteTempBackend


@pytest.fixture(scope="session", autouse=True)
def aiida_temp_profile():
    """会话级临时 profile，自动加载。"""
    profile = SqliteTempBackend.create_profile("workbench-test")
    load_profile(profile, allow_switch=True)
    yield profile


@pytest.fixture()
def client():
    """每个测试一个干净的 FastAPI TestClient。"""
    from fastapi.testclient import TestClient

    from app.main import create_app

    return TestClient(create_app())
