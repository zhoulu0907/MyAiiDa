"""FastAPI 应用工厂。"""

from __future__ import annotations

from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI(
        title="Provenance Service",
        description="科研流程追溯 / Provenance 服务",
        version="0.1.0",
    )

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz() -> dict:
        return {"status": "ready"}

    # 路由注册（随实现逐步启用）
    _register_routers(app)

    return app


def _register_routers(app: FastAPI) -> None:
    from app.api import events, artifacts, tasks, experiments, state_windows
    from app.api import reproducibility, parameter_sets, config_snapshots, audit

    api_prefix = "/api/provenance"
    app.include_router(events.router, prefix=api_prefix)
    app.include_router(artifacts.router, prefix=api_prefix)
    app.include_router(tasks.router, prefix=api_prefix)
    app.include_router(experiments.router, prefix=api_prefix)
    app.include_router(state_windows.router, prefix=api_prefix)
    app.include_router(reproducibility.router, prefix=api_prefix)
    app.include_router(parameter_sets.router, prefix=api_prefix)
    app.include_router(config_snapshots.router, prefix=api_prefix)
    app.include_router(audit.router, prefix=api_prefix)


app = create_app()
