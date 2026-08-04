import os
from functools import lru_cache

from dotenv import load_dotenv
from pinecone import Pinecone

load_dotenv()

EMBEDDING_DIMENSION = 384
IMAGE_EMBEDDING_DIMENSION = 512

TIER_NAMESPACES = {
    "Universal": "tier1_universal",
    "Enterprise": "tier2_enterprise",
    "Team": "tier3_team",
}


@lru_cache(maxsize=1)
def get_pinecone_client():
    api_key = os.getenv("PINECONE_API_KEY")
    if not api_key:
        raise ValueError("PINECONE_API_KEY is not set in the environment.")
    return Pinecone(api_key=api_key)


def get_index():
    index_name = (os.getenv("PINECONE_INDEX_NAME") or "").strip()
    if not index_name:
        raise ValueError("PINECONE_INDEX_NAME is not set in the environment.")
    return get_pinecone_client().Index(index_name)


def get_image_index():
    """
    Pinecone index for OpenCLIP image embeddings (separate from BGE text/table).
    """
    index_name = (os.getenv("PINECONE_IMAGE_INDEX_NAME") or "").strip()
    if not index_name:
        raise ValueError(
            "PINECONE_IMAGE_INDEX_NAME is not set in the environment. "
            "Create a cosine index with dimension 512 for OpenCLIP embeddings."
        )
    return get_pinecone_client().Index(index_name)


def get_namespace(tier):
    """
    Map a knowledge tier to a Pinecone namespace.

    Args:
        tier (str): The tier level ('Universal', 'Enterprise', or 'Team')

    Returns:
        str: Pinecone namespace name

    Raises:
        ValueError: If the tier is invalid
    """
    namespace = TIER_NAMESPACES.get(tier)
    if namespace is None:
        raise ValueError(
            f"Invalid tier: {tier}. Must be 'Universal', 'Enterprise', or 'Team'."
        )
    return namespace
