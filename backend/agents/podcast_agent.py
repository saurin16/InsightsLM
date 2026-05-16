from __future__ import annotations

import uuid

from config import get_settings, initialize_vertex_ai
from memory.firestore_memory import memory
from podcast.tts_generator import generate_podcast as generate_podcast_audio


PODCAST_INSTRUCTION = """
You are a podcast script writer. Given document summaries, write a
two-host conversational podcast script. Hosts are Alex (curious, asks questions)
and Sam (knowledgeable, explains). Format strictly as:
ALEX: <line>
SAM: <line>
Keep it engaging, 5-8 minutes when read aloud (~900-1200 words total).
Ground every claim in the provided source material.
IMPORTANT: Do NOT include any citation markers, source references, brackets, or
footnotes (such as [1], [SOURCE_1], (Source 3), etc.) anywhere in the script.
Write natural spoken dialogue only — no references, no annotations.
"""


def generate_podcast(session_id: str) -> dict:
    from vertexai.generative_models import GenerationConfig, GenerativeModel

    chunks = memory.list_session_chunks(session_id, limit=40)
    if not chunks:
        raise ValueError("No ready sources are available for podcast generation.")

    source_material = "\n\n".join(
        f"[{index}] {chunk.get('source_name')} page_hint={chunk.get('page_hint')}\n{chunk.get('text', '')}"
        for index, chunk in enumerate(chunks, start=1)
    )
    prompt = f"{PODCAST_INSTRUCTION}\n\nSOURCE MATERIAL:\n{source_material}"

    settings = get_settings()
    initialize_vertex_ai(settings)
    model = GenerativeModel(settings.gemini_model)
    response = model.generate_content([prompt], generation_config=GenerationConfig(temperature=0.5))
    script = (response.text or "").strip()
    podcast_id = str(uuid.uuid4())
    audio_gcs_uri = generate_podcast_audio(script, session_id, podcast_id)
    podcast = {
        "status": "ready",
        "script": script,
        "audio_gcs_uri": audio_gcs_uri,
        "audio_url": f"/api/podcast/{podcast_id}/audio",
    }
    memory.save_podcast(session_id, podcast_id, podcast)
    return {"podcast_id": podcast_id, **podcast}


try:
    from google.adk.agents import Agent

    podcast_agent = Agent(
        name="insightslm_podcast_agent",
        model="gemini-2.5-flash",
        description="Generates grounded two-host podcast scripts and Cloud TTS audio.",
        instruction=PODCAST_INSTRUCTION,
    )
except Exception:
    podcast_agent = None

