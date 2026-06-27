"""生产（真实 AiiDA）后端启动入口：连 aiida-prod 的 PG + RabbitMQ。

与 dev_profile 不同：使用 core.psql_dos 后端连 PostgreSQL（aiida-prod:5433），
并用 RabbitMQ broker，支持真实 aiida.engine.submit / daemon / kill running（P0-003/004/005）。
全新空 profile，不涉及既有 AiiDA 数据。首次启动自动初始化。

启动：PYTHONPATH=. ../../.venv/bin/python -m prod_profile
"""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
WORKBENCH_DIR = BACKEND_DIR.parent
DATA_DIR = WORKBENCH_DIR / "prod-data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
REPO_DIR = DATA_DIR / "repository"

# 业务读模型库（持久）
os.environ["WORKBENCH_DATABASE_URL"] = f"sqlite:///{DATA_DIR / 'readmodels.db'}"

# 真实 profile 配置（连 aiida-prod docker）
PG_HOST = os.environ.get("WORKBENCH_PG_HOST", "127.0.0.1")
PG_PORT = int(os.environ.get("WORKBENCH_PG_PORT", "5433"))
PG_USER = os.environ.get("WORKBENCH_PG_USER", "aiida")
PG_PASS = os.environ.get("WORKBENCH_PG_PASS", "aiida")
PG_DB = os.environ.get("WORKBENCH_PG_DB", "aiida")
MQ_URL = os.environ.get("WORKBENCH_BROKER_URL", "amqp://aiida:aiida@127.0.0.1:5673")


def _setup() -> None:
    from aiida.manage.configuration import Profile
    from aiida.storage.psql_dos.backend import PsqlDosBackend
    from aiida import load_profile

    repo_uri = f"file://{REPO_DIR}"
    profile = Profile(
        "workbench-prod",
        {
            "default_user_email": "user@email.com",
            "storage": {
                "backend": "core.psql_dos",
                "config": {
                    "database_engine": "postgresql_psycopg",
                    "database_hostname": PG_HOST,
                    "database_port": PG_PORT,
                    "database_username": PG_USER,
                    "database_password": PG_PASS,
                    "database_name": PG_DB,
                    "repository_uri": repo_uri,
                },
            },
            "process_control": {
                "backend": "core.rabbitmq",
                "config": {
                    "broker_protocol": "amqp",
                    "broker_username": PG_USER,
                    "broker_password": PG_PASS,
                    "broker_host": os.environ.get("WORKBENCH_MQ_HOST", "127.0.0.1"),
                    "broker_port": int(os.environ.get("WORKBENCH_MQ_PORT", "5673")),
                    "broker_virtual_host": "",
                },
            },
            "options": {},
        },
    )

    fresh = not REPO_DIR.exists() or not (REPO_DIR / "container").exists()
    if fresh:
        REPO_DIR.mkdir(parents=True, exist_ok=True)
        PsqlDosBackend.initialise(profile, reset=True)
    load_profile(profile, allow_switch=True)
    PsqlDosBackend.migrate(profile)

    # 种子用户（仅首次）
    if fresh:
        from aiida.orm import User

        try:
            User(email="user@email.com", first_name="Test").store()
        except Exception:  # noqa: BLE001
            pass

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