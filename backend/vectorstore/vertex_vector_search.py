from __future__ import annotations

from typing import Any

from config import get_settings, initialize_vertex_ai
from memory.firestore_memory import memory


class VertexVectorSearch:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _index(self):
        from google.cloud import aiplatform

        initialize_vertex_ai(self.settings)
        return aiplatform.MatchingEngineIndex(index_name=self.settings.vector_search_index_id)

    def _endpoint(self):
        from google.cloud import aiplatform

        initialize_vertex_ai(self.settings)
        return aiplatform.MatchingEngineIndexEndpoint(index_endpoint_name=self.settings.vector_search_endpoint_id)

    _UPSERT_BATCH = 500

    def upsert_chunks(self, chunks: list[dict], embeddings: list[list[float]], session_id: str) -> None:
        if not chunks:
            return
        self.settings.require_ready(["vector_search_index_id"])

        datapoints: list[dict[str, Any]] = []
        for chunk, embedding in zip(chunks, embeddings, strict=True):
            datapoints.append(
                {
                    "datapoint_id": chunk["chunk_id"],
                    "feature_vector": embedding,
                    "restricts": [
                        {"namespace": "session_id", "allow_list": [session_id]},
                        {"namespace": "source_id", "allow_list": [chunk.get("source_id", "")]},
                    ],
                }
            )

        index = self._index()
        for i in range(0, len(datapoints), self._UPSERT_BATCH):
            index.upsert_datapoints(datapoints=datapoints[i : i + self._UPSERT_BATCH])

    def search_chunks(
        self,
        query_embedding: list[float],
        session_id: str,
        top_k: int = 8,
        query_text: str | None = None,
    ) -> list[dict]:
        if not query_embedding:
            return memory.search_chunks_lexical(session_id, query_text or "", limit=top_k)
        self.settings.require_ready(["vector_search_endpoint_id", "vector_search_deployed_index_id"])

        try:
            from google.cloud.aiplatform.matching_engine.matching_engine_index_endpoint import Namespace

            filters = [Namespace("session_id", [session_id], [])]
        except Exception:
            filters = [{"namespace": "session_id", "allow_list": [session_id]}]

        try:
            response = self._endpoint().find_neighbors(
                deployed_index_id=self.settings.vector_search_deployed_index_id,
                queries=[query_embedding],
                num_neighbors=top_k,
                filter=filters,
            )
        except Exception:
            return memory.search_chunks_lexical(session_id, query_text or "", limit=top_k)

        neighbors = response[0] if response else []
        results: list[dict] = []
        for neighbor in neighbors:
            chunk_id = (
                getattr(neighbor, "id", None)
                or getattr(neighbor, "datapoint_id", None)
                or getattr(getattr(neighbor, "datapoint", None), "datapoint_id", None)
            )
            if not chunk_id:
                continue
            metadata = memory.get_chunk(chunk_id)
            if not metadata:
                continue
            results.append(
                {
                    **metadata,
                    "distance": getattr(neighbor, "distance", None),
                }
            )
        if not results and query_text:
            return memory.search_chunks_lexical(session_id, query_text, limit=top_k)
        return results

    def delete_source(self, session_id: str, source_id: str) -> None:
        chunk_ids = memory.delete_source_chunks(session_id, source_id)
        if chunk_ids and self.settings.vector_search_index_id:
            self._index().remove_datapoints(datapoint_ids=chunk_ids)
        memory.delete_source(session_id, source_id)


vector_search = VertexVectorSearch()
