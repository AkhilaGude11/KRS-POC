"""FastAPI dependency injection."""

from __future__ import annotations

from functools import lru_cache

from app.services.ingestion_service import IngestionService
from app.services.retrieval_service import RetrievalService


@lru_cache(maxsize=1)
def get_ingestion_service() -> IngestionService:
    return IngestionService()


@lru_cache(maxsize=1)
def get_retrieval_service() -> RetrievalService:
    return RetrievalService()
