# from fastmcp import Client
# import asyncio



# # config = {
# #     "mcpServers": {
# #         "memory": {                      # local Python server (stdio)
# #             "command": "python",
# #             "args": ["Server/server.py"],
# #         },
# #         "notion": {                      # another local server
# #             "command": "python",
# #             "args": ["Server/notion_server.py"],
# #         },
# #         "weather": {                     # remote server over HTTP
# #             "url": "https://example.com/mcp",
# #         },
# #     }
# # }

# import os
# import sys
# from pathlib import Path

# from cryptography.fernet import Fernet
# from dotenv import load_dotenv
# from fastmcp.client.auth import OAuth
# from key_value.aio.stores.filetree import FileTreeStore
# from key_value.aio.wrappers.encryption import FernetEncryptionWrapper

# load_dotenv(Path(__file__).resolve().parent / ".env")

# NOTION_MCP_URL = "https://mcp.notion.com/mcp"

# # Notion login (OAuth tokens), saved encrypted on disk so you only log in once.
# # The encryption key is MCP_TOKEN_KEY in src/.env.
# TOKEN_DIR = Path(__file__).resolve().parent.parent / ".mcp_tokens"
# _token_key = os.getenv("MCP_TOKEN_KEY")
# if not _token_key:
#     raise RuntimeError("MCP_TOKEN_KEY is missing from src/.env. Generate one with:\n"
#                        "  python -c \"from cryptography.fernet import Fernet; "
#                        "print(Fernet.generate_key().decode())\"")

# notion_auth = OAuth(
#     NOTION_MCP_URL,
#     token_storage=FernetEncryptionWrapper(
#         FileTreeStore(data_directory=TOKEN_DIR),
#         fernet=Fernet(_token_key),
#     ),
# )

# config = {
#     "mcpServers": {
#         "notion": {"url": NOTION_MCP_URL, "auth": notion_auth},
#         "locals": {
#             "command": sys.executable,
#             "args": [str(Path(__file__).resolve().parent / "server.py")],
#         },
#     }
# }

# # SERVER_PATH = Path(__file__).resolve().parent / "Server" / "server.py"
# # SERVER_PATH = Path(__file__).resolve().parent / "server.py"
# async def connect():

#     """
#     Connect to the MCP Server.
#     """

#     client = Client(config)
#     # client = Client("Server/server.py")
  
#     # client = Client(SERVER_PATH)

#     await client.__aenter__()

#     print("Connected to MCP Server.")

#     return client


# async def disconnect(client):

#     """
#     Close the MCP connection.
#     """

#     await client.__aexit__(
#         None,
#         None,
#         None
#     )


# async def discover_tools(client):

#     """
#     Retrieve all tools from the server.
#     """

#     tools = await client.list_tools()

#     return tools


# async def execute_tool(
#     client,
#     tool_name,
#     arguments=None
# ):

#     """
#     Execute a tool.
#     """

#     if arguments is None:

#         arguments = {}

#     result = await client.call_tool(

#         tool_name,

#         arguments

#     )

#     return result


# async def main():
#     client = await connect()
#     try:
#         print("connected to the servers")
#         tools = await discover_tools(client=client)
#         for t in tools:
#             print(f"{t.name}:\t {t.description}")
#     finally:
#         await disconnect(client)


# if __name__ == "__main__":
#     try:
#         asyncio.run(main())
#     except Exception as e:
#         print(f"Error type {e}")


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

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent

load_dotenv(SRC_DIR / ".env")

NOTION_MCP_URL = "https://mcp.notion.com/mcp"
LOCAL_SERVER_PATH = SRC_DIR / "server.py"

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