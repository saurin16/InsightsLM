from __future__ import annotations

from io import BytesIO

from config import get_settings, initialize_vertex_ai
from ingestion.chunking import build_chunks
from storage.gcs import download_bytes, download_text


EXTRACT_PROMPT = """Extract all text content from this document. Preserve section
headers by prefixing them with ##. Preserve table content as pipe-delimited
rows. Return only the extracted text, no commentary."""

_MIN_PDF_TEXT_CHARS = 200


def _extract_docx(gcs_uri: str) -> str:
    from docx import Document

    data = download_bytes(gcs_uri)
    document = Document(BytesIO(data))
    lines: list[str] = []

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            lines.append(text)

    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                lines.append("| " + " | ".join(cells) + " |")

    return "\n".join(lines)


def _extract_pdf_pypdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages.append(text)
    return "\n\n".join(pages)


def _extract_with_gemini(gcs_uri: str, mime_type: str) -> str:
    from vertexai.generative_models import GenerationConfig, GenerativeModel, Part

    settings = get_settings()
    initialize_vertex_ai(settings)
    model = GenerativeModel(settings.gemini_model)
    response = model.generate_content(
        [EXTRACT_PROMPT, Part.from_uri(gcs_uri, mime_type=mime_type)],
        generation_config=GenerationConfig(temperature=0, max_output_tokens=65536),
    )
    return (response.text or "").strip()


def parse_document(gcs_uri: str, mime_type: str) -> str:
    normalized = (mime_type or "").lower()
    if normalized in {"text/plain", "text/markdown", "text/csv"}:
        return download_text(gcs_uri)
    if normalized in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
    }:
        return _extract_docx(gcs_uri)
    if "pdf" in normalized or normalized == "application/octet-stream":
        data = download_bytes(gcs_uri)
        text = _extract_pdf_pypdf(data)
        if len(text.strip()) >= _MIN_PDF_TEXT_CHARS:
            return text
        # Scanned/image-only PDF — fall back to Gemini OCR
        return _extract_with_gemini(gcs_uri, "application/pdf")
    return _extract_with_gemini(gcs_uri, mime_type or "application/pdf")


def parse_document_chunks(gcs_uri: str, mime_type: str, source_name: str, source_id: str) -> list[dict]:
    text = parse_document(gcs_uri, mime_type)
    return build_chunks(text, source_name, source_id, source_type="document")
