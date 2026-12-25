

"""MCP client: connects to the Notion MCP server (OAuth) and the local tools server."""
import asyncio
import os
import sys
import traceback
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import load_dotenv
from fastmcp import Client
from fastmcp.client.auth import OAuth
from key_value.aio.stores.filetree import (
    FileTreeStore,
    FileTreeV1CollectionSanitizationStrategy,
    FileTreeV1KeySanitizationStrategy,
)
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper
SRC_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = SRC_DIR.parent
# SRC_DIR = Path(__file__).resolve().parent
# PROJECT_ROOT = SRC_DIR.parent

load_dotenv(SRC_DIR / ".env")

NOTION_MCP_URL = "https://mcp.notion.com/mcp"
LOCAL_SERVER_PATH = SRC_DIR /"MCP"/"Tools"/ "server.py"

# Notion login (OAuth tokens), saved encrypted on disk so you only log in once.
# The encryption key is MCP_TOKEN_KEY in src/.env.
TOKEN_DIR = PROJECT_ROOT / ".mcp_tokens"


def _build_token_storage():
    """Encrypted on-disk token store.

    The sanitization strategies turn keys such as "https://mcp.notion.com/mcp"
    into safe file names; without them the slashes are treated as folders.
    """
    token_key = os.getenv("MCP_TOKEN_KEY")
    if not token_key:
        raise RuntimeError(
            "MCP_TOKEN_KEY is missing from src/.env. Generate one with:\n"
            '  python -c "from cryptography.fernet import Fernet; '
            'print(Fernet.generate_key().decode())"'
        )

    TOKEN_DIR.mkdir(parents=True, exist_ok=True)
    store = FileTreeStore(
        data_directory=TOKEN_DIR,
        key_sanitization_strategy=FileTreeV1KeySanitizationStrategy(TOKEN_DIR),
        collection_sanitization_strategy=FileTreeV1CollectionSanitizationStrategy(TOKEN_DIR),
    )
    return FernetEncryptionWrapper(store, fernet=Fernet(token_key))


notion_auth = OAuth(NOTION_MCP_URL, token_storage=_build_token_storage())

config = {
    "mcpServers": {
        "notion": {"url": NOTION_MCP_URL, "auth": notion_auth},
        "locals": {
            "command": sys.executable,
            "args": [str(LOCAL_SERVER_PATH)],
        },
    }
}


async def connect():
    """Open a connection to all configured MCP servers and return the client."""
    client = Client(config)
    await client.__aenter__()
    print("Connected to MCP servers.")
    return client


async def disconnect(client):
    """Close the MCP connection."""
    await client.__aexit__(None, None, None)


async def discover_tools(client):
    """Return all tools exposed by the connected servers."""
    return await client.list_tools()


async def execute_tool(client, tool_name, arguments=None):
    """Call a tool by name with the given arguments."""
    return await client.call_tool(tool_name, arguments or {})


async def main():
    client = await connect()
    try:
        tools = await discover_tools(client)
        for t in tools:
            print(f"{t.name}:\t{t.description}")
    finally:
        await disconnect(client)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception:
        traceback.print_exc()