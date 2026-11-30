"""Vector store (Chroma) + OpenAI embeddings + answer generation."""

import chromadb
from openai import OpenAI

import config

AI_client =OpenAI(base_url=config.BASE_URL, api_key=config.API_KEY)

_chroma = chromadb.PersistentClient(path=config.Notion_DB["path"])
collection = _chroma.get_or_create_collection(
   config.Notion_DB["name"], metadata={"hnsw:space": "cosine"}
)

# SYSTEM_PROMPT = """You answer questions about the user's meeting notes.
# Use only the provided excerpts. If they don't contain the answer, say so .
# Each excerpt starts with the stakeholder, meeting title and date it came from.
# Cite the meetings you used by stakeholder, title and date."""

SYSTEM_PROMPT = """You answer questions about the user's start-up Notion workspace.
Use only the provided excerpts when there is an answer otherwise try to
answer yourself but mention the source is yours. If they don't contain
the answer, say so. Each excerpt starts with the section, page title and last-edited date it came from.
Cite the pages you used by section, title and date if your answers were according to excerpts."""

def embed(texts: list[str]) -> list[list[float]]:
    vectors = []
    for i in range(0, len(texts), 100):  # stay well under the per-request input limit
        resp = AI_client.embeddings.create(
            model=config.EMB_MODEL, input=texts[i : i + 100]
        )
        vectors.extend(d.embedding for d in resp.data)
    return vectors


def search(question: str, k: int = config.TOP_K, stakeholder: str | None = None) -> list[dict]:
    """Top-k matching chunks, optionally limited to one stakeholder's meetings."""
    if collection.count() == 0:
        return []
    res = collection.query(
        query_embeddings=embed([question]),
        n_results=k,
        where={"stakeholder": stakeholder} if stakeholder else None,
    )
    return [
        {**meta, "text": doc, "score": 1 - dist}
        for doc, meta, dist in zip(
            res["documents"][0], res["metadatas"][0], res["distances"][0]
        )
    ]


def stakeholders() -> list[str]:
    metas = collection.get(include=["metadatas"])["metadatas"]
    return sorted({m["stakeholder"] for m in metas})


def answer(question: str, k: int = config.TOP_K, stakeholder: str | None = None) -> dict:
    hits = search(question, k, stakeholder)
    if not hits:
        return {"answer": "No matching pages are indexed. Run ingest.py first.", "sources": []}

    context = "\n\n---\n\n".join(f"Source: {h['url']}\n{h['text']}" for h in hits)
    resp = AI_client.chat.completions.create(
        model=config.MAIN_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Workspace excerpts:\n\n{context}\n\nQuestion: {question}"},
        ],
    )
    sources = {
        h["page_id"]: {"stakeholder": h["stakeholder"], "title": h["title"], "url": h["url"]}
        for h in hits
    }
    return {"answer": resp.choices[0].message.content, "sources": list(sources.values())}
