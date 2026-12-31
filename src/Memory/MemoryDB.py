import os 
import config
from datetime import datetime
import time
import chromadb

Database = chromadb.PersistentClient(path=config.Memory_DB["path"])

def Add_to_Memorydb(embedding,conversation,username):
    """username owns the chat: the access rules (Users/access.py) decide who else can search it."""
    if not username:
        raise ValueError("A saved chat needs an owner.")

    collection  = Database.get_or_create_collection(name = config.Memory_DB["name"])

    now = datetime.now()
    # Timestamp-based ID: unique even if entries are deleted later.
    ids = f"msg_{now.strftime('%Y%m%d_%H%M%S_%f')}"


    metadatas=[{
            "user": username,

            "date": now.isoformat(),          # for reading/printing
            "timestamp": now.timestamp(),     # for filtering/sorting
        }]
    collection.add(ids=ids,
                   embeddings=embedding,
                   documents=conversation,
                   metadatas=metadatas)


def Query_from_Memorydb(user_input,top_k = 3):
    
    return None