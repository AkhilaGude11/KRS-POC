import os
from services.checksum_service import generate_checksum
from services.chunking_service import chunk_text as split_text_into_chunks
from services.document_extractor import extract_document_content, is_supported_file
from services.embedding_service import generate_embeddings, generate_image_embeddings
from services.pinecone_storage_service import store_document_chunks
from database.document_repository import get_document_by_name, insert_document
from database.version_repository import insert_document_version


def _blocks_to_chunks(content_blocks):
    chunks = []
    text_buffer = []

    def flush_text_buffer(page_number=None):
        if not text_buffer:
            return

        combined_text = "\n\n".join(text_buffer)
        text_buffer.clear()

        for text_chunk in split_text_into_chunks(combined_text):
            chunks.append(
                {
                    "modality": "text",
                    "chunk_text": text_chunk,
                    "media_path": None,
                    "page_number": page_number,
                }
            )

    for block in content_blocks:
        if block.modality == "text":
            text_buffer.append(block.content)
            continue

        flush_text_buffer(block.page_number)
        chunk_content = block.content
        if block.modality == "table" and block.table_title and not chunk_content.startswith("Table:"):
            chunk_content = f"Table: {block.table_title}\n{chunk_content}"

        chunks.append(
            {
                "modality": block.modality,
                "chunk_text": chunk_content,
                "media_path": block.media_path,
                "page_number": block.page_number,
                "table_title": block.table_title,
            }
        )

    flush_text_buffer()
    return chunks


def ingest_document(file_path, document_name, tier, source, source_confidence):
    """
    Ingest a supported document into the knowledge retrieval system.

    Supported file types: PDF, DOCX, TXT, MD, CSV.
    Extracts text, tables, and images for multimodal retrieval.
    """
    if not is_supported_file(file_path):
        raise ValueError(
            "Unsupported file type. Supported types: PDF, DOCX, TXT, MD, CSV."
        )

    checksum = generate_checksum(file_path)

    existing_document_id = get_document_by_name(document_name)
    if existing_document_id is None:
        document_id = insert_document(document_name, tier, source)
    else:
        document_id = existing_document_id

    version_id = insert_document_version(document_id, checksum)

    content_blocks = extract_document_content(file_path, document_id, version_id)
    chunks = _blocks_to_chunks(content_blocks)

    if not chunks:
        raise ValueError(
            "No extractable content found in the document. "
            "Ensure the file contains text, tables, or images."
        )

    for chunk_index, chunk in enumerate(chunks, start=1):
        chunk["chunk_index"] = chunk_index

    text_table_chunks = [
        chunk for chunk in chunks if chunk.get("modality") != "image"
    ]
    image_chunks = [
        chunk for chunk in chunks if chunk.get("modality") == "image"
    ]

    embeddings = []
    if text_table_chunks:
        embeddings = generate_embeddings(
            [chunk["chunk_text"] for chunk in text_table_chunks]
        )

    image_embeddings = []
    if image_chunks:
        missing_media = [
            chunk for chunk in image_chunks if not chunk.get("media_path")
        ]
        if missing_media:
            raise ValueError(
                "Image chunks are missing media_path; cannot generate image embeddings."
            )
        image_embeddings = generate_image_embeddings(
            [chunk["media_path"] for chunk in image_chunks]
        )

    stored_count = store_document_chunks(
        document_id,
        version_id,
        tier,
        text_table_chunks,
        embeddings,
        source_confidence,
        document_name=document_name,
        source=source,
        image_chunks=image_chunks,
        image_embeddings=image_embeddings,
    )

    modality_counts = {}
    for chunk in chunks:
        modality = chunk["modality"]
        modality_counts[modality] = modality_counts.get(modality, 0) + 1

    return {
        "document_id": document_id,
        "version_id": version_id,
        "chunks_stored": stored_count,
        "modality_counts": modality_counts,
    }
