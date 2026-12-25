import os
import config
import chromadb
from chromadb.errors import NotFoundError
from llm import embed

Database = chromadb.PersistentClient(path = config.Memory_DB["path"])

try:
     collection = Database.get_collection(config.Memory_DB["name"])
    # collection = Database.get_collection(name="chat_memory")
     print("--- Connected to MemoryDB ---")

     

except Exception as e:
     print(f"Error: {e}")

# print(collection.count())



     
     


def RAG_from_Memory(request,top_k = 3):
    """ This function retreives relevant conversations from MemoryDB !"""
    Database = chromadb.PersistentClient(path = config.Memory_DB["path"])
    try:
         collection = Database.get_collection(config.Memory_DB["name"])
    except NotFoundError:
         # Nothing has been stored yet (e.g. a fresh install): no sources, not an error.
         print("--- Memory_DB is empty ---")
         return [[]], [[]]
    print("--- Connected to Memory_DB ---")
         



    embedded_req = embed(request)

    conversation_results = collection.query(query_embeddings=embedded_req,
                                            n_results=top_k,
                                            include=["documents", "metadatas", "distances", "embeddings"]
                                            )

    doc = conversation_results["documents"]
    meta = conversation_results["metadatas"]
    return doc, meta

def RAG_from_Notion(request,top_k = 3):
    """ This function retreives relevant conversations from MemoryDB !"""
    Database = chromadb.PersistentClient(path = config.Notion_DB["path"])
    try:
         collection = Database.get_collection(config.Notion_DB["name"])
    except NotFoundError:
         # Nothing has been stored yet (e.g. a fresh install): no sources, not an error.
         print("--- Notion_DB is empty ---")
         return [[]], [[]]
    print("--- Connected to Notion_DB ---")

    embedded_req = embed(request)

    conversation_results = collection.query(query_embeddings=embedded_req,
                                            n_results=top_k,
                                            include=["documents", "metadatas", "distances", "embeddings"]
                                            )

    doc = conversation_results["documents"]
    meta = conversation_results["metadatas"]
    return doc, meta

def RAG_from_Local_files(request,top_k = 3):
    """ This function retreives relevant chunks of the users' PDF files from Local_files !"""
    Database = chromadb.PersistentClient(path = config.Local_files_DB["path"])
    collection = Database.get_or_create_collection(config.Local_files_DB["name"],
                                                   metadata={"hnsw:space": "cosine"})
    print("--- Connected to Local_files ---")
    if collection.count() == 0:
         return [[]], [[]]

    embedded_req = embed(request)

    results = collection.query(query_embeddings=embedded_req,
                               n_results=min(top_k, collection.count()),
                               include=["documents", "metadatas", "distances"]
                               )

    doc = results["documents"]
    meta = results["metadatas"]
    return doc, meta


# txt = "I want to get a Visa from IND"
# doc, _ = RAG_from_Notion(txt,top_k=2)
# print(doc[0][1])