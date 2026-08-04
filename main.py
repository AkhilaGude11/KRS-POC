"""Legacy entrypoint — delegates to the production microservice app."""

from app.main import app

__all__ = ["app"]
