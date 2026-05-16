from __future__ import annotations

from config import get_settings
from ingestion.chunking import build_chunks


def transcribe_audio(gcs_uri: str) -> str:
    from google.cloud.speech_v2 import SpeechClient
    from google.cloud.speech_v2.types import cloud_speech

    settings = get_settings()
    settings.require_ready(["gcp_project_id", "gcp_region"])

    client = SpeechClient()
    recognizer = f"projects/{settings.gcp_project_id}/locations/{settings.gcp_region}/recognizers/_"
    config = cloud_speech.RecognitionConfig(
        auto_decoding_config=cloud_speech.AutoDetectDecodingConfig(),
        language_codes=["en-US"],
        model="chirp_2",
        features=cloud_speech.RecognitionFeatures(enable_automatic_punctuation=True),
    )
    request = cloud_speech.BatchRecognizeRequest(
        recognizer=recognizer,
        config=config,
        files=[cloud_speech.BatchRecognizeFileMetadata(uri=gcs_uri)],
        recognition_output_config=cloud_speech.RecognitionOutputConfig(
            inline_response_config=cloud_speech.InlineOutputConfig()
        ),
    )
    operation = client.batch_recognize(request=request)
    response = operation.result(timeout=3600)

    parts: list[str] = []
    for file_result in response.results.values():
        for result in file_result.transcript.results:
            if result.alternatives:
                parts.append(result.alternatives[0].transcript)
    return " ".join(parts).strip()


def transcribe_audio_chunks(gcs_uri: str, source_name: str, source_id: str) -> list[dict]:
    transcript = transcribe_audio(gcs_uri)
    return build_chunks(transcript, source_name, source_id, source_type="audio")

