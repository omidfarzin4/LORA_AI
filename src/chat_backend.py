"""Connects the chat interface (app.py) to the existing agents.

Manager.manager.manager() takes a single prompt and does not accept the chat history.
This module uses the same routing prompt and the same agents, and also passes them the
history and the chosen model, so follow-up questions work.
"""
import asyncio
import importlib.util
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import config
from llm import MODELS, responder_llm
from Local_files.documents import READERS
from Manager.manager import (Notion_agent, QC_Agent, Reader_Agent,
                             Research_Agent, System_prompt as ROUTER_PROMPT)
from Usage import usage
from Users.users import add_user, get_user     # also used by app.py

AGENTS = {"Notion": Notion_agent, "Research": Research_Agent, "Morphotonics": QC_Agent,
          "Reader": Reader_Agent}
GENERAL = "LLM"          # the name the manager uses for "no agent needed"
IMAGE_TYPES = ["png", "jpg", "jpeg", "tif", "tiff", "bmp"]     # for Morphotonics
DOCUMENT_TYPES = [suffix.lstrip(".") for suffix in READERS]    # for Reader

GENERAL_PROMPT = "You are a helpful assistant Lora, answer my question."


@dataclass
class Reply:
    text: str
    agent: str
    images: list = field(default_factory=list)     # paths of pictures the agent made


def quality_control_problems():
    """What the Morphotonics agent still needs before it can analyze images."""
    problems = []
    if importlib.util.find_spec("ultralytics") is None:
        problems.append("the `ultralytics` package is not installed")
    if not (config.PROJECT_ROOT / "models").is_dir():
        problems.append("the `models/` folder with the YOLO files is missing")
    if not hasattr(config, "UPLOADS_DIR"):
        problems.append("`UPLOADS_DIR` is not defined in `config.py`")
    return problems


def save_upload(name, data, username):
    """Save a file in the user's own upload folder and return its path."""
    folder = config.uploads_dir(username)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex[:8]}_{Path(name).name}"
    path.write_bytes(data)
    return str(path)


def is_image(path):
    return Path(path).suffix.lower().lstrip(".") in IMAGE_TYPES


def with_file(text, path):
    """Add the path of an uploaded file to a message, so the agents can open the file."""
    if not path:
        return text
    return f"{text}\n\nUploaded {'image' if is_image(path) else 'document'} path: {path}"


async def _pick_agent(prompt, document=None):
    if document:
        prompt += (f"\n\n(Earlier in this chat the user uploaded the document "
                   f"{Path(document).name}. Choose Reader if this message can be about it.)")
    answer = await responder_llm([{"role": "system", "content": ROUTER_PROMPT},
                                  {"role": "user", "content": prompt}])
    # Small models may add spaces, quotes or a full stop around the name.
    name = re.sub(r"[^a-z]", "", answer.lower())
    return next((agent for agent in AGENTS if agent.lower() == name), GENERAL)


async def _ask(prompt, history, agent, model, on_agent, document, username):
    agent = agent or await _pick_agent(prompt, document)
    if on_agent:
        on_agent(agent)

    if agent in AGENTS:
        messages = await AGENTS[agent](user_request=prompt, model=model, history=history,
                                       username=username)
        return Reply(messages[-1]["content"], agent, messages[-1].get("images", []))

    messages = [{"role": "system", "content": GENERAL_PROMPT}, *history,
                {"role": "user", "content": prompt}]
    text = await responder_llm(messages, model=model or MODELS.get("heavy"))
    return Reply(text, GENERAL)


def ask(prompt, history=(), agent=None, model=None, on_agent=None, document=None,
        username=None):
    """Answer one message.

    history: earlier [{"role", "content"}, ...] messages of this chat.
    agent: a name from AGENTS, GENERAL, or None to let the manager choose.
    model: an LLM name, or None for the project's defaults.
    on_agent: called with the agent's name as soon as it is known.
    document: path of the last document uploaded in this chat; helps to choose the agent.
    username: the signed-in user.
    """
    chosen = agent

    def agent_known(name):
        nonlocal chosen
        chosen = name
        if on_agent:
            on_agent(name)

    usage.current_user.set(username)     # asyncio.run copies this to the agents
    start, error = time.monotonic(), None
    try:
        return asyncio.run(_ask(prompt, list(history), agent, model, agent_known, document,
                                username))
    except BaseException as e:           # also when the user stops the answer
        error = type(e).__name__
        raise
    finally:
        usage.record_message(username, chosen, time.monotonic() - start, error)


def sync_files(username, progress=print):
    """Read the new and edited documents in the user's root directory into Local_files.
    Returns the number of files that were updated."""
    from Local_files import ingest

    return ingest.main(username, progress=progress)


def save_to_memory(history, username):
    """Store the chat in the Memory database, with the user as its owner."""
    from Memory.Chat_Memory import create_chat_session_emb
    from Memory.MemoryDB import Add_to_Memorydb

    # The admin can delete a user who still has a chat open.
    if get_user(username) is None:
        raise ValueError("Your account no longer exists.")
    Add_to_Memorydb(*create_chat_session_emb(history), username)
