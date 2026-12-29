from Agent.QualityControl.graph import build_graph
from Agent.QualityControl.mcp_client import (connect,
                        disconnect)
from Context.RAG import (RAG_from_Memory,
                     RAG_from_Local_files)
from Agent.QualityControl.planner import choose_sources
import asyncio


async def agent(user_request, model=None, use_notion=True,history = None, username=None ):
    """model: LLM name from llm.MODELS (None = default).
    use_notion: allow the agent to search the Notion database for sources.
    username: the signed-in user (None from the command line).
    The agent decides itself whether to search Notion and/or Local_files."""

    # user_request = input(
    #             "\nUser : "
    #         )

    # allowed = (["Notion"] if use_notion else []) + ["Local_files"]
    # sources = await choose_sources(user_request, allowed, history)

    memory = []
    # if "Notion" in sources:
    #     notion_doc,notion_meta = RAG_from_Notion(user_request)
    #     memory.append({"source":"Notion",
    #                    "doc":notion_doc,
    #                    "meta":notion_meta})
    # if "Local_files" in sources:
    #     files_doc,files_meta = RAG_from_Local_files(user_request)
    #     memory.append({"source":"Local_files",
    #                    "doc":files_doc,
    #                    "meta":files_meta})
    # memory_doc,memory_meta = RAG_from_Memory(user_request)
    # memory.append({"source":"Memory",
    #                "doc":memory_doc,
    #                "meta":memory_meta})


    
    client = await connect()
    print("Connected to the MCP server; agent is running !! ")
    try:
        graph = build_graph(client)

        # user_request = input(
        #     "\nUser : "
        # )

        state = {"observation": [],
                 "memory":memory,
                 "model":model,
                 "history":history or [],
                 "username":username,
                 "user_prompt": user_request,
                 "max_attempts": 3,
                 "action_list": [],
                 "current_attempt": 0,
                 "next_action": {},
                 "final_answer": ""}

        result = await graph.ainvoke(state)
        print(f"\nLora : {result['final_answer']}")
        # The planner may analyze the same image twice: show each picture once.
        images = list(dict.fromkeys(path for o in result["observation"] for path in o["images"]))
        return [{"role":"user",
                "content":user_request},
                {"role":"assistant",
                 "content":result["final_answer"],
                 "images":images}]
    finally:
        await disconnect(client)
        print("Disconnected from MCP server!!")


if __name__ == "__main__":
    asyncio.run(agent(user_request=input("\nUser : ")))
