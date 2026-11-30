from graph import build_graph
from mcp_client import (connect,
                        disconnect)
from RAG.RAG import (RAG_from_Memory,
                     RAG_from_Notion)
import asyncio


async def agent(user_request):

    # user_request = input(
    #             "\nUser : "
    #         )

    notion_doc,notion_meta = RAG_from_Notion(user_request)
    memory_doc,memory_meta = RAG_from_Memory(user_request)
    memory = [{"source":"Notion",
              "doc":notion_doc,
              "meta":notion_meta},
              {"source":"Memory",
              "doc":memory_doc,
              "meta":memory_meta}]


    
    client = await connect()
    print("Connected to the MCP server; agent is running !! ")
    try:
        graph = build_graph(client)

        # user_request = input(
        #     "\nUser : "
        # )

        state = {"observation": [],
                 "memory":memory,
                 "history":[],
                 "user_prompt": user_request,
                 "max_attempts": 3,
                 "action_list": [],
                 "current_attempt": 0,
                 "next_action": {},
                 "final_answer": ""}

        result = await graph.ainvoke(state)
        print(f"\nRoberta : {result['final_answer']}")
        return [{"role":"user",
                "content":user_request},
                {"role":"assistant",
                 "content":result["final_answer"]}]
    finally:
        await disconnect(client)
        print("Disconnected from MCP server!!")


if __name__ == "__main__":
    asyncio.run(agent(user_request=input("\nUser : ")))
