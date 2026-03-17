"""
Application configuration using Pydantic Settings.

Single source of truth for all environment variables.
Uses @lru_cache to create a singleton instance.
"""

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    app_env: str = "development"
    log_level: str = "INFO"
    secret_key: str = "dev-secret-change-in-prod"
    dummy_mode: bool = True
    app_name: str = "Email-to-LLM Processing Pipeline"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"

    # --- Database ---
    database_url: str = "postgresql+asyncpg://emailllm:emailllm@localhost:5432/email_llm"
    database_url_sync: str = "postgresql://emailllm:emailllm@localhost:5432/email_llm"

    # --- Redis ---
    redis_url: str = "redis://localhost:6379/0"

    # --- Celery ---
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # --- LLM (DeepSeek / OpenAI-compatible) ---
    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-chat"
    llm_max_tokens: int = 4096
    llm_temperature: float = 0.1

    # --- Gmail API ---
    gmail_credentials_json: str = ""
    gmail_token_json: str = ""
    gmail_user_email: str = "me"

    # --- Google Cloud ---
    google_cloud_project_id: str = ""
    google_pubsub_topic: str = ""
    google_pubsub_subscription: str = ""

    # --- Limits ---
    max_pdf_size_mb: int = 50
    max_text_chars: int = 50000

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_dummy_mode(self) -> bool:
        return self.dummy_mode

    @property
    def has_llm_key(self) -> bool:
        return bool(self.llm_api_key and self.llm_api_key.strip())

    @property
    def max_pdf_size_bytes(self) -> int:
        return self.max_pdf_size_mb * 1024 * 1024


@lru_cache()
def get_settings() -> Settings:
    """
    Cached singleton settings instance.
    Call get_settings() anywhere in the app to get config.
    """
    return Settings()
