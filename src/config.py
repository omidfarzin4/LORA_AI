from dotenv import load_dotenv
from pathlib import Path
import hashlib
import os
import tempfile


load_dotenv()

# Project root (the folder containing src/). Relative DB paths in .env are
# resolved against it, so the same database is used whatever folder you run from.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Uploaded files and annotated images. This is the system's temporary folder: the
# operating system deletes old files itself.
UPLOADS_DIR = Path(tempfile.gettempdir()) / "lora_uploads"


def uploads_dir(username):
    """The folder for one user's uploaded files. Hashed, because a username can hold
    characters that are not allowed in a folder name."""
    return UPLOADS_DIR / hashlib.sha256((username or "").encode()).hexdigest()[:16]


def _db_path(env_name):
    return str(PROJECT_ROOT / os.getenv(env_name))

Notion_API = os.getenv("Notion_API_token")

BASE_URL=os.getenv("BASE_URL")
API_KEY = os.getenv("API_KEY")
OPENAI_API_KEY = os.getenv("OpenAI_API_token")
MAIN_MODEL = os.getenv("MODEL_light")
EMB_MODEL = os.getenv("EMBEDDING_MODEL")
PLANNER_MODEL = {"eco":"gpt-5.5",
                 "pro":"gpt-5.4-mini"}
RESPONDER_MODEL = {"local":[os.getenv("MODEL_light"),os.getenv("MODEL_heavy")],
                   "api":["gpt-5.4-mini","gpt-5.5"]}

Memory_DB = {"path":_db_path("MEMORY_DB_PATH"),
             "name":os.getenv("MEMORY_TABLE_NAME")}

Notion_DB = {"path":_db_path("Notion_DB_PATH"),
             "name":os.getenv("Notion_TABLE_NAME")}

Notion_page_ID = os.getenv("Notion_page_ID")

# Shared database for every user's documents (one Chroma collection: "Local_files").
Local_files_DB = {"path":str(PROJECT_ROOT / os.getenv("LOCAL_FILES_DB_PATH", "./Local_filesdb")),
                  "name":"Local_files"}

# Signed-up users: {username: {"root_dir": ..., "created": ...}}
USERS_FILE = PROJECT_ROOT / "users.json"

# Who may search whose files and chats (see Users/access.py).
ACCESS_FILE = PROJECT_ROOT / "access.json"

# The folder of the shared library (see Local_files/library.py), and the name that owns its
# files in the database. Nobody can sign up with this name.
PROJECT_FILE = PROJECT_ROOT / "project.json"
LIBRARY_OWNER = "Shared library"

# Usage numbers for the admin page (see Usage/usage.py).
USAGE_DB = PROJECT_ROOT / "usage.db"

TOP_K = 5

SYSTEM_PROMPT = f"""
You are my best friend Lora. Anwer my questions following these rules:

1. Answer in a concise way.

2. Tailor you answer based on the relavant memory retreived from the database. 

3. If the memory is not relevant answer based on your knowledge.

4. If you used memory mention the metadata


"""
