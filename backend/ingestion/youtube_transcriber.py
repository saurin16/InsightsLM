from __future__ import annotations

import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ingestion.audio_transcriber import transcribe_audio
from ingestion.chunking import build_chunks
from storage.gcs import sanitize_blob_part, upload_bytes


def extract_video_id(url: str) -> str:
    parsed = urlparse(url)
    if parsed.netloc.endswith("youtu.be"):
        return parsed.path.strip("/")
    if "youtube.com" in parsed.netloc:
        query_id = parse_qs(parsed.query).get("v", [""])[0]
        if query_id:
            return query_id
        match = re.search(r"/(?:embed|shorts)/([^/?#]+)", parsed.path)
        if match:
            return match.group(1)
    raise ValueError("Unsupported YouTube URL format")


def _transcript_from_api(video_id: str) -> str:
    from youtube_transcript_api import YouTubeTranscriptApi

    segments = YouTubeTranscriptApi.get_transcript(video_id)
    return " ".join(segment.get("text", "") for segment in segments).strip()


def _fallback_audio_transcript(url: str, session_id: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        output_template = str(Path(tmp) / "%(id)s.%(ext)s")
        subprocess.run(
            ["yt-dlp", "-x", "--audio-format", "wav", "-o", output_template, url],
            check=True,
            capture_output=True,
            text=True,
        )
        audio_files = list(Path(tmp).glob("*.wav"))
        if not audio_files:
            raise RuntimeError("yt-dlp did not produce a WAV file")
        audio = audio_files[0]
        blob_name = f"sources/{sanitize_blob_part(session_id)}/youtube-audio/{uuid.uuid4()}-{audio.name}"
        gcs_uri = upload_bytes(audio.read_bytes(), blob_name, "audio/wav")
        return transcribe_audio(gcs_uri)


def transcribe_youtube(url: str, session_id: str = "shared") -> str:
    video_id = extract_video_id(url)
    try:
        return _transcript_from_api(video_id)
    except Exception:
        return _fallback_audio_transcript(url, session_id)


def transcribe_youtube_chunks(url: str, source_name: str, source_id: str, session_id: str) -> list[dict]:
    transcript = transcribe_youtube(url, session_id=session_id)
    return build_chunks(transcript, source_name, source_id, source_type="youtube")

