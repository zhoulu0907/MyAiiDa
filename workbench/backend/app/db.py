"""业务读模型库（SQLAlchemy）。

仅存放增强信息：用户/会话/项目/成员、短编号索引、审计、任务、发布快照。
科学事实源永远是 AiiDA；本库可重建，非恢复科学数据所必需。
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal: sessionmaker | None = None


def _is_sqlite() -> bool:
    return settings.database_url.startswith("sqlite")


def get_engine():
    global _engine
    if _engine is None:
        kwargs = {"future": True}
        if _is_sqlite():
            # 允许多线程（FastAPI 同步端点 + 测试）共用 sqlite 连接
            kwargs["connect_args"] = {"check_same_thread": False}
        _engine = create_engine(settings.database_url, **kwargs)
    return _engine


def get_session_factory() -> sessionmaker:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, autocommit=False, future=True)
    return _SessionLocal


def get_db():
    """FastAPI 依赖：每请求一个 DB 会话。"""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """创建所有表（MVP 不引入 Alembic）。"""
    from . import models  # noqa: F401  确保表类被导入注册

    Base.metadata.create_all(bind=get_engine())
