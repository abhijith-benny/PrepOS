from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = Field(default="development", alias="APP_ENV")
    db_backend: str = Field(default="sqlite", alias="DB_BACKEND")
    sqlite_db_path: str = Field(default="", alias="SQLITE_DB_PATH")
    supabase_url: str = Field(default="", alias="SUPABASE_URL")
    supabase_anon_key: str = Field(default="", alias="SUPABASE_ANON_KEY")
    supabase_service_role_key: str = Field(default="", alias="SUPABASE_SERVICE_ROLE_KEY")
    jwt_secret: str = Field(default="", alias="JWT_SECRET")
    local_jwt_secret: str = Field(
        default="prepos-local-dev-secret-change-in-production",
        alias="LOCAL_JWT_SECRET",
    )
    jwt_expire_minutes: int = Field(default=60 * 24 * 7, alias="JWT_EXPIRE_MINUTES")
    jwt_jwks_url: str = Field(default="", alias="JWT_JWKS_URL")
    jwt_issuer: str = Field(default="", alias="JWT_ISSUER")
    jwt_audience: str = Field(default="authenticated", alias="JWT_AUDIENCE")
    api_base_url: str = Field(default="http://localhost:8000", alias="API_BASE_URL")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-120b", alias="GROQ_MODEL")
    admin_secret: str = Field(default="prepos-admin-secret-dev", alias="ADMIN_SECRET")
    srs_algorithm: str = Field(default="sm2", alias="SRS_ALGORITHM")
    srs_daily_new_limit: int = Field(default=10, alias="SRS_DAILY_NEW_LIMIT")
    srs_daily_review_limit: int = Field(default=50, alias="SRS_DAILY_REVIEW_LIMIT")
    srs_evidence_weight: float = Field(default=0.5, alias="SRS_EVIDENCE_WEIGHT")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def resolved_sqlite_path(self) -> Path:
        if self.sqlite_db_path:
            return Path(self.sqlite_db_path)
        return Path(__file__).resolve().parents[2] / "data" / "prepos.db"

    def active_jwt_secret(self) -> str:
        return self.jwt_secret or self.local_jwt_secret


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
