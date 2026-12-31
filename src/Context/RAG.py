import sys

import config
import chromadb
from llm import embed
from Users.access import allowed_owners


def _query_collection(db_config, request, top_k, owners):
    """Return (documents, metadatas) for the closest matches among the records of the
    given owners, or empty results."""
    if not owners:
        return [[]], [[]]
    client = chromadb.PersistentClient(path=db_config["path"])

    # Messages go to stderr: in an MCP server, stdout carries the protocol.
    try:
        collection = client.get_collection(db_config["name"])
    except Exception as e:
        print(f"Could not open '{db_config['name']}' at {db_config['path']}: {e}", file=sys.stderr)
        return [[]], [[]]

    count = collection.count()
    print(f"--- Connected to {db_config['name']} ({count} items) ---", file=sys.stderr)
    if count == 0:
        return [[]], [[]]

    results = collection.query(
        query_embeddings=embed(request),
        n_results=min(top_k, count),
        where={"user": {"$in": owners}},
        include=["documents", "metadatas", "distances"],
    )
    return results["documents"], results["metadatas"]


def RAG_from_Memory(request, username, top_k=3):
    """Retrieve relevant past conversations that this user may search.
    Chats saved without an owner are never returned."""
    return _query_collection(config.Memory_DB, request, top_k, allowed_owners(username, "chats"))


# def RAG_from_Notion(request, top_k=3):
#     """Retrieve relevant chunks from NotionDB."""
#     return _query_collection(config.Notion_DB, request, top_k)


def RAG_from_Local_files(request, username, top_k=3):
    """Retrieve relevant chunks of the documents that this user may search."""
    return _query_collection(config.Local_files_DB, request, top_k,
                             allowed_owners(username, "files"))
