from __future__ import annotations

from bs4 import BeautifulSoup

from config import get_settings, initialize_vertex_ai
from ingestion.chunking import build_chunks


URL_PROMPT = """Open and summarize the readable text at this URL for a retrieval corpus.
Preserve factual details, headings, and source-relevant wording. Return only clean text."""


def _scrape_with_grounding(url: str) -> str:
    from vertexai.generative_models import GenerationConfig, GenerativeModel, Tool

    settings = get_settings()
    initialize_vertex_ai(settings)
    model = GenerativeModel(settings.gemini_model)
    try:
        tool = Tool.from_google_search_retrieval()
        response = model.generate_content(
            [f"{URL_PROMPT}\n\nURL: {url}"],
            tools=[tool],
            generation_config=GenerationConfig(temperature=0),
        )
    except TypeError:
        response = model.generate_content(
            [f"{URL_PROMPT}\n\nURL: {url}"],
            generation_config=GenerationConfig(temperature=0),
        )
    return (response.text or "").strip()


def _fetch_and_clean(url: str) -> str:
    import requests

    response = requests.get(url, timeout=25, headers={"User-Agent": "InsightsLM/1.0"})
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
        tag.decompose()
    main = soup.find("main") or soup.body or soup
    text = main.get_text("\n", strip=True)
    return "\n".join(line for line in text.splitlines() if line.strip())


def _clean_html_text(raw_text: str) -> str:
    from vertexai.generative_models import GenerationConfig, GenerativeModel

    settings = get_settings()
    initialize_vertex_ai(settings)
    model = GenerativeModel(settings.gemini_model)
    prompt = f"Clean and structure this raw HTML content into readable text:\n\n{raw_text[:8000]}"
    response = model.generate_content([prompt], generation_config=GenerationConfig(temperature=0))
    return (response.text or raw_text).strip()


def scrape_webpage(url: str) -> str:
    try:
        grounded = _scrape_with_grounding(url)
        if grounded:
            return grounded
    except Exception:
        pass
    raw = _fetch_and_clean(url)
    return _clean_html_text(raw)


def scrape_webpage_chunks(url: str, source_name: str, source_id: str) -> list[dict]:
    text = scrape_webpage(url)
    return build_chunks(text, source_name, source_id, source_type="webpage")

