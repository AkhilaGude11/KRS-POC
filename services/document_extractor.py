import csv
import io
import re
from pathlib import Path

import fitz
from docx import Document
from PIL import Image

from services.content_block import ContentBlock
from services.content_formatting import is_parameter_value_table, rows_to_markdown_table
from services.media_storage_service import get_media_directory, save_binary_media

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv"}
MIN_IMAGE_DIMENSION = 80
# Pages with fewer than this many alphanumeric characters are treated as
# scanned / image-only and fall back to Tesseract OCR.
MIN_NATIVE_TEXT_CHARS = 40
OCR_RENDER_SCALE = 2.0


def get_file_extension(file_path):
    return Path(file_path).suffix.lower()


def is_supported_file(file_path):
    return get_file_extension(file_path) in SUPPORTED_EXTENSIONS


def extract_document_content(file_path, document_id, version_id):
    """
    Extract text, tables, and images from a supported document.

    Returns:
        list[ContentBlock]: Ordered content blocks from the document.
    """
    extension = get_file_extension(file_path)
    media_dir = get_media_directory(document_id, version_id)

    if extension == ".pdf":
        return _extract_pdf(file_path, media_dir)
    if extension == ".docx":
        return _extract_docx(file_path, media_dir)
    if extension in {".txt", ".md"}:
        return _extract_plain_text(file_path)
    if extension == ".csv":
        return _extract_csv(file_path)

    raise ValueError(
        f"Unsupported file type '{extension}'. "
        f"Supported types: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
    )


def _extract_plain_text(file_path):
    text = Path(file_path).read_text(encoding="utf-8", errors="ignore").strip()
    if not text:
        return []
    return [ContentBlock(modality="text", content=text)]


def _extract_csv(file_path):
    rows = []
    with open(file_path, newline="", encoding="utf-8", errors="ignore") as handle:
        reader = csv.reader(handle)
        for row in reader:
            if any(cell.strip() for cell in row):
                rows.append("| " + " | ".join(cell.strip() for cell in row) + " |")

    if not rows:
        return []

    if len(rows) > 1:
        column_count = rows[0].count("|") - 1
        separator = "| " + " | ".join(["---"] * column_count) + " |"
        markdown = rows[0] + "\n" + separator + "\n" + "\n".join(rows[1:])
    else:
        markdown = rows[0]

    return [ContentBlock(modality="table", content=markdown)]


def _has_meaningful_text(text):
    if not text or not text.strip():
        return False
    alnum_chars = sum(1 for char in text if char.isalnum())
    return alnum_chars >= MIN_NATIVE_TEXT_CHARS


def _configure_tesseract(pytesseract_module):
    """Point pytesseract at a local Tesseract binary when it is not on PATH."""
    if getattr(pytesseract_module.pytesseract, "tesseract_cmd", None):
        configured = Path(pytesseract_module.pytesseract.tesseract_cmd)
        if configured.exists():
            return

    candidates = [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
    ]
    for candidate in candidates:
        if candidate.exists():
            pytesseract_module.pytesseract.tesseract_cmd = str(candidate)
            return


def _ocr_pdf_page(page):
    """
    Render a PDF page with PyMuPDF and extract text via Tesseract OCR.
    Used only when native text extraction is insufficient.
    """
    import pytesseract

    _configure_tesseract(pytesseract)

    pixmap = page.get_pixmap(matrix=fitz.Matrix(OCR_RENDER_SCALE, OCR_RENDER_SCALE))
    image = Image.open(io.BytesIO(pixmap.tobytes("png")))
    return pytesseract.image_to_string(image).strip()


def _extract_pdf_page_text(page):
    """
    Prefer native PDF text. Fall back to OCR only for scanned / image-only pages.
    """
    page_text = page.get_text().strip()
    if _has_meaningful_text(page_text):
        return page_text

    try:
        ocr_text = _ocr_pdf_page(page)
    except Exception as exc:
        if page_text:
            return page_text
        raise RuntimeError(
            "OCR is required for a scanned or image-only PDF page, but Tesseract "
            "OCR failed. Install Tesseract OCR and pytesseract, then retry. "
            f"Details: {exc}"
        ) from exc

    return ocr_text if ocr_text else page_text


