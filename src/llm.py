"""All LLM calls go through this file: chat models and the embedding model.

To add a chat model later, add it to MODELS (label shown in the dashboard -> model name).

    chat(messages, model)       async chat call (agent: planner, responder)
    chat_sync(messages, model)  same, for synchronous code (Notion/rag.py)
    embed(texts)                embeddings (RAG search, Memory saving, Notion ingest)
"""
import asyncio
import os
import weakref

from openai import AsyncOpenAI, OpenAI

import config  # loads .env


# Local models (BASE_URL / API_KEY): only the ones configured in .env.
LOCAL_MODELS = {label: name for label, name in {
    "light": os.getenv("MODEL_light"),
    "heavy": os.getenv("MODEL_heavy"),
}.items() if name}

# OpenAI models, for the planner and responder only (embeddings stay local).
# Shown only when OpenAI_API_token is set; change the names with
# MODEL_openai / MODEL_openai_mini in .env.
OPENAI_MODELS = {label: name for label, name in {
    "openai": os.getenv("MODEL_openai", "gpt-5.5"),
    "openai-mini": os.getenv("MODEL_openai_mini", "gpt-5.4-mini"),
}.items() if name} if config.OPENAI_API_KEY else {}

MODELS = {**LOCAL_MODELS, **OPENAI_MODELS}

DEFAULT_MODEL = config.MAIN_MODEL

# Not selectable on purpose: the vectors already stored in memorydb/ and
# Notiondb/ were made with this model, and a different one can't search them.
EMBEDDING_MODEL = config.EMB_MODEL

# A synchronous client is not tied to an event loop, so one shared client is fine.
_sync_client = OpenAI(base_url=config.BASE_URL, api_key=config.API_KEY)


# One client per event loop. An AsyncOpenAI client keeps pooled connections tied
# to the loop that opened them, so a client shared across asyncio.run() calls
# (as Streamlit does on every message) fails with "Event loop is closed".
_clients = weakref.WeakKeyDictionary()


def _is_openai(model) -> bool:
    return model in OPENAI_MODELS.values()


def get_client(model=None) -> AsyncOpenAI:
    """The async client for this event loop and provider (OpenAI or local)."""
    loop = asyncio.get_running_loop()
    clients = _clients.setdefault(loop, {})
    provider = "openai" if _is_openai(model) else "local"
    if provider not in clients:
        if provider == "openai":
            clients[provider] = AsyncOpenAI(api_key=config.OPENAI_API_KEY)
        else:
            clients[provider] = AsyncOpenAI(base_url=config.BASE_URL, api_key=config.API_KEY)
    return clients[provider]


async def chat(messages, model=None) -> str:
    """Send chat messages to the LLM and return the reply text.
    model: a model name from MODELS, such as "qwen3:4b" or "gpt-5.5";
    None uses DEFAULT_MODEL. OpenAI models go to OpenAI, the rest to BASE_URL."""
    model = model or DEFAULT_MODEL
    response = await get_client(model).chat.completions.create(model=model,
                                                               messages=messages)
    return response.choices[0].message.content


def chat_sync(messages, model=None) -> str:
    """Synchronous version of chat(), for code that isn't async."""
    response = _sync_client.chat.completions.create(model=model or DEFAULT_MODEL,
                                                    messages=messages)
    return response.choices[0].message.content


def embed(texts) -> list[list[float]]:
    """Embed one string or a list of strings. Always returns a list of vectors,
    one per input text, in the same order."""
    if isinstance(texts, str):
        texts = [texts]
    vectors = []
    for i in range(0, len(texts), 100):  # stay well under the per-request input limit
        response = _sync_client.embeddings.create(model=EMBEDDING_MODEL,
                                                  input=texts[i : i + 100])
        vectors.extend(d.embedding for d in response.data)
    return vectors
