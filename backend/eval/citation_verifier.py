from __future__ import annotations

import json
import logging
import re

from config import get_settings, initialize_vertex_ai


AUDIT_PROMPT = """You are a citation auditor. Given this CLAIM and SOURCE_CHUNK, determine if
the claim is explicitly supported by the source.
CLAIM: {claim}
SOURCE_CHUNK: {source_chunk}
Respond in JSON only: {{"grounded": true/false, "confidence": 0.0-1.0, "reason": "one sentence"}}"""


def _json_from_text(text: str) -> dict:
    match = re.search(r"\{.*\}", text or "", flags=re.DOTALL)
    if not match:
        return {"grounded": False, "confidence": 0.0, "reason": "Verifier did not return JSON."}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"grounded": False, "confidence": 0.0, "reason": "Verifier returned malformed JSON."}


def verify_citation(claim: str, source_chunk: str) -> dict:
    from vertexai.generative_models import GenerationConfig, GenerativeModel

    settings = get_settings()
    initialize_vertex_ai(settings)
    model = GenerativeModel(settings.gemini_model)
    response = model.generate_content(
        [AUDIT_PROMPT.format(claim=claim, source_chunk=source_chunk[:4000])],
        generation_config=GenerationConfig(temperature=0, response_mime_type="application/json"),
    )
    result = _json_from_text(response.text or "")
    result["grounded"] = bool(result.get("grounded"))
    result["confidence"] = float(result.get("confidence", 0.0))
    logging.info("citation_verification", extra={"grounded": result["grounded"], "confidence": result["confidence"]})
    return result

