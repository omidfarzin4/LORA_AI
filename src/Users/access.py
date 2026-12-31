"""Who may search whose records in the vector databases.

Everyone can search their own files and saved chats, and the files in the shared library
(see Local_files/library.py). Access to a colleague's records is
stored in access.json at the project root, separately for files and chats:

    {"anna": {"files": ["ben"], "chats": []}}      Anna can search Ben's files, not his chats

    python -m Users.access                              # show the rules
    python -m Users.access grant <user> <colleague> files|chats
    python -m Users.access revoke <user> <colleague> files|chats
"""
import argparse
import json
import os

import config
from Local_files import library
from Users.users import get_user

KINDS = ("files", "chats")


def load_access() -> dict:
    if not config.ACCESS_FILE.exists():
        return {}
    return json.loads(config.ACCESS_FILE.read_text())


def allowed_owners(username, kind) -> list[str]:
    """The users whose files or chats this user may search. Empty for an unknown user."""
    _check_kind(kind)
    if not username or get_user(username) is None:
        return []
    granted = load_access().get(username, {}).get(kind, [])
    owners = [username, *(owner for owner in granted if owner != username)]
    if kind == "files" and library.get_folder():
        owners.append(config.LIBRARY_OWNER)
    return owners


def grant(username, owner, kind):
    """Let username search the files or chats of owner."""
    _check_kind(kind)
    for name in (username, owner):
        if get_user(name) is None:
            raise ValueError(f"Unknown user {name!r}: sign up first.")
    if username == owner:
        raise ValueError("Users can always search their own records.")
    rules = load_access()
    owners = rules.setdefault(username, {}).setdefault(kind, [])
    if owner not in owners:
        owners.append(owner)
        _save(rules)


def revoke(username, owner, kind):
    """Take the access away again. Works from the next search."""
    _check_kind(kind)
    rules = load_access()
    owners = rules.get(username, {}).get(kind, [])
    if owner in owners:
        owners.remove(owner)
        _save(rules)


def set_owners(username, kind, owners):
    """Replace the colleagues whose files or chats this user may search."""
    _check_kind(kind)
    for name in (username, *owners):
        if get_user(name) is None:
            raise ValueError(f"Unknown user {name!r}: sign up first.")
    rules = load_access()
    rules.setdefault(username, {})[kind] = [owner for owner in owners if owner != username]
    _save(rules)


def remove_user(username):
    """Remove the user's own access, and everybody's access to this user."""
    rules = load_access()
    rules.pop(username, None)
    for kinds in rules.values():
        for kind, owners in kinds.items():
            kinds[kind] = [owner for owner in owners if owner != username]
    _save(rules)


def _check_kind(kind):
    if kind not in KINDS:
        raise ValueError(f"Unknown kind {kind!r}. Use one of: {', '.join(KINDS)}")


def _save(rules):
    # Replaced in one step, so a search never reads a half-written file.
    temporary = config.ACCESS_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(rules, indent=2))
    os.replace(temporary, config.ACCESS_FILE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="python -m Users.access")
    commands = parser.add_subparsers(dest="command")
    for command in ("grant", "revoke"):
        sub = commands.add_parser(command)
        sub.add_argument("user")
        sub.add_argument("colleague")
        sub.add_argument("kind", choices=KINDS)
    args = parser.parse_args()
    if args.command:
        try:
            {"grant": grant, "revoke": revoke}[args.command](args.user, args.colleague, args.kind)
        except ValueError as e:
            parser.error(str(e))
    print(json.dumps(load_access(), indent=2))
