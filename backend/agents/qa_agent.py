from __future__ import annotations

import re

from config import get_settings, initialize_vertex_ai
from embeddings.embedder import embed_query
from eval.citation_verifier import verify_citation
from vectorstore.vertex_vector_search import vector_search


QA_INSTRUCTION = """
You are InsightsLM, a precise knowledge assistant.
You ONLY answer from the provided source chunks.
For every factual claim, add an inline citation [SOURCE_N] matching the source label.
If the answer cannot be found in the sources, say: "I could not find this in your uploaded documents."
Never hallucinate. Never answer from general knowledge.
At the end of every response, list: CITATIONS: [SOURCE_N: document_name, page_hint]
"""


def rag_retrieval(query: str, session_id: str) -> str:
    query_embedding = embed_query(query)
    chunks = vector_search.search_chunks(query_embedding, session_id, top_k=8, query_text=query)
    lines: list[str] = []
    for index, chunk in enumerate(chunks, start=1):
        chunk["label"] = f"SOURCE_{index}"
        lines.append(
            f"[SOURCE_{index}] {chunk.get('source_name', 'Unknown source')} "
            f"(page_hint={chunk.get('page_hint', 'n/a')})\n{chunk.get('text', '')}"
        )
    return "\n\n".join(lines)


def _source_payload(chunks: list[dict]) -> list[dict]:
    return [
        {
            "label": chunk.get("label", f"SOURCE_{index}"),
            "source_name": chunk.get("source_name"),
            "source_id": chunk.get("source_id"),
            "chunk_id": chunk.get("chunk_id"),
            "chunk_text": chunk.get("text"),
            "page_hint": chunk.get("page_hint"),
            "distance": chunk.get("distance"),
            "confidence": 1.0,
        }
        for index, chunk in enumerate(chunks, start=1)
    ]


def _verify_answer(answer: str, citations: list[dict]) -> tuple[bool, list[dict]]:
    by_label = {citation["label"]: citation for citation in citations}
    grounded = True
    for sentence in re.split(r"(?<=[.!?])\s+", answer):
        labels = set(re.findall(r"\[(SOURCE_\d+)\]", sentence))
        for label in labels:
            citation = by_label.get(label)
            if not citation:
                grounded = False
                continue
            result = verify_citation(sentence, citation.get("chunk_text") or "")
            citation["confidence"] = max(citation.get("confidence", 0.0), result.get("confidence", 0.0))
            citation["grounded"] = result.get("grounded")
            citation["verification_reason"] = result.get("reason")
            grounded = grounded and bool(result.get("grounded"))
    return grounded, citations


def answer_question(message: str, session_id: str) -> dict:
    from vertexai.generative_models import GenerationConfig, GenerativeModel

    try:
        query_embedding = embed_query(message)
    except Exception:
        query_embedding = []
    chunks = vector_search.search_chunks(query_embedding, session_id, top_k=8, query_text=message)
    if not chunks:
        return {
            "answer": "I could not find this in your uploaded documents.",
            "citations": [],
            "grounded": True,
        }

    for index, chunk in enumerate(chunks, start=1):
        chunk["label"] = f"SOURCE_{index}"

    context = "\n\n".join(
        f"[{chunk['label']}] {chunk.get('source_name', 'Unknown source')} "
        f"(page_hint={chunk.get('page_hint', 'n/a')})\n{chunk.get('text', '')}"
        for chunk in chunks
    )
    prompt = f"{QA_INSTRUCTION}\n\nSOURCE CHUNKS:\n{context}\n\nUSER QUESTION:\n{message}"

    settings = get_settings()
    initialize_vertex_ai(settings)
    model = GenerativeModel(settings.gemini_model)
    response = model.generate_content([prompt], generation_config=GenerationConfig(temperature=0.2))
    answer = (response.text or "").strip() or "I could not find this in your uploaded documents."
    citations = _source_payload(chunks)
    grounded, citations = _verify_answer(answer, citations)
    return {"answer": answer, "citations": citations, "grounded": grounded}


try:
    from google.adk.agents import Agent
    from google.adk.tools import FunctionTool

    qa_agent = Agent(
        name="insightslm_qa_agent",
        model="gemini-2.5-flash",
        description="Retrieves session-scoped source chunks and answers with citations.",
        instruction=QA_INSTRUCTION,
        tools=[FunctionTool(func=rag_retrieval)],
    )
except Exception:
    qa_agent = None
