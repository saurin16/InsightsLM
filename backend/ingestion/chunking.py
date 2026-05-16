from __future__ import annotations

import uuid


def recursive_split(text: str, chunk_size: int = 800, chunk_overlap: int = 150) -> list[str]:
    text = " ".join((text or "").replace("\r", "\n").split())
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    separators = ("\n\n", "\n", ". ", "; ", ", ", " ")

    while start < len(text):
        end = min(start + chunk_size, len(text))
        window = text[start:end]
        split_at = -1
        for separator in separators:
            idx = window.rfind(separator)
            if idx > chunk_size * 0.45:
                split_at = idx + len(separator)
                break
        if split_at == -1 or end == len(text):
            split_at = len(window)

        chunk = window[:split_at].strip()
        if chunk:
            chunks.append(chunk)

        if end == len(text):
            break
        start = max(0, start + split_at - chunk_overlap)

    return chunks


def build_chunks(
    text: str,
    source_name: str,
    source_id: str,
    *,
    source_type: str,
    page_hint_start: int = 1,
) -> list[dict]:
    chunks = recursive_split(text)
    return [
        {
            "chunk_id": str(uuid.uuid4()),
            "text": chunk,
            "source_name": source_name,
            "source_id": source_id,
            "source_type": source_type,
            "page_hint": page_hint_start + index,
        }
        for index, chunk in enumerate(chunks)
    ]

