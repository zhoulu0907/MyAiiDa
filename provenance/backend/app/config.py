"""应用配置：通过环境变量 / .env 注入。"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://provenance:provenance@localhost:5432/provenance"
    test_database_url: str = (
        "postgresql+psycopg://provenance:provenance@localhost:5432/provenance_test"
    )
    rabbitmq_url: str = "amqp://provenance:provenance@localhost:5672/"
    # 事件处理模式：sync（同步建模，保证确定性）/ async（经 RabbitMQ）
    event_processing_mode: str = "sync"


settings = Settings()
