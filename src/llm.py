

import asyncio
import logging
import weakref
import os
from openai import OpenAI, AsyncOpenAI, APIError, APITimeoutError, RateLimitError

import config
from Usage.usage import record_model_call

logger = logging.getLogger(__name__)

# AsyncOpenAI clients hold connections tied to the event loop that opened them.
# Streamlit calls asyncio.run() per message, so keep one client per loop.
_async_clients = weakref.WeakKeyDictionary()
_sync_client = None
_sync_client_embb = OpenAI(base_url=config.BASE_URL, api_key=config.API_KEY)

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
EMBEDDING_MODEL = config.EMB_MODEL
DEFAULT_MODEL = config.MAIN_MODEL


def _is_local(model) -> bool:
    local = [m for m in config.RESPONDER_MODEL["local"] if m]
    return model in local


def client_picker(model) -> AsyncOpenAI:
    """Async client for this event loop: local server or OpenAI."""
    loop = asyncio.get_running_loop()
    clients = _async_clients.setdefault(loop, {})
    provider = "local" if _is_local(model) else "openai"
    if provider not in clients:
        if provider == "local":
            clients[provider] = AsyncOpenAI(api_key=config.API_KEY, base_url=config.BASE_URL)
        else:
            if not config.OPENAI_API_KEY:
                raise RuntimeError(f"Model {model!r} needs OpenAI_API_token in .env")
            clients[provider] = AsyncOpenAI(api_key=config.OPENAI_API_KEY)
    return clients[provider]


async def _call(role, messages, model, **kwargs) -> str:
    client = client_picker(model)
    try:
        response = await client.chat.completions.create(
            model=model, messages=messages, **kwargs
        )
    except (RateLimitError, APITimeoutError) as e:
        logger.warning("%s LLM temporarily unavailable (%s): %s", role, model, e)
        raise
    except APIError as e:
        logger.error("%s LLM call failed (%s): %s", role, model, e)
        raise

    record_model_call(role, model, response.usage)

    content = response.choices[0].message.content
    if not content:
        raise ValueError(f"{role} LLM returned an empty response ({model})")
    return content


async def planner_llm(messages, model=None, **kwargs) -> str:
    model = model or config.PLANNER_MODEL["eco"]
    return await _call("Planner", messages, model, **kwargs)


async def responder_llm(messages, model=None, **kwargs) -> str:
    model = model or config.MAIN_MODEL  # same default as llm.chat
    return await _call("Responder", messages, model, **kwargs)


def planner_llm_sync(messages, model=None, **kwargs) -> str:
    """Sync planner call (a sync client isn't tied to an event loop, so one is fine)."""
    global _sync_client
    if _sync_client is None:
        if not config.OPENAI_API_KEY:
            raise RuntimeError("planner_llm_sync needs OpenAI_API_token in .env")
        _sync_client = OpenAI(api_key=config.OPENAI_API_KEY)
    model = model or config.PLANNER_MODEL["eco"]
    response = _sync_client.chat.completions.create(model=model, messages=messages, **kwargs)
    content = response.choices[0].message.content
    if not content:
        raise ValueError(f"Planner LLM returned an empty response ({model})")
    return content

def embed(texts) -> list[list[float]]:
    """Embed one string or a list of strings. Always returns a list of vectors,
    one per input text, in the same order."""
    if isinstance(texts, str):
        texts = [texts]
    vectors = []
    for i in range(0, len(texts), 100):  # stay well under the per-request input limit
        response = _sync_client_embb.embeddings.create(model=EMBEDDING_MODEL,
                                                  input=texts[i : i + 100])
        vectors.extend(d.embedding for d in response.data)
    return vectors

# def manager_llm(messages):
    
