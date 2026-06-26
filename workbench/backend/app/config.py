"""应用配置（pydantic-settings，环境变量前缀 WORKBENCH_）。"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WORKBENCH_", env_file=".env", extra="ignore")

    # AiiDA profile 名称；None 表示使用默认 profile
    aiida_profile: str | None = None
    # 业务读模型库（短编号/权限/审计/任务等增强信息；可重建，非科学事实源）
    database_url: str = "sqlite:///./workbench_readmodels.db"
    # 会话令牌签名/加密
    secret_key: str = "dev-insecure-secret-change-me"
    # CORS
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:4173"]


settings = Settings()
