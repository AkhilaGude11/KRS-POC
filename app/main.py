"""Knowledge Retrieval Service — production FastAPI microservice entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.health_api import router as health_router
from app.api.ingestion_api import router as ingestion_router
from app.api.retrieval_api import router as retrieval_router
from app.api.staleness_api import router as staleness_router
from app.config import apply_legacy_environment, get_settings
from app.utils.exceptions import register_exception_handlers
from app.utils.logging import configure_logging, get_logger
from app.utils.middleware import RequestLoggingMiddleware
from services.media_storage_service import get_media_root

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    settings = get_settings()
    apply_legacy_environment(settings)
    configure_logging()

    get_media_root()

    # Preload embedding model for faster first request.
    from services.embedding_service import model

    model.encode(["warmup"], normalize_embeddings=True)
    get_logger(__name__).info(
        "KRS microservice started version=%s", settings.service_version
    )
    yield


def create_app() -> FastAPI:
    """Application factory."""
    settings = get_settings()

    app = FastAPI(
        title="Knowledge Retrieval Service",
        description=(
            "QMentisAI Knowledge Retrieval Service microservice. "
            "Provides pre-runtime document ingestion and runtime knowledge retrieval "
            "for the Agentic Workflow, CAS, and TGS platform."
        ),
        version=settings.service_version,
        lifespan=lifespan,
    )

    app.add_middleware(RequestLoggingMiddleware)
    register_exception_handlers(app)

    media_root = get_media_root()
    app.mount("/media", StaticFiles(directory=str(media_root)), name="media")

    app.include_router(health_router)
    app.include_router(ingestion_router)
    app.include_router(retrieval_router)
    app.include_router(staleness_router)

    return app


app = create_app()