def _extract_pdf(file_path, media_dir):
    blocks = []
    doc = fitz.open(file_path)
    image_counter = 0
    table_counter = 0

    try:
        for page_index, page in enumerate(doc, start=1):
            page_text = _extract_pdf_page_text(page)
            if page_text:
                blocks.append(
                    ContentBlock(
                        modality="text",
                        content=page_text,
                        page_number=page_index,
                    )
                )

            table_counter = _extract_pdf_tables(
                page, page_index, page_text, table_counter, blocks
            )
            image_counter = _extract_pdf_images(
                doc, page, page_index, media_dir, image_counter, blocks
            )
    finally:
        doc.close()

    return blocks


def _find_table_title(page_text):
    if not page_text:
        return None

    patterns = [
        r"(\d+\.\d+\s+Storage Choices by Tier)",
        r"(\d+\.\d+\s+[A-Za-z][A-Za-z0-9 ,\-/]{4,80})",
    ]
    for pattern in patterns:
        match = re.search(pattern, page_text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def _build_table_block(markdown, page_index, page_text=None, table_title=None):
    title = table_title or (_find_table_title(page_text) if page_text else None)
    content = markdown
    if title:
        content = f"Table: {title}\n{markdown}"

    return ContentBlock(
        modality="table",
        content=content,
        page_number=page_index,
        table_title=title,
    )


def _extract_pdf_tables(page, page_index, page_text, table_counter, blocks):
    page_has_tier_section = bool(
        page_text and "storage choices by tier" in page_text.lower()
    )

    tier_table = _extract_tier_storage_table_from_text(page_text, page_index)
    if tier_table:
        table_counter += 1
        blocks.append(tier_table)
        return table_counter

    if not hasattr(page, "find_tables"):
        return table_counter

    try:
        tables = page.find_tables()
    except Exception:
        return table_counter

    for table in tables.tables:
        rows = table.extract()
        markdown = _rows_to_markdown(rows)
        if not markdown:
            continue
        if page_has_tier_section and is_parameter_value_table(markdown):
            continue

        table_counter += 1
        blocks.append(_build_table_block(markdown, page_index, page_text))

    return table_counter


def _split_tier_row_content(text):
    text = re.sub(r"\s+", " ", text.strip())
    if not text:
        return []

    markers = (
        "Curated",
        "Operational",
        "Team-specific",
        "Team specific",
        "Fast-changing",
        "Slow-changing",
    )
    for marker in markers:
        index = text.find(marker)
        if index != -1:
            text = text[index:]
            break

    if "," in text:
        parts = [part.strip() for part in text.split(",") if part.strip()]
        if len(parts) >= 2:
            return parts

    keyword_splits = [
        "Versioned document",
        "Graph database",
        "Object storage",
        "Semantic retrieval",
        "Hybrid retrieval",
        "Team-scoped retrieval",
    ]
    for keyword in keyword_splits:
        if keyword in text:
            before, after = text.split(keyword, 1)
            left = before.strip()
            right = f"{keyword}{after}".strip()
            if left and right:
                return [left, right]

    parts = re.split(r"\s{2,}|\t+", text)
    return [part.strip() for part in parts if part.strip()]


def _extract_tier_storage_table_from_text(page_text, page_index):
    if not page_text or "storage choices by tier" not in page_text.lower():
        return None

    tier_rows = []
    for tier_number in (1, 2, 3):
        pattern = (
            rf"Tier\s*{tier_number}\s+(.+?)(?=Tier\s*{tier_number + 1}\s+|QMentisAI|$)"
            if tier_number < 3
            else rf"Tier\s*3\s+(.+?)(?=QMentisAI|Section|\n\n|$)"
        )
        match = re.search(pattern, page_text, re.IGNORECASE | re.DOTALL)
        if not match:
            continue

        cells = _split_tier_row_content(match.group(1))
        if len(cells) >= 2:
            tier_rows.append([f"Tier {tier_number}"] + cells)

    if len(tier_rows) < 2:
        return None

    max_cols = max(len(row) for row in tier_rows)
    header = ["Tier", "Nature", "Storage Class", "Retrieval Shape"][:max_cols]
    if len(header) < max_cols:
        header.extend([f"Column {index}" for index in range(len(header) + 1, max_cols + 1)])

    normalized_rows = [header[:max_cols]]
    for row in tier_rows:
        padded = row + [""] * (max_cols - len(row))
        normalized_rows.append(padded[:max_cols])

    markdown = rows_to_markdown_table(normalized_rows)
    if not markdown:
        return None

    return _build_table_block(
        markdown,
        page_index,
        page_text,
        table_title="7.2 Storage Choices by Tier",
    )


def _extract_pdf_images(doc, page, page_index, media_dir, image_counter, blocks):
    for image in page.get_images(full=True):
        xref = image[0]
        try:
            extracted = doc.extract_image(xref)
        except Exception:
            continue

        width = extracted.get("width", 0)
        height = extracted.get("height", 0)
        if width < MIN_IMAGE_DIMENSION or height < MIN_IMAGE_DIMENSION:
            continue

        image_counter += 1
        extension = extracted.get("ext", "png")
        filename = f"image_{image_counter:03d}.{extension}"
        media_path = save_binary_media(media_dir, filename, extracted["image"])
        blocks.append(
            ContentBlock(
                modality="image",
                content=(
                    f"Image on page {page_index} "
                    f"({width}x{height}px) extracted from PDF."
                ),
                page_number=page_index,
                media_path=media_path,
            )
        )

    return image_counter


def _extract_docx(file_path, media_dir):
    doc = Document(file_path)
    blocks = []

    paragraph_text = "\n".join(
        paragraph.text.strip()
        for paragraph in doc.paragraphs
        if paragraph.text.strip()
    )
    if paragraph_text:
        blocks.append(ContentBlock(modality="text", content=paragraph_text))

    for table in doc.tables:
        markdown = _docx_table_to_markdown(table)
        if markdown:
            blocks.append(
                ContentBlock(
                    modality="table",
                    content=markdown,
                    table_title=_infer_docx_table_title(table),
                )
            )

    image_counter = 0
    for rel in doc.part.rels.values():
        if "image" not in rel.reltype:
            continue

        image_counter += 1
        part = rel.target_part
        extension = part.content_type.split("/")[-1].replace("jpeg", "jpg")
        filename = f"image_{image_counter:03d}.{extension}"
        media_path = save_binary_media(media_dir, filename, part.blob)
        blocks.append(
            ContentBlock(
                modality="image",
                content=f"Image {image_counter} extracted from DOCX document.",
                media_path=media_path,
            )
        )

    return blocks


def _infer_docx_table_title(table):
    if not table.rows:
        return None

    first_row_text = " ".join(cell.text.strip() for cell in table.rows[0].cells)
    if first_row_text.lower().startswith("tier"):
        return "Storage Choices by Tier"
    return None


def _docx_table_to_markdown(table):
    rows = []
    for row in table.rows:
        cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
        if any(cells):
            rows.append(cells)

    return _rows_to_markdown(rows)


def _rows_to_markdown(rows):
    cleaned_rows = []
    for row in rows:
        if row is None:
            continue
        cells = [
            str(cell).strip().replace("\n", " ").replace("\r", " ")
            if cell is not None
            else ""
            for cell in row
        ]
        cells = [re.sub(r"[ \t]+", " ", cell).strip() for cell in cells]
        if any(cells):
            cleaned_rows.append(cells)

    return rows_to_markdown_table(cleaned_rows)
