import config
import chromadb
from llm import embed


def _query_collection(db_config, request, top_k):
    """Return (documents, metadatas) for the closest matches, or empty results."""
    client = chromadb.PersistentClient(path=db_config["path"])

    try:
        collection = client.get_collection(db_config["name"])
    except Exception as e:
        print(f"Could not open '{db_config['name']}' at {db_config['path']}: {e}")
        return [[]], [[]]

    count = collection.count()
    print(f"--- Connected to {db_config['name']} ({count} items) ---")
    if count == 0:
        return [[]], [[]]

    results = collection.query(
        query_embeddings=embed(request),
        n_results=min(top_k, count),
        include=["documents", "metadatas", "distances"],
    )
    return results["documents"], results["metadatas"]


def RAG_from_Memory(request, top_k=3):
    """Retrieve relevant past conversations from MemoryDB."""
    return _query_collection(config.Memory_DB, request, top_k)


# def RAG_from_Notion(request, top_k=3):
#     """Retrieve relevant chunks from NotionDB."""
#     return _query_collection(config.Notion_DB, request, top_k)


def RAG_from_Local_files(request, top_k=3):
    """Retrieve relevant chunks of the user's PDF files."""
    return _query_collection(config.Local_files_DB, request, top_k)