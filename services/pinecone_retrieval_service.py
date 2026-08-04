from database.pinecone_client import get_image_index, get_index, get_namespace
from services.embedding_service import (
    generate_image_query_embedding,
    generate_query_embedding,
)


def _get_namespace_vector_count(index, namespace):
    stats = index.describe_index_stats()
    namespaces = stats.get("namespaces") or {}
    namespace_stats = namespaces.get(namespace) or {}
    return namespace_stats.get("vector_count", 0)


def _score_to_distance(score):
    """Convert Pinecone cosine score (higher is better) to a distance-like value."""
    return 1 - score


def _empty_results():
    return {"documents": [[]], "metadatas": [[]], "distances": [[]]}


def _format_query_response(response, exclude_modalities=None):
    exclude_modalities = set(exclude_modalities or [])
    documents = []
    metadatas = []
    distances = []

    for match in response.get("matches", []):
        metadata = dict(match.get("metadata") or {})
        modality = metadata.get("modality", "text")
        if modality in exclude_modalities:
            continue
        documents.append(metadata.get("chunk_text", ""))
        metadatas.append(metadata)
        distances.append(_score_to_distance(match.get("score", 0.0)))

    return {
        "documents": [documents],
        "metadatas": [metadatas],
        "distances": [distances],
    }


def search_collection(tier, query, top_k):
    """
    Search the BGE Pinecone index for text and table vectors.

    Args:
        tier (str): The tier level ('Universal', 'Enterprise', or 'Team')
        query (str): The search query
        top_k (int): Number of top results to retrieve

    Returns:
        dict: Result payload containing documents, metadatas, and distances
    """
    query_embedding = generate_query_embedding(query)
    index = get_index()
    namespace = get_namespace(tier)

    vector_count = _get_namespace_vector_count(index, namespace)
    if vector_count == 0:
        return _empty_results()

    n_results = min(top_k, vector_count)
    response = index.query(
        vector=query_embedding[0],
        top_k=n_results,
        namespace=namespace,
        include_metadata=True,
    )

    return _format_query_response(response, exclude_modalities={"image"})


def search_image_collection(tier, query, top_k):
    """
    Search the OpenCLIP Pinecone image index using the OpenCLIP text encoder.

    Args:
        tier (str): The tier level ('Universal', 'Enterprise', or 'Team')
        query (str): The search query
        top_k (int): Number of top results to retrieve

    Returns:
        dict: Result payload containing documents, metadatas, and distances
    """
    query_embedding = generate_image_query_embedding(query)
    index = get_image_index()
    namespace = get_namespace(tier)

    vector_count = _get_namespace_vector_count(index, namespace)
    if vector_count == 0:
        return _empty_results()

    n_results = min(top_k, vector_count)
    response = index.query(
        vector=query_embedding[0],
        top_k=n_results,
        namespace=namespace,
        include_metadata=True,
    )

    return _format_query_response(response)
