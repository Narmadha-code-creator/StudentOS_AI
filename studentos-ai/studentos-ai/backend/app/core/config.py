from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    environment: str = "development"
    app_name: str = "StudentOS AI API"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Supabase
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: str = ""
    supabase_jwt_jwks_url: str = ""
    supabase_jwt_secret: str = ""

    # Database
    database_url: str = ""

    # AI & Embeddings
    ai_provider: str = "none"
    ai_provider_api_key: str = ""
    ai_model: str = ""
    embedding_provider: str = "none"
    embedding_api_key: str = ""
    embedding_model: str = ""
    embedding_dimensions: int = 1536

    # Compiler
    compiler_provider: str = "onlinecompiler"
    compiler_api_key: str = ""
    onlinecompiler_base_url: str = "https://api.onlinecompiler.io"
    judge0_base_url: str = ""
    judge0_api_key: str = ""

    # Security & limits
    rate_limit_requests_per_minute: int = Field(default=60, ge=5, le=1000)
    max_upload_size_mb: int = Field(default=20, ge=1, le=100)
    allowed_upload_extensions: str = "pdf,png,jpg,jpeg,webp,txt,md,zip"
    admin_emails: str = ""

    # Storage
    storage_backend: str = "supabase"
    local_storage_dir: str = "./uploads_local"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {e.strip().lower().lstrip(".") for e in self.allowed_upload_extensions.split(",") if e.strip()}

    @property
    def resolved_jwks_url(self) -> str:
        if self.supabase_jwt_jwks_url:
            return self.supabase_jwt_jwks_url
        if self.supabase_url:
            return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return ""

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_publishable_key)

    @property
    def database_configured(self) -> bool:
        return bool(self.database_url)

    @property
    def ai_configured(self) -> bool:
        if self.ai_provider == "ollama":
            return True
        return self.ai_provider not in ("", "none") and bool(self.ai_provider_api_key)

    @property
    def embedding_configured(self) -> bool:
        if self.embedding_provider == "ollama":
            return True
        return self.embedding_provider not in ("", "none") and bool(self.embedding_api_key)

    @property
    def compiler_configured(self) -> bool:
        if self.compiler_provider == "onlinecompiler":
            return bool(self.compiler_api_key)
        if self.compiler_provider == "judge0":
            return bool(self.judge0_base_url)
        return False

    @property
    def storage_configured(self) -> bool:
        if self.storage_backend == "local_dev_only":
            return True
        return bool(self.supabase_url and self.supabase_secret_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
