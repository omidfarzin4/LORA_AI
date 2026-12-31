"""Deletes users and their content for the admin page (admin.py).

Only Lora's own copies are deleted, never the documents in someone's folder.
"""
import shutil

import config
from Admin.overview import _collection
from Usage import usage
from Users import access
from Users.users import remove_user


def _records(db_config, owner):
    collection = _collection(db_config)
    if collection:
        collection.delete(where={"user": owner})


def files(owner):
    """The text of the owner's documents in the search database."""
    _records(config.Local_files_DB, owner)


def _chats(owner):
    _records(config.Memory_DB, owner)


def _attachments(owner):
    folder = config.uploads_dir(owner)
    if not folder.is_dir():
        return
    # Pictures made by quality control are in one folder for everybody. Their names start
    # with the name of the attached picture, which is unique.
    stems = tuple(f"{path.stem}_" for path in folder.iterdir())
    annotated = config.UPLOADS_DIR / "annotated"
    if stems and annotated.is_dir():
        for picture in annotated.iterdir():
            if picture.name.startswith(stems):
                picture.unlink()
    shutil.rmtree(folder)


# What can be deleted, with the label on the admin page.
CONTENT = {"Ingested files": files, "Saved chats": _chats,
           "Files attached in the chat": _attachments, "Usage history": usage.delete_user}


def content(owner, kinds):
    if not owner:
        raise ValueError("Choose a user.")
    for kind in kinds:
        CONTENT[kind](owner)


def user(name):
    """Delete the account, the access rules and all content. The account goes first, so
    nothing new is added. If a later step fails, the admin page still lists the name as
    not signed up, and it can be deleted again."""
    remove_user(name)
    access.remove_user(name)
    content(name, CONTENT)
