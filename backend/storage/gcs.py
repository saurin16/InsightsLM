from __future__ import annotations

import re
import uuid
from datetime import timedelta
from pathlib import PurePosixPath

from config import get_settings
from starlette.concurrency import run_in_threadpool


def sanitize_blob_part(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-")
    return cleaned or "source"


def parse_gcs_uri(gcs_uri: str) -> tuple[str, str]:
    if not gcs_uri.startswith("gs://"):
        raise ValueError(f"Expected a gs:// URI, got {gcs_uri!r}")
    path = gcs_uri[5:]
    bucket, _, blob = path.partition("/")
    if not bucket or not blob:
        raise ValueError(f"Invalid GCS URI: {gcs_uri!r}")
    return bucket, blob


def upload_bytes(data: bytes, destination: str, content_type: str | None = None) -> str:
    from google.cloud import storage

    settings = get_settings()
    settings.require_ready(["gcs_bucket_name"])
    client = storage.Client(project=settings.gcp_project_id or None)
    bucket = client.bucket(settings.gcs_bucket_name)
    blob = bucket.blob(destination)
    blob.upload_from_string(data, content_type=content_type)
    return f"gs://{settings.gcs_bucket_name}/{destination}"


async def upload_fastapi_file(file, session_id: str, source_id: str | None = None) -> dict:
    source_id = source_id or str(uuid.uuid4())
    filename = sanitize_blob_part(file.filename or "upload")
    blob_name = str(PurePosixPath("sources") / sanitize_blob_part(session_id) / source_id / filename)
    data = await file.read()
    gcs_uri = await run_in_threadpool(upload_bytes, data, blob_name, file.content_type)
    return {
        "source_id": source_id,
        "source_name": file.filename or filename,
        "mime_type": file.content_type or "application/octet-stream",
        "gcs_uri": gcs_uri,
        "size_bytes": len(data),
    }


def download_bytes(gcs_uri: str) -> bytes:
    from google.cloud import storage

    bucket_name, blob_name = parse_gcs_uri(gcs_uri)
    client = storage.Client(project=get_settings().gcp_project_id or None)
    blob = client.bucket(bucket_name).blob(blob_name)
    return blob.download_as_bytes()


def download_text(gcs_uri: str, encoding: str = "utf-8") -> str:
    return download_bytes(gcs_uri).decode(encoding, errors="replace")


def signed_url(gcs_uri: str, minutes: int = 60) -> str:
    from google.cloud import storage

    bucket_name, blob_name = parse_gcs_uri(gcs_uri)
    client = storage.Client(project=get_settings().gcp_project_id or None)
    blob = client.bucket(bucket_name).blob(blob_name)
    return blob.generate_signed_url(expiration=timedelta(minutes=minutes), method="GET")
