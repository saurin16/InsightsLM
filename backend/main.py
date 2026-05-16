from __future__ import annotations

import uuid
import logging
from typing import Annotated

import firebase_admin
from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth
from pydantic import BaseModel, HttpUrl
from starlette.concurrency import run_in_threadpool

from agents.podcast_agent import generate_podcast
from agents.qa_agent import answer_question
from config import assert_no_third_party_api_config, get_settings, initialize_vertex_ai
from embeddings.embedder import embed_texts
from ingestion.audio_transcriber import transcribe_audio_chunks
from ingestion.document_parser import parse_document_chunks
from ingestion.web_scraper import scrape_webpage_chunks
from ingestion.youtube_transcriber import transcribe_youtube_chunks
from memory.firestore_memory import memory
from storage.gcs import upload_fastapi_file
from vectorstore.vertex_vector_search import vector_search


settings = get_settings()
security = HTTPBearer(auto_error=True)
app = FastAPI(title="InsightsLM API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins or ["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class UrlRequest(BaseModel):
    url: HttpUrl
    title: str | None = None


class ChatRequest(BaseModel):
    message: str


class PodcastGenerateRequest(BaseModel):
    title: str | None = None


def _init_firebase() -> None:
    if not firebase_admin._apps:
        firebase_admin.initialize_app()


def require_session(credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)]) -> str:
    token = credentials.credentials
    if settings.allow_dev_auth and token == "dev":
        return "dev-session"

    _init_firebase()
    try:
        decoded = auth.verify_id_token(token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Firebase ID token",
        ) from exc
    session_id = decoded.get("sub")
    if not session_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing sub claim")
    return session_id


@app.on_event("startup")
def startup() -> None:
    assert_no_third_party_api_config(settings)
    initialize_vertex_ai(settings)


def _source_record(source_id: str, session_id: str, source_name: str, source_type: str, **extra) -> dict:
    return {
        "source_id": source_id,
        "session_id": session_id,
        "source_name": source_name,
        "source_type": source_type,
        "status": "processing",
        "chunk_count": 0,
        **extra,
    }


def _store_chunks(session_id: str, chunks: list[dict]) -> list[str]:
    """Persist chunks first, then best-effort index them for vector retrieval."""
    warnings: list[str] = []
    memory.save_chunks(session_id, chunks)

    try:
        embeddings = embed_texts([chunk["text"] for chunk in chunks])
        vector_search.upsert_chunks(chunks, embeddings, session_id)
    except Exception as exc:
        message = (
            "Saved source chunks, but Vector Search indexing failed. "
            "Firestore lexical retrieval will be used until the index is streaming-enabled."
        )
        logging.exception("%s Error: %s", message, exc)
        warnings.append(f"{message} Raw error: {exc}")
    return warnings


def _complete_source(session_id: str, source: dict, chunks: list[dict], warnings: list[str] | None = None) -> dict:
    source["status"] = "ready"
    source["chunk_count"] = len(chunks)
    if warnings:
        source["warnings"] = warnings
    memory.save_source(session_id, source)
    return source


def _fail_source(session_id: str, source: dict, exc: Exception) -> None:
    source["status"] = "error"
    source["error"] = str(exc)
    memory.save_source(session_id, source)


def _process_uploaded_source(source_type: str, uploaded: dict, session_id: str) -> tuple[list[dict], list[str]]:
    if source_type == "audio":
        chunks = transcribe_audio_chunks(uploaded["gcs_uri"], uploaded["source_name"], uploaded["source_id"])
    else:
        chunks = parse_document_chunks(
            uploaded["gcs_uri"],
            uploaded["mime_type"],
            uploaded["source_name"],
            uploaded["source_id"],
        )
    warnings = _store_chunks(session_id, chunks)
    return chunks, warnings


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "insightslm-backend",
        "region": settings.gcp_region,
        "privacy": {
            "data_residency_region": settings.data_residency_region,
            "disable_prompt_logging": settings.disable_prompt_logging,
            "vpc_sc_enabled": settings.vpc_sc_enabled,
            "no_third_party_apis": settings.no_third_party_apis,
        },
    }


def _bg_process_uploaded_source(source_type: str, uploaded: dict, session_id: str, source: dict) -> None:
    """Background task: parse, embed, and mark source ready (or error)."""
    try:
        chunks, warnings = _process_uploaded_source(source_type, uploaded, session_id)
        _complete_source(session_id, source, chunks, warnings)
    except Exception as exc:
        logging.exception("Background processing failed for source %s", source.get("source_id"))
        _fail_source(session_id, source, exc)


