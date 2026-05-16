from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Iterable


_BLOCKED_THIRD_PARTY_MARKERS = (
    "openai",
    "assemblyai",
    "firecrawl",
    "pinecone",
    "anthropic",
    "cohere",
    "weaviate",
    "qdrant",
)


def _load_local_env() -> None:
    """Load local .env files for development without overriding real env vars."""
    candidates = [
        Path.cwd() / ".env",
        Path.cwd().parent / ".env",
        Path(__file__).resolve().parent / ".env",
        Path(__file__).resolve().parent.parent / ".env",
    ]
    seen: set[Path] = set()
    for candidate in candidates:
        candidate = candidate.resolve()
        if candidate in seen or not candidate.exists():
            continue
        seen.add(candidate)
        try:
            from dotenv import load_dotenv

            load_dotenv(candidate, override=False)
        except Exception:
            for raw_line in candidate.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _as_list(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _read_secret(project_id: str, key: str) -> str | None:
    """Resolve a Secret Manager value named like the env var, if available."""
    if not project_id:
        return None
    if not (os.getenv("K_SERVICE") or _as_bool(os.getenv("ENABLE_SECRET_MANAGER_SETTINGS"), False)):
        return None

    try:
        from google.cloud import secretmanager

        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{key}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("utf-8")
    except Exception:
        return None


def _resolve(project_id: str, key: str, default: str = "") -> str:
    return os.getenv(key) or _read_secret(project_id, key) or default


@dataclass(frozen=True)
class Settings:
    gcp_project_id: str
    gcp_region: str = "us-central1"
    gcs_bucket_name: str = ""
    vector_search_index_id: str = ""
    vector_search_endpoint_id: str = ""
    vector_search_deployed_index_id: str = ""
    firestore_collection: str = "insightslm_sessions"
    chunks_collection: str = "insightslm_chunks"
    sources_collection: str = "insightslm_sources"
    podcasts_collection: str = "insightslm_podcasts"
    firebase_api_key: str = ""
    cors_origins: list[str] = field(default_factory=list)

    data_residency_region: str = "us-central1"
    disable_prompt_logging: bool = True
    cmek_key_name: str = ""
    vpc_sc_enabled: bool = False
    no_third_party_apis: bool = True

    gemini_model: str = "gemini-2.5-flash"
    embedding_model: str = "text-multilingual-embedding-002"
    allow_dev_auth: bool = False

    @classmethod
    def load(cls) -> "Settings":
        _load_local_env()
        project_id = (
            os.getenv("GCP_PROJECT_ID")
            or os.getenv("GOOGLE_CLOUD_PROJECT")
            or os.getenv("GCLOUD_PROJECT")
            or ""
        )
        region = _resolve(project_id, "GCP_REGION", "us-central1")
        data_region = _resolve(project_id, "DATA_RESIDENCY_REGION", region)

        return cls(
            gcp_project_id=project_id,
            gcp_region=region,
            gcs_bucket_name=_resolve(project_id, "GCS_BUCKET_NAME", f"insightslm-docs-{project_id}" if project_id else ""),
            vector_search_index_id=_resolve(project_id, "VECTOR_SEARCH_INDEX_ID"),
            vector_search_endpoint_id=_resolve(project_id, "VECTOR_SEARCH_ENDPOINT_ID"),
            vector_search_deployed_index_id=_resolve(
                project_id,
                "VECTOR_SEARCH_DEPLOYED_INDEX_ID",
                _resolve(project_id, "VECTOR_SEARCH_INDEX_ID"),
            ),
            firestore_collection=_resolve(project_id, "FIRESTORE_COLLECTION", "insightslm_sessions"),
            chunks_collection=_resolve(project_id, "CHUNKS_COLLECTION", "insightslm_chunks"),
            sources_collection=_resolve(project_id, "SOURCES_COLLECTION", "insightslm_sources"),
            podcasts_collection=_resolve(project_id, "PODCASTS_COLLECTION", "insightslm_podcasts"),
            firebase_api_key=_resolve(project_id, "FIREBASE_API_KEY"),
            cors_origins=_as_list(
                _resolve(project_id, "CORS_ORIGINS", "https://insightslm.app,http://localhost:5173")
            ),
            data_residency_region=data_region,
            disable_prompt_logging=_as_bool(_resolve(project_id, "DISABLE_PROMPT_LOGGING", "true"), True),
            cmek_key_name=_resolve(project_id, "CMEK_KEY_NAME"),
            vpc_sc_enabled=_as_bool(_resolve(project_id, "VPC_SC_ENABLED", "false"), False),
            no_third_party_apis=_as_bool(_resolve(project_id, "NO_THIRD_PARTY_APIS", "true"), True),
            gemini_model=_resolve(project_id, "GEMINI_MODEL", "gemini-2.5-flash"),
            embedding_model=_resolve(project_id, "EMBEDDING_MODEL", "text-multilingual-embedding-002"),
            allow_dev_auth=_as_bool(_resolve(project_id, "ALLOW_DEV_AUTH", "false"), False),
        )

    def require_ready(self, keys: Iterable[str]) -> None:
        missing = [key for key in keys if not getattr(self, key)]
        if missing:
            joined = ", ".join(missing)
            raise RuntimeError(f"Missing required InsightsLM configuration: {joined}")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.load()


def initialize_vertex_ai(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if not settings.gcp_project_id:
        return
    try:
        import vertexai

        vertexai.init(project=settings.gcp_project_id, location=settings.gcp_region)
    except Exception as exc:
        raise RuntimeError(f"Failed to initialize Vertex AI: {exc}") from exc


def assert_no_third_party_api_config(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if not settings.no_third_party_apis:
        return

    suspicious_keys = ("API_URL", "BASE_URL", "ENDPOINT", "HOST", "TOKEN_URL")
    for key, value in os.environ.items():
        if not value or not key.upper().endswith(suspicious_keys):
            continue
        lowered = value.lower()
        if any(marker in lowered for marker in _BLOCKED_THIRD_PARTY_MARKERS):
            raise RuntimeError(
                f"NO_THIRD_PARTY_APIS is enabled, but {key} points at a blocked provider."
            )
