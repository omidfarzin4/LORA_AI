

"""MCP client: connects to the Notion MCP server (OAuth) and the local tools server."""
import asyncio
import os
import sys
import tempfile
import traceback
from pathlib import Path

# from cryptography.fernet import Fernet
from dotenv import load_dotenv
from fastmcp import Client


SRC_DIR = Path(__file__).resolve().parents[2]   # Research -> Agent -> src
PROJECT_ROOT = SRC_DIR.parent

load_dotenv(SRC_DIR / ".env")

LOCAL_SERVER_PATH = SRC_DIR / "Agent" / "QualityControl" / "server.py"
if not LOCAL_SERVER_PATH.exists():
    raise FileNotFoundError(f"MCP server not found: {LOCAL_SERVER_PATH}")



config = {
    "mcpServers": {
        "locals": {
            "command": sys.executable,
            "args": [str(LOCAL_SERVER_PATH)],
            # The server does not inherit this, and would use another temporary folder.
            "env": {"TMPDIR": tempfile.gettempdir()},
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