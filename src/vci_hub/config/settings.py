"""Typed application settings sourced from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly typed runtime configuration.

    Defaults boot the platform in mock mode without any real credentials, so
    the full document → decision demo works out of the box.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    app_env: Literal["development", "staging", "production"] = "development"
    app_name: str = "vci_hub"
    app_port: int = 8000
    app_base_url: str = "http://localhost:8000"
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"

    # --- Security ---
    fernet_key: str = "__PLACEHOLDER__"
    session_secret: str = "__PLACEHOLDER__"

    # --- Database ---
    postgres_host: str = "localhost"
    postgres_port: int = 5433
    postgres_db: str = "vci_hub"
    postgres_user: str = "vci"
    postgres_password: str = "__PLACEHOLDER__"
    postgres_pool_size: int = 10
    postgres_pool_max_overflow: int = 20

    # --- Redis / RQ ---
    redis_host: str = "localhost"
    redis_port: int = 6380
    redis_password: str = ""
    redis_db: int = 0
    rq_queue_default: str = "vci:default"
    rq_queue_dlq: str = "vci:dlq"

    # --- Connector mode ---
    connector_mode: Literal["mock", "live"] = "mock"

    # --- LLM providers ---
    llm_provider: Literal["mock", "anthropic", "openai", "ollama"] = "mock"
    anthropic_api_key: str = "__PLACEHOLDER__"
    anthropic_model: str = "claude-3-5-sonnet-latest"
    openai_api_key: str = "__PLACEHOLDER__"
    openai_model: str = "gpt-4o"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"

    # --- Pipeline ---
    pipeline_auto_approve_threshold: float = 0.85
    pipeline_review_threshold: float = 0.6
    pipeline_default_decision: Literal["needs_review", "quarantine", "hold"] = "needs_review"
    pipeline_schema_dir: str = "./doctype_schemas"
    pipeline_policy_dir: str = "./policies"

    # --- Storage ---
    doc_storage_dir: str = "./data/docs"
    doc_fixture_dir: str = "./data/fixtures"

    # --- Downstream integrations ---
    revops_hub_webhook_url: str = "__PLACEHOLDER__"
    slack_webhook_url: str = "__PLACEHOLDER__"
    hubspot_private_app_token: str = "__PLACEHOLDER__"
    email_provider: Literal["mock", "sendgrid", "resend"] = "mock"
    email_api_key: str = "__PLACEHOLDER__"
    email_from_address: str = "ops@example.com"
    email_from_name: str = "VCI Hub"

    # --- Demo seed ---
    demo_tenant_slug: str = "acme"
    demo_admin_email: str = "admin@acme.test"
    demo_admin_password: str = "demo-admin-password"

    # ---- derived helpers ----

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def is_mock(self) -> bool:
        return self.connector_mode == "mock"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide cached Settings; tests clear via ``get_settings.cache_clear()``."""

    return Settings()
