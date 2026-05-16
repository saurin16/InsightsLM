from __future__ import annotations

import time
from collections.abc import Iterable

from config import get_settings, initialize_vertex_ai


BATCH_SIZE = 50


def _batched(items: list[str], size: int = BATCH_SIZE) -> Iterable[list[str]]:
    for index in range(0, len(items), size):
        yield items[index : index + size]


def _embed_batch(texts: list[str], task_type: str) -> list[list[float]]:
    from vertexai.language_models import TextEmbeddingInput, TextEmbeddingModel

    settings = get_settings()
    initialize_vertex_ai(settings)
    model = TextEmbeddingModel.from_pretrained(settings.embedding_model)
    inputs = [TextEmbeddingInput(text=text, task_type=task_type) for text in texts]
    embeddings = model.get_embeddings(inputs)
    return [embedding.values for embedding in embeddings]


def embed_texts(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    if not texts:
        return []

    all_embeddings: list[list[float]] = []
    for batch in _batched(texts):
        delay = 1.0
        for attempt in range(5):
            try:
                all_embeddings.extend(_embed_batch(batch, task_type))
                break
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(delay)
                delay *= 2
    return all_embeddings


def embed_query(query: str) -> list[float]:
    result = embed_texts([query], task_type="RETRIEVAL_QUERY")
    return result[0] if result else []

