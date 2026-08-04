"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """KRS microservice settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Service
    service_name: str = Field(default="Knowledge Retrieval Service", alias="SERVICE_NAME")
    service_version: str = Field(default="1.0.0", alias="SERVICE_VERSION")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")

    # PostgreSQL (orchestrator-standard names)
    postgres_host: str = Field(default="", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="", alias="POSTGRES_DB")
    postgres_user: str = Field(default="", alias="POSTGRES_USER")
    postgres_password: str = Field(default="", alias="POSTGRES_PASSWORD")
    database_url: str = Field(default="", alias="DATABASE_URL")

    # Legacy DB aliases (backward compatible)
    db_host: str = Field(default="localhost", alias="DB_HOST")
    db_port: int = Field(default=5432, alias="DB_PORT")
    db_name: str = Field(default="krs_poc", alias="DB_NAME")
    db_user: str = Field(default="krs_user", alias="DB_USER")
    db_password: str = Field(default="", alias="DB_PASSWORD")

    # Vector database (Pinecone)
    krs_vector_db_api_key: str = Field(default="", alias="KRS_VECTOR_DB_API_KEY")
    krs_vector_db_url: str = Field(default="", alias="KRS_VECTOR_DB_URL")
    vector_db_api_key: str = Field(default="", alias="VECTOR_DB_API_KEY")
    vector_db_url: str = Field(default="", alias="VECTOR_DB_URL")
    pinecone_api_key: str = Field(default="", alias="PINECONE_API_KEY")
    pinecone_index_name: str = Field(default="krs-poc", alias="PINECONE_INDEX_NAME")
    pinecone_image_index_name: str = Field(
        default="krs-poc-images", alias="PINECONE_IMAGE_INDEX_NAME"
    )

    # Platform service routing (for compose / orchestrator reference)
    krs_service_url: str = Field(default="http://krs:8000/evaluate", alias="KRS_SERVICE_URL")
    cas_service_url: str = Field(default="http://cas:8000/assess", alias="CAS_SERVICE_URL")
    tgs_service_url: str = Field(default="http://tgs:8000/govern", alias="TGS_SERVICE_URL")

    # Optional platform keys
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")

    # Staleness — FDD §7.5
    staleness_ttl_days_enterprise: int = Field(default=90, alias="STALENESS_TTL_DAYS_ENTERPRISE")
    staleness_ttl_days_team: int = Field(default=30, alias="STALENESS_TTL_DAYS_TEAM")

    # Runtime retrieval output persistence (Orchestrator → CAS handoff)
    krs_output_dir: str = Field(default="/app/data/krs_outputs", alias="KRS_OUTPUT_DIR")

    @model_validator(mode="after")
    def resolve_settings(self) -> Settings:
        """Resolve aliases and fallbacks across env naming conventions."""
        if self.postgres_host:
            self.db_host = self.postgres_host
        if self.postgres_port:
            self.db_port = self.postgres_port
        if self.postgres_db:
            self.db_name = self.postgres_db
        if self.postgres_user:
            self.db_user = self.postgres_user
        if self.postgres_password:
            self.db_password = self.postgres_password

        if not self.vector_db_api_key:
            self.vector_db_api_key = (
                self.krs_vector_db_api_key
                or self.pinecone_api_key
                or os.getenv("PINECONE_API_KEY", "").strip()
            )

        if not self.vector_db_url:
            self.vector_db_url = self.krs_vector_db_url

        if not self.database_url and self.db_host and self.db_user:
            user = quote_plus(self.db_user)
            password = quote_plus(self.db_password)
            self.database_url = (
                f"postgresql://{user}:{password}"
                f"@{self.db_host}:{self.db_port}/{self.db_name}"
            )

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


def apply_legacy_environment(settings: Settings | None = None) -> None:
    """
    Synchronize settings into os.environ for legacy service modules.

    Legacy modules under services/ and database/ read PINECONE_* and DB_* directly.
    """
    cfg = settings or get_settings()

    legacy_mapping = {
        "PINECONE_API_KEY": cfg.vector_db_api_key,
        "PINECONE_INDEX_NAME": cfg.pinecone_index_name,
        "PINECONE_IMAGE_INDEX_NAME": cfg.pinecone_image_index_name,
        "DB_HOST": cfg.db_host,
        "DB_PORT": str(cfg.db_port),
        "DB_NAME": cfg.db_name,
        "DB_USER": cfg.db_user,
        "DB_PASSWORD": cfg.db_password,
        "LOG_LEVEL": cfg.log_level,
        "STALENESS_TTL_DAYS_ENTERPRISE": str(cfg.staleness_ttl_days_enterprise),
        "STALENESS_TTL_DAYS_TEAM": str(cfg.staleness_ttl_days_team),
    }

    if cfg.database_url:
        legacy_mapping["DATABASE_URL"] = cfg.database_url

    for key, value in legacy_mapping.items():
        if value:
            os.environ[key] = str(value)
