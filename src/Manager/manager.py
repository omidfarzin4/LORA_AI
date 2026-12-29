
from llm import responder_llm
import os
import asyncio
from Agent.Notion.agent import agent as Notion_agent
from Agent.Research.agent import agent as Research_Agent
from Agent.QualityControl.agent import agent as QC_Agent
from Agent.Reader.agent import agent as Reader_Agent
"""
This block recieves the user query and decides with agent has to be intrigued.
The input is user prompt and the output. 


"""
agent_desc = [{"name":"Notion",
              "skill":"This is a Notion MCP server allowing reading and writing in you Notion profile"},
              {"name":"Research",
               "skill":"This agent can retrieve data from conversation memory and local files and knows salary calculation and exact time."},
               {"name":"Morphotonics",
                "skill":"This is specialized quality control agent for image intensity analysis, defect detection, product yield evaluation."},
                {"name":"Reader",
                 "skill":"This agent is specialized in reading, searching and querying from uploaded documents such as pdf,docs,ppt,and excel"}]

def _agent_desc(agents):
    if isinstance(agents, dict):   # also accept a single agent
        agents = [agents]

    return "\n\n".join(
        f"Agent name : {data['name']}\n"
        f"Description : {data['skill']}"
        for data in agents
    )



System_prompt= f"""
You are an agent manager. Choose which agent should be triggered.
=================
Agent information :

{_agent_desc(agent_desc)}

Rules: 

1. Select at most ONE tool per step, using its name exactly as written in the tool list.
2. Do not explain. Respond with only the agent name.
3. If the question can be answered with general knowledge and without an agent, return LLM.



"""



async def manager(user_prompt,model =os.getenv("MODEL_light")):

    messages =[{"role":"system","content":System_prompt},
               {"role":"user","content":user_prompt}]
    agent_name = await responder_llm(messages)

    if agent_name == "Research":
        print(f"{agent_name} agent is triggered !!\n")
        response = await Research_Agent(user_request=user_prompt)
    elif agent_name == "Notion":
         print(f"{agent_name} agent is triggered !!\n")
         response = await Notion_agent(user_request=user_prompt)
    elif agent_name == "Morphotonics":
         print(f"{agent_name} agent is triggered !!\n")
         response = await QC_Agent(user_request=user_prompt)
    elif agent_name == "Reader":
             print(f"{agent_name} agent is triggered !!\n")
             response = await Reader_Agent(user_request=user_prompt)


    else:
        messages_general = [{"role":"system","content":"You are a helpful assistant Lora, answer the my question."},
                    {"role":"user","content":user_prompt}]
        response = await responder_llm(messages=messages_general,
                                 model = os.getenv("MODEL_heavy"))
    return response




if __name__ == "__main__":
    user = input("input ... = ")
    response = asyncio.run(manager(user))
    print(response)

