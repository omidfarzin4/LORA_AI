"""The shared library: one project folder whose documents every signed-up user can search.

It is meant for a SharePoint folder that OneDrive syncs to this computer, but any folder
works. The admin page sets it; it is stored in project.json at the project root. Its files
are kept in the Local_files database under the name config.LIBRARY_OWNER.
"""
import json
import os
from pathlib import Path

import config


def get_folder():
    """The folder as text, or None if there is no shared library."""
    if not config.PROJECT_FILE.exists():
        return None
    return json.loads(config.PROJECT_FILE.read_text()).get("library_dir")


def set_folder(folder):
    """Use this folder as the shared library. None turns the library off."""
    if folder is not None:
        if folder.lower().startswith(("http://", "https://")):
            raise ValueError("This is a web address. Sync the SharePoint folder with OneDrive "
                             "first, then enter the path of the synced folder on this computer.")
        path = Path(folder).expanduser().resolve()
        if not path.is_dir():
            raise ValueError(f"{path} is not a folder.")
        folder = str(path)
    # Replaced in one step, so a search never reads a half-written file.
    temporary = config.PROJECT_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps({"library_dir": folder}, indent=2))
    os.replace(temporary, config.PROJECT_FILE)
    return folder
