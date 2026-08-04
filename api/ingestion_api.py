import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Form, HTTPException

from services.document_extractor import SUPPORTED_EXTENSIONS
from services.ingestion_service import ingest_document

router = APIRouter()

CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
}


@router.post("/ingest")
async def ingest(
    file: UploadFile = File(...),
    document_name: str = Form(...),
    tier: str = Form(...),
    source: str = Form(...),
    source_confidence: float = Form(...),
):
    """
    Ingest a supported document into the knowledge retrieval system.

    Supported formats: PDF, DOCX, TXT, MD, CSV.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Uploaded file must have a filename.")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file type '{suffix}'. "
                f"Supported types: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
            ),
        )

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        temp_file_path = temp_file.name
        content = await file.read()
        temp_file.write(content)

    try:
        result = ingest_document(
            temp_file_path,
            document_name,
            tier,
            source,
            source_confidence,
        )

        modality_counts = result.get("modality_counts", {})
        summary = ", ".join(
            f"{count} {modality}"
            for modality, count in sorted(modality_counts.items())
        )

        return {
            "document_id": result["document_id"],
            "version_id": result["version_id"],
            "chunks_stored": result["chunks_stored"],
            "modality_counts": modality_counts,
            "message": f"Document ingested successfully ({summary}).",
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)
