"""FastAPI 应用工厂。"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings


def create_app() -> FastAPI:
    app = FastAPI(
        title="AiiDA Workbench",
        description="AiiDA 实验室科研工作台 业务后端",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz() -> dict:
        from .aiida_client import ensure_profile

        try:
            profile = ensure_profile()
            return {"status": "ready", "profile": profile.name}
        except Exception as exc:  # noqa: BLE001
            return {"status": "not_ready", "error": str(exc)}

    _register_routers(app)
    return app


def _register_routers(app: FastAPI) -> None:
    """注册业务路由。随实现逐步启用。"""
    from .routers import resources

    api_prefix = "/api/workbench"
    app.include_router(resources.router, prefix=api_prefix)


app = create_app()
