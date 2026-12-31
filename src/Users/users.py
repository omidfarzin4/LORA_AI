"""Users of Lora: a username and the root directory where the user keeps documents.

Stored in users.json at the project root (no passwords for now).
"""
import json
import os
from datetime import datetime
from pathlib import Path

import config


def load_users() -> dict:
    if not config.USERS_FILE.exists():
        return {}
    return json.loads(config.USERS_FILE.read_text())


def get_user(username):
    """The user's record {"root_dir": ..., "created": ...}, or None if not signed up."""
    return load_users().get(username)


def add_user(username, root_dir):
    """Sign up a new user. root_dir must be an existing folder."""
    if username.casefold() == config.LIBRARY_OWNER.casefold():
        raise ValueError("This username is reserved. Choose another one.")
    root = Path(root_dir).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"{root} is not a folder.")

    users = load_users()
    users[username] = {"root_dir": str(root),
                       "created": datetime.now().isoformat()}
    _save(users)
    return users[username]


def remove_user(username):
    """Remove the account. Admin/delete.py also removes the user's content."""
    users = load_users()
    if users.pop(username, None):
        _save(users)


def _save(users):
    # Replaced in one step, so nobody reads a half-written file.
    temporary = config.USERS_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(users, indent=2))
    os.replace(temporary, config.USERS_FILE)
