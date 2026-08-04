from database.pinecone_client import get_image_index, get_index, get_namespace

UPSERT_BATCH_SIZE = 100


def _build_vector(chunk_id, embedding, chunk, document_id, version_id, tier, source_confidence, document_name, source):
    metadata = {
        "chunk_text": chunk["chunk_text"],
        "modality": chunk.get("modality", "text"),
        "document_id": document_id,
        "version_id": version_id,
        "tier": tier,
        "chunk_index": int(chunk.get("chunk_index") or 0),
        "source_confidence": float(source_confidence),
    }

    if chunk.get("media_path"):
        metadata["media_path"] = chunk["media_path"]
    if chunk.get("page_number") is not None:
        metadata["page_number"] = int(chunk["page_number"])
    if chunk.get("table_title"):
        metadata["table_title"] = chunk["table_title"]
    if document_name is not None:
        metadata["document_name"] = document_name
    if source is not None:
        metadata["source"] = source

    return {
        "id": chunk_id,
        "values": embedding,
        "metadata": metadata,
    }


def _upsert_vectors(index, namespace, vectors):
    for start in range(0, len(vectors), UPSERT_BATCH_SIZE):
        batch = vectors[start : start + UPSERT_BATCH_SIZE]
        index.upsert(vectors=batch, namespace=namespace)


def store_document_chunks(
    document_id,
    version_id,
    tier,
    chunks,
    embeddings,
    source_confidence,
    document_name=None,
    source=None,
    image_chunks=None,
    image_embeddings=None,
):
    """
    Store multimodal document chunks and embeddings into Pinecone.

    Text/table chunks use the BGE index. Image chunks use the separate
    OpenCLIP image index. Do not mix embedding spaces.

    Each chunk dict supports:
        modality: text | image | table
        chunk_text: searchable/display text
        media_path: optional relative media path for images
        page_number: optional source page number
        chunk_index: stable 1-based index used in vector IDs
    """
    namespace = get_namespace(tier)
    stored_count = 0

    text_table_vectors = []
    for chunk, embedding in zip(chunks, embeddings):
        chunk_number = int(chunk.get("chunk_index") or (len(text_table_vectors) + 1))
        chunk_id = f"{document_id}-{version_id}-CHUNK-{chunk_number:04d}"
        text_table_vectors.append(
            _build_vector(
                chunk_id,
                embedding,
                chunk,
                document_id,
                version_id,
                tier,
                source_confidence,
                document_name,
                source,
            )
        )

    if text_table_vectors:
        _upsert_vectors(get_index(), namespace, text_table_vectors)
        stored_count += len(text_table_vectors)

    image_chunks = image_chunks or []
    image_embeddings = image_embeddings or []
    image_vectors = []
    for chunk, embedding in zip(image_chunks, image_embeddings):
        chunk_number = int(chunk.get("chunk_index") or (len(image_vectors) + 1))
        chunk_id = f"{document_id}-{version_id}-CHUNK-{chunk_number:04d}"
        image_vectors.append(
            _build_vector(
                chunk_id,
                embedding,
                chunk,
                document_id,
                version_id,
                tier,
                source_confidence,
                document_name,
                source,
            )
        )

    if image_vectors:
        _upsert_vectors(get_image_index(), namespace, image_vectors)
        stored_count += len(image_vectors)

    return stored_count
