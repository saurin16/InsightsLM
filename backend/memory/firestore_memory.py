from __future__ import annotations

import re
import uuid
from typing import Any

from config import get_settings


class FirestoreMemory:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None

    @property
    def client(self):
        if self._client is None:
            from google.cloud import firestore

            self._client = firestore.Client(project=self.settings.gcp_project_id or None)
        return self._client

    def save_message(self, session_id: str, role: str, content: str, citations: list | None = None) -> dict:
        from google.cloud import firestore

        message_id = str(uuid.uuid4())
        doc = {
            "message_id": message_id,
            "role": role,
            "content": content,
            "citations": citations or [],
            "timestamp": firestore.SERVER_TIMESTAMP,
        }
        (
            self.client.collection(self.settings.firestore_collection)
            .document(session_id)
            .collection("messages")
            .document(message_id)
            .set(doc)
        )
        return doc

    def get_history(self, session_id: str, limit: int = 20) -> list[dict]:
        stream = (
            self.client.collection(self.settings.firestore_collection)
            .document(session_id)
            .collection("messages")
            .order_by("timestamp", direction="DESCENDING")
            .limit(limit)
            .stream()
        )
        rows = [doc.to_dict() for doc in stream]
        return list(reversed(rows))

    def save_source(self, session_id: str, source: dict) -> dict:
        from google.cloud import firestore

        payload = {
            **source,
            "session_id": session_id,
            "updated_at": firestore.SERVER_TIMESTAMP,
            "created_at": source.get("created_at", firestore.SERVER_TIMESTAMP),
        }
        self.client.collection(self.settings.sources_collection).document(source["source_id"]).set(payload, merge=True)
        return payload

    def get_source(self, session_id: str, source_id: str) -> dict | None:
        doc = self.client.collection(self.settings.sources_collection).document(source_id).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        return data if data.get("session_id") == session_id else None

    def list_sources(self, session_id: str) -> list[dict]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        docs = (
            self.client.collection(self.settings.sources_collection)
            .where(filter=FieldFilter("session_id", "==", session_id))
            .stream()
        )
        return [doc.to_dict() for doc in docs]

    def delete_source(self, session_id: str, source_id: str) -> None:
        doc = self.client.collection(self.settings.sources_collection).document(source_id)
        current = doc.get()
        if current.exists and current.to_dict().get("session_id") == session_id:
            doc.delete()

    def save_chunks(self, session_id: str, chunks: list[dict]) -> None:
        from google.cloud import firestore

        batch = self.client.batch()
        for chunk in chunks:
            ref = self.client.collection(self.settings.chunks_collection).document(chunk["chunk_id"])
            batch.set(
                ref,
                {
                    **chunk,
                    "session_id": session_id,
                    "created_at": firestore.SERVER_TIMESTAMP,
                },
            )
        batch.commit()

    def get_chunk(self, chunk_id: str) -> dict | None:
        doc = self.client.collection(self.settings.chunks_collection).document(chunk_id).get()
        return doc.to_dict() if doc.exists else None

    def list_source_chunks(self, session_id: str, source_id: str) -> list[dict]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        docs = (
            self.client.collection(self.settings.chunks_collection)
            .where(filter=FieldFilter("session_id", "==", session_id))
            .where(filter=FieldFilter("source_id", "==", source_id))
            .stream()
        )
        return [doc.to_dict() for doc in docs]

    def list_session_chunks(self, session_id: str, limit: int = 40) -> list[dict]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        docs = (
            self.client.collection(self.settings.chunks_collection)
            .where(filter=FieldFilter("session_id", "==", session_id))
            .limit(limit)
            .stream()
        )
        return [doc.to_dict() for doc in docs]

    def search_chunks_lexical(self, session_id: str, query: str, limit: int = 8) -> list[dict]:
        chunks = self.list_session_chunks(session_id, limit=200)
        terms = {
            term
            for term in re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]{2,}", query.lower())
            if term not in {"the", "and", "for", "with", "that", "this", "from", "what", "when", "where", "how"}
        }
        if not terms:
            return chunks[:limit]

        scored: list[tuple[int, dict]] = []
        for chunk in chunks:
            text = (chunk.get("text") or "").lower()
            score = sum(text.count(term) for term in terms)
            if score:
                scored.append((score, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [{**chunk, "distance": None, "retrieval": "firestore_lexical"} for _, chunk in scored[:limit]]

    def delete_source_chunks(self, session_id: str, source_id: str) -> list[str]:
        chunks = self.list_source_chunks(session_id, source_id)
        batch = self.client.batch()
        for chunk in chunks:
            batch.delete(self.client.collection(self.settings.chunks_collection).document(chunk["chunk_id"]))
        if chunks:
            batch.commit()
        return [chunk["chunk_id"] for chunk in chunks]

    def save_podcast(self, session_id: str, podcast_id: str, payload: dict[str, Any]) -> dict:
        from google.cloud import firestore

        doc = {
            **payload,
            "podcast_id": podcast_id,
            "session_id": session_id,
            "updated_at": firestore.SERVER_TIMESTAMP,
        }
        self.client.collection(self.settings.podcasts_collection).document(podcast_id).set(doc, merge=True)
        return doc

    def get_podcast(self, session_id: str, podcast_id: str) -> dict | None:
        doc = self.client.collection(self.settings.podcasts_collection).document(podcast_id).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        return data if data.get("session_id") == session_id else None

    def get_latest_podcast(self, session_id: str) -> dict | None:
        from google.cloud.firestore_v1.base_query import FieldFilter

        docs = (
            self.client.collection(self.settings.podcasts_collection)
            .where(filter=FieldFilter("session_id", "==", session_id))
            .order_by("updated_at", direction="DESCENDING")
            .limit(1)
            .stream()
        )
        for doc in docs:
            return doc.to_dict()
        return None


memory = FirestoreMemory()
