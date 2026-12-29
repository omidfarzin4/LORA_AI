import sys
from datetime import datetime
from typing import Literal
import chromadb
from fastmcp import FastMCP
from llm import embed
import config


mcp = FastMCP("Research Server")



def _query_collection(data_base, request, top_k):
    """Return (documents, metadatas) for the closest matches, or empty results."""

    if data_base == "Memory":
        client = chromadb.PersistentClient(path=config.Memory_DB["path"])

        try:
            collection = client.get_collection(config.Memory_DB["name"])
        except Exception as e:
            print(f"Could not open '{config.Memory_DB['name']}' at {config.Memory_DB['path']}: {e}")
            return [[]], [[]]
    elif data_base == "Local files":
        client = chromadb.PersistentClient(path=config.Local_files_DB["path"])

        try:
            collection = client.get_collection(config.Local_files_DB["name"])
        except Exception as e :
            print(f"Could not open '{config.Local_files_DB['name']}' at {config.Local_files_DB['path']}: {e}")
            return [[]], [[]]
    else:
        raise ValueError("Incorrect database!! Should be only between Local files or Memory")

    count = collection.count()
    print(f"--- Connected to {data_base} ({count} items) ---")
    if count == 0:
        return [[]], [[]]

    results = collection.query(
        query_embeddings=embed(request),
        n_results=min(top_k, count),
        include=["documents", "metadatas", "distances"],
    )
    return results["documents"], results["metadatas"]

@mcp.tool()

def search(request: str, data_base: Literal["Memory", "Local files"]):

    """ This tool can search for relevant content in memory or local files database.
    Memory database is the conversation memory of the user from previous chats, and the local files
    are the ingested files from project directory.
    request is the user prompt for querying, data_base is the name of the database.
    """
    return _query_collection(data_base=data_base,request=request, top_k=3)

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
