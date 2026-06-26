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
    """自动注册业务路由：扫描 app/routers/*.py，凡含 `router` 属性即挂载。

    各域只需新增独立路由文件即可被纳入，无需集中维护注册表（便于并行开发）。
    """
    import importlib
    import pkgutil

    from .db import init_db
    from .routers import __path__ as router_paths

    init_db()

    api_prefix = "/api/workbench"
    for _, name, _ in pkgutil.iter_modules(router_paths):
        module = importlib.import_module(f".routers.{name}", __package__)
        router = getattr(module, "router", None)
        if router is not None:
            app.include_router(router, prefix=api_prefix)


app = create_app()
