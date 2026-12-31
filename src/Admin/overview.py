"""Collects the data for the admin page (admin.py). Everything here only reads."""
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import chromadb
import pandas as pd
from chromadb.errors import NotFoundError

import config
from Users.users import load_users

FILE_COLUMNS = ["user", "file", "pages", "chunks", "modified", "path"]
MESSAGE_COLUMNS = ["time", "user", "agent", "seconds", "error"]
CALL_COLUMNS = ["time", "user", "role", "model", "input_tokens", "output_tokens"]


def _collection(db_config):
    # Opening a database that doesn't exist would create an empty one.
    if not Path(db_config["path"]).is_dir():
        return None
    try:
        return chromadb.PersistentClient(path=db_config["path"]).get_collection(db_config["name"])
    except NotFoundError:
        return None


def files():
    """One row per ingested file. Pages are the pages, slides, sheets or parts
    that have text."""
    collection = _collection(config.Local_files_DB)
    metas = collection.get(include=["metadatas"])["metadatas"] if collection else []
    if not metas:
        return pd.DataFrame(columns=FILE_COLUMNS)
    table = (pd.DataFrame(metas).groupby(["user", "path"], as_index=False)
             .agg(file=("file", "first"), pages=("page", "nunique"),
                  chunks=("page", "size"), modified=("modified", "max")))
    # The store holds seconds since 1970; show them in this computer's time zone.
    table["modified"] = pd.to_datetime(table["modified"].map(datetime.fromtimestamp))
    return table[FILE_COLUMNS]


def chats():
    """The owner of every saved chat. None for chats saved before owners were recorded."""
    collection = _collection(config.Memory_DB)
    metas = collection.get(include=["metadatas"])["metadatas"] if collection else []
    return pd.Series([(meta or {}).get("user") for meta in metas], dtype=object)


def _read(table, columns):
    if not config.USAGE_DB.exists():
        rows = pd.DataFrame(columns=columns)
    else:
        with closing(sqlite3.connect(config.USAGE_DB, timeout=5)) as db:
            rows = pd.read_sql(f"SELECT * FROM {table}", db)
    rows["time"] = pd.to_datetime(rows["time"])
    return rows


def messages():
    return _read("messages", MESSAGE_COLUMNS)


def model_calls():
    return _read("model_calls", CALL_COLUMNS)


def users(file_table, message_table, chat_owners):
    """One row per signed-up user, with their files and activity."""
    rows = []
    for name, user in load_users().items():
        sent = message_table[message_table["user"] == name]
        rows.append({"user": name, "signed_up": pd.to_datetime(user.get("created")),
                     "files": int((file_table["user"] == name).sum()),
                     "chats": int((chat_owners == name).sum()),
                     "messages": len(sent), "last_active": sent["time"].max(),
                     "folder": user["root_dir"]})
    return pd.DataFrame(rows, columns=["user", "signed_up", "files", "chats", "messages",
                                       "last_active", "folder"])
