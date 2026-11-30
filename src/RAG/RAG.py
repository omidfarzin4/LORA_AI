from openai import OpenAI
import os
import config
import chromadb

Database = chromadb.PersistentClient(path = config.Memory_DB["path"])

client = OpenAI(base_url=config.BASE_URL, 
                api_key=config.API_KEY)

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
         print("--- Connected to MemoryDB ---")
    except Exception as e:
         print(f"Error: {e}")
         



    response = client.embeddings.create(input=request,
                                        model=config.EMB_MODEL)

    # embedded_req = response.data[0].embedding
    embedded_req = [x.embedding for x in response.data ]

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
          print("--- Connected to MemoryDB ---")
    except Exception as e:
          print(f"Error: {e}")

    response = client.embeddings.create(input=request,
                                        model=config.EMB_MODEL)

    # embedded_req = response.data[0].embedding
    embedded_req = [x.embedding for x in response.data ]

    conversation_results = collection.query(query_embeddings=embedded_req,
                                            n_results=top_k,
                                            include=["documents", "metadatas", "distances", "embeddings"]
                                            )

    doc = conversation_results["documents"]
    meta = conversation_results["metadatas"]
    return doc, meta


# txt = "I want to get a Visa from IND"
# doc, _ = RAG_from_Notion(txt,top_k=2)
# print(doc[0][1])