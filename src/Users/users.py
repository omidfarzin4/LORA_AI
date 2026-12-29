"""Users of Lora: a username and the root directory where the user keeps PDF files.

Stored in users.json at the project root (no passwords for now).
"""
import json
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
    root = Path(root_dir).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"{root} is not a folder.")

    users = load_users()
    users[username] = {"root_dir": str(root),
                       "created": datetime.now().isoformat()}
    config.USERS_FILE.write_text(json.dumps(users, indent=2))
    return users[username]
