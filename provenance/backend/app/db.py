"""SQLAlchemy 引擎 / 会话 / 声明基类。"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """所有 ORM 模型的声明基类。"""


def make_engine(url: str):
    """按 URL 创建引擎（生产与测试复用）。"""
    return create_engine(url, pool_pre_ping=True, future=True)


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：提供数据库会话并确保关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
