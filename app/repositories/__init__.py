"""Repository layer facade over legacy database modules.

Business persistence logic remains in database/ — this package exposes
repository access for the microservice architecture without modification.
"""

from database.document_repository import get_document_by_id, get_document_by_name, insert_document
from database.postgresql import get_connection
from database.pinecone_client import (
    EMBEDDING_DIMENSION,
    IMAGE_EMBEDDING_DIMENSION,
    TIER_NAMESPACES,
    get_image_index,
    get_index,
    get_namespace,
    get_pinecone_client,
)
from database.version_repository import get_version_by_id, insert_document_version

__all__ = [
    "EMBEDDING_DIMENSION",
    "IMAGE_EMBEDDING_DIMENSION",
    "TIER_NAMESPACES",
    "get_connection",
    "get_document_by_id",
    "get_document_by_name",
    "get_image_index",
    "get_index",
    "get_namespace",
    "get_pinecone_client",
    "get_version_by_id",
    "insert_document",
    "insert_document_version",
]
