import os
import sys
from datetime import datetime
from typing import Literal
from fastmcp import FastMCP
from Context.RAG import RAG_from_Local_files, RAG_from_Memory


mcp = FastMCP("Research Server")



# The signed-in user, set by mcp_client.connect(). It is not a tool argument, so the
# planner can't search as somebody else.
USERNAME = os.getenv("LORA_USERNAME")

@mcp.tool()

def search(request: str, data_base: Literal["Memory", "Local files"]):

    """ This tool can search for relevant content in memory or local files database.
    Memory database is the conversation memory of the user from previous chats, and the local files
    are the ingested files from project directory.
    request is the user prompt for querying, data_base is the name of the database.
    """
    search_database = RAG_from_Memory if data_base == "Memory" else RAG_from_Local_files
    return search_database(request, USERNAME, top_k=3)

@mcp.tool()

def current_time():

    """Return the current date and time."""

    return datetime.now().strftime(
        "%d-%m-%Y %H:%M:%S"
    )

@mcp.tool()
def calculate_salary(number_of_hours=48, hourly_wage = 14.7):
    """ Calculate the user's monthly income / salary / earnings in euros.

    Use this whenever the user asks about their income, salary, pay or earnings.
    Defaults are the user's actual job: 48 hours per month at €14.70 per hour.
    """
    salary  = number_of_hours * hourly_wage
    return salary




if __name__ == "__main__":
    print("Starting MCP server..", file=sys.stderr)
    mcp.run()
