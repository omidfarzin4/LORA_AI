"""Connects the chat interface (app.py) to the existing agents.

Manager.manager.manager() takes a single prompt and does not accept the chat history.
This module uses the same routing prompt and the same agents, and also passes them the
history and the chosen model, so follow-up questions work.
"""
import asyncio
import importlib.util
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

import config
from llm import MODELS, responder_llm
from Manager.manager import (Notion_agent, QC_Agent, Research_Agent,
                             System_prompt as ROUTER_PROMPT)

AGENTS = {"Notion": Notion_agent, "Research": Research_Agent, "Morphotonics": QC_Agent}
GENERAL = "LLM"          # the name the manager uses for "no agent needed"
UPLOADS_DIR = config.PROJECT_ROOT / "uploads"

GENERAL_PROMPT = "You are a helpful assistant Lora, answer my question."


@dataclass
class Reply:
    text: str
    agent: str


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


def save_upload(name, data):
    """Save an uploaded image and return its path."""
    UPLOADS_DIR.mkdir(exist_ok=True)
    ignore = UPLOADS_DIR / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n")      # keep uploaded pictures out of git
    path = UPLOADS_DIR / f"{uuid.uuid4().hex[:8]}_{Path(name).name}"
    path.write_bytes(data)
    return str(path)


async def _pick_agent(prompt):
    answer = await responder_llm([{"role": "system", "content": ROUTER_PROMPT},
                                  {"role": "user", "content": prompt}])
    # Small models may add spaces, quotes or a full stop around the name.
    name = re.sub(r"[^a-z]", "", answer.lower())
    return next((agent for agent in AGENTS if agent.lower() == name), GENERAL)


async def _ask(prompt, history, agent, model, on_agent):
    agent = agent or await _pick_agent(prompt)
    if on_agent:
        on_agent(agent)

    if agent in AGENTS:
        messages = await AGENTS[agent](user_request=prompt, model=model, history=history)
        return Reply(messages[-1]["content"], agent)

    messages = [{"role": "system", "content": GENERAL_PROMPT}, *history,
                {"role": "user", "content": prompt}]
    text = await responder_llm(messages, model=model or MODELS.get("heavy"))
    return Reply(text, GENERAL)


def ask(prompt, history=(), agent=None, model=None, on_agent=None):
    """Answer one message.

    history: earlier [{"role", "content"}, ...] messages of this chat.
    agent: a name from AGENTS, GENERAL, or None to let the manager choose.
    model: an LLM name, or None for the project's defaults.
    on_agent: called with the agent's name as soon as it is known.
    """
    return asyncio.run(_ask(prompt, list(history), agent, model, on_agent))


def save_to_memory(history):
    """Store the chat in the Memory database, like Chatbot.py does on exit."""
    from Memory.Chat_Memory import create_chat_session_emb
    from Memory.MemoryDB import Add_to_Memorydb

    Add_to_Memorydb(*create_chat_session_emb(history))
