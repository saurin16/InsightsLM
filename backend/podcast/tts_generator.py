from __future__ import annotations

import re
import uuid

from storage.gcs import upload_bytes


VOICE_BY_SPEAKER = {
    "ALEX": "en-US-Journey-D",
    "SAM": "en-US-Journey-F",
}


def _clean_line(text: str) -> str:
    """Strip citation markers that should not be read aloud."""
    text = re.sub(r"\[SOURCE_\d+\]", "", text)
    text = re.sub(r"\[\d+\]", "", text)
    text = re.sub(r"\(Source\s*\d+\)", "", text, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", text).strip()


def parse_script_turns(script: str) -> list[tuple[str, str]]:
    turns: list[tuple[str, str]] = []
    current_speaker: str | None = None
    current_lines: list[str] = []

    for line in script.splitlines():
        match = re.match(r"^\s*(ALEX|SAM)\s*:\s*(.*)$", line, flags=re.IGNORECASE)
        if match:
            if current_speaker and current_lines:
                turns.append((current_speaker, " ".join(current_lines).strip()))
            current_speaker = match.group(1).upper()
            current_lines = [match.group(2).strip()]
        elif current_speaker and line.strip():
            current_lines.append(line.strip())

    if current_speaker and current_lines:
        turns.append((current_speaker, " ".join(current_lines).strip()))
    return [(speaker, _clean_line(text)) for speaker, text in turns if _clean_line(text)]


def _synthesize_mp3(text: str, voice_name: str) -> bytes:
    from google.cloud import texttospeech

    client = texttospeech.TextToSpeechClient()
    response = client.synthesize_speech(
        request=texttospeech.SynthesizeSpeechRequest(
            input=texttospeech.SynthesisInput(text=text),
            voice=texttospeech.VoiceSelectionParams(language_code="en-US", name=voice_name),
            audio_config=texttospeech.AudioConfig(
                audio_encoding=texttospeech.AudioEncoding.MP3,
                sample_rate_hertz=24000,
            ),
        )
    )
    return response.audio_content


def generate_podcast(script: str, session_id: str, podcast_id: str) -> str:
    """Returns the GCS URI (gs://...) of the uploaded MP3."""
    turns = parse_script_turns(script)
    if not turns:
        raise ValueError("Podcast script did not contain ALEX/SAM turns.")

    audio_segments = [
        _synthesize_mp3(line, VOICE_BY_SPEAKER.get(speaker, "en-US-Journey-D"))
        for speaker, line in turns
    ]
    audio = b"".join(audio_segments)
    gcs_uri = upload_bytes(audio, f"podcasts/{session_id}/{podcast_id}.mp3", "audio/mpeg")
    return gcs_uri