@app.post("/api/sources/upload")
async def upload_source(
    background_tasks: BackgroundTasks,
    session_id: Annotated[str, Depends(require_session)],
    file: UploadFile = File(...),
) -> dict:
    uploaded = await upload_fastapi_file(file, session_id)
    source_type = "audio" if uploaded["mime_type"].startswith("audio/") else "document"
    source = _source_record(
        uploaded["source_id"],
        session_id,
        uploaded["source_name"],
        source_type,
        mime_type=uploaded["mime_type"],
        gcs_uri=uploaded["gcs_uri"],
        size_bytes=uploaded["size_bytes"],
    )
    memory.save_source(session_id, source)
    background_tasks.add_task(_bg_process_uploaded_source, source_type, uploaded, session_id, source)
    return source


def _bg_youtube(source: dict, url: str, source_name: str, source_id: str, session_id: str) -> None:
    try:
        chunks = transcribe_youtube_chunks(url, source_name, source_id, session_id)
        warnings = _store_chunks(session_id, chunks)
        _complete_source(session_id, source, chunks, warnings)
    except Exception as exc:
        logging.exception("Background processing failed for youtube source %s", source_id)
        _fail_source(session_id, source, exc)


def _bg_webpage(source: dict, url: str, source_name: str, source_id: str, session_id: str) -> None:
    try:
        chunks = scrape_webpage_chunks(url, source_name, source_id)
        warnings = _store_chunks(session_id, chunks)
        _complete_source(session_id, source, chunks, warnings)
    except Exception as exc:
        logging.exception("Background processing failed for webpage source %s", source_id)
        _fail_source(session_id, source, exc)


@app.post("/api/sources/youtube")
def add_youtube_source(
    background_tasks: BackgroundTasks,
    session_id: Annotated[str, Depends(require_session)],
    request: UrlRequest,
) -> dict:
    source_id = str(uuid.uuid4())
    source_name = request.title or str(request.url)
    source = _source_record(source_id, session_id, source_name, "youtube", url=str(request.url))
    memory.save_source(session_id, source)
    background_tasks.add_task(_bg_youtube, source, str(request.url), source_name, source_id, session_id)
    return source


@app.post("/api/sources/webpage")
def add_webpage_source(
    background_tasks: BackgroundTasks,
    session_id: Annotated[str, Depends(require_session)],
    request: UrlRequest,
) -> dict:
    source_id = str(uuid.uuid4())
    source_name = request.title or str(request.url)
    source = _source_record(source_id, session_id, source_name, "webpage", url=str(request.url))
    memory.save_source(session_id, source)
    background_tasks.add_task(_bg_webpage, source, str(request.url), source_name, source_id, session_id)
    return source


@app.get("/api/sources")
def list_sources(session_id: Annotated[str, Depends(require_session)]) -> list[dict]:
    return memory.list_sources(session_id)


@app.get("/api/sources/{source_id}")
def get_source(session_id: Annotated[str, Depends(require_session)], source_id: str) -> dict:
    source = memory.get_source(session_id, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return source


@app.delete("/api/sources/{source_id}")
def delete_source(session_id: Annotated[str, Depends(require_session)], source_id: str) -> dict:
    vector_search.delete_source(session_id, source_id)
    return {"deleted": True, "source_id": source_id}


@app.post("/api/chat")
def chat(session_id: Annotated[str, Depends(require_session)], request: ChatRequest) -> dict:
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    memory.save_message(session_id, "user", request.message, [])
    result = answer_question(request.message, session_id)
    memory.save_message(session_id, "assistant", result["answer"], result.get("citations", []))
    return result


@app.get("/api/chat/history")
def chat_history(session_id: Annotated[str, Depends(require_session)], limit: int = 20) -> list[dict]:
    return memory.get_history(session_id, limit=limit)


@app.get("/api/podcast/latest")
def podcast_latest(session_id: Annotated[str, Depends(require_session)]) -> dict:
    podcast = memory.get_latest_podcast(session_id)
    if not podcast:
        raise HTTPException(status_code=404, detail="No podcast found")
    return podcast


@app.post("/api/podcast/generate")
def podcast_generate(
    session_id: Annotated[str, Depends(require_session)],
    request: PodcastGenerateRequest | None = None,
) -> dict:
    return generate_podcast(session_id)


@app.get("/api/podcast/{podcast_id}")
def podcast_status(session_id: Annotated[str, Depends(require_session)], podcast_id: str) -> dict:
    podcast = memory.get_podcast(session_id, podcast_id)
    if not podcast:
        raise HTTPException(status_code=404, detail="Podcast not found")
    return podcast


@app.get("/api/podcast/{podcast_id}/audio")
def podcast_audio(session_id: Annotated[str, Depends(require_session)], podcast_id: str) -> StreamingResponse:
    from storage.gcs import download_bytes
    podcast = memory.get_podcast(session_id, podcast_id)
    if not podcast:
        raise HTTPException(status_code=404, detail="Podcast not found")
    gcs_uri = podcast.get("audio_gcs_uri")
    if not gcs_uri:
        raise HTTPException(status_code=404, detail="Audio not available")
    data = download_bytes(gcs_uri)
    return StreamingResponse(iter([data]), media_type="audio/mpeg")
