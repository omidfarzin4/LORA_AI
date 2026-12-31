"""Records how Lora is used in a small SQLite database (config.USAGE_DB).

Only numbers and names are stored, never what people write or what Lora answers.
A problem with the log is reported but never stops the chat.
"""
import logging
import sqlite3
from contextlib import closing
from contextvars import ContextVar
from datetime import datetime

import config

logger = logging.getLogger(__name__)

# The user whose message is being answered. Model calls are logged deep inside the
# agents, which don't pass the username on.
current_user = ContextVar("current_user", default=None)

_TABLES = """
CREATE TABLE IF NOT EXISTS messages (
    time TEXT NOT NULL, user TEXT, agent TEXT, seconds REAL NOT NULL, error TEXT);
CREATE TABLE IF NOT EXISTS model_calls (
    time TEXT NOT NULL, user TEXT, role TEXT NOT NULL, model TEXT NOT NULL,
    input_tokens INTEGER, output_tokens INTEGER);
"""


def _insert(table, *values):
    try:
        marks = ", ".join("?" * (len(values) + 1))
        with closing(sqlite3.connect(config.USAGE_DB, timeout=5)) as db, db:
            db.executescript(_TABLES)
            db.execute(f"INSERT INTO {table} VALUES ({marks})",
                       (datetime.now().isoformat(timespec="seconds"), *values))
    except sqlite3.Error:
        logger.exception("The usage could not be recorded")


def delete_user(username):
    """Delete everything recorded about this user."""
    if not config.USAGE_DB.exists():
        return
    with closing(sqlite3.connect(config.USAGE_DB, timeout=5)) as db, db:
        db.executescript(_TABLES)
        for table in ("messages", "model_calls"):
            db.execute(f"DELETE FROM {table} WHERE user = ?", (username,))


def record_message(user, agent, seconds, error=None):
    """error: the type of the exception, such as "APIError", or None if it was answered."""
    _insert("messages", user, agent, seconds, error)


def record_model_call(role, model, usage):
    """usage: the token counts in the API's response, or None if the server sends none."""
    _insert("model_calls", current_user.get(), role, model,
            getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None))
