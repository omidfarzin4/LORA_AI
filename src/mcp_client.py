from fastmcp import Client




# config = {
#     "mcpServers": {
#         "memory": {                      # local Python server (stdio)
#             "command": "python",
#             "args": ["Server/server.py"],
#         },
#         "notion": {                      # another local server
#             "command": "python",
#             "args": ["Server/notion_server.py"],
#         },
#         "weather": {                     # remote server over HTTP
#             "url": "https://example.com/mcp",
#         },
#     }
# }
from pathlib import Path

# SERVER_PATH = Path(__file__).resolve().parent / "Server" / "server.py"
SERVER_PATH = Path(__file__).resolve().parent / "server.py"
async def connect():

    """
    Connect to the MCP Server.
    """

    # client = Client(config)
    # client = Client("Server/server.py")
  
    client = Client(SERVER_PATH)

    await client.__aenter__()

    print("Connected to MCP Server.")

    return client


async def disconnect(client):

    """
    Close the MCP connection.
    """

    await client.__aexit__(
        None,
        None,
        None
    )


async def discover_tools(client):

    """
    Retrieve all tools from the server.
    """

    tools = await client.list_tools()

    return tools


async def execute_tool(
    client,
    tool_name,
    arguments=None
):

    """
    Execute a tool.
    """

    if arguments is None:

        arguments = {}

    result = await client.call_tool(

        tool_name,

        arguments

    )

    return result

