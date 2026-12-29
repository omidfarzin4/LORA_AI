from langgraph.graph import (StateGraph,
                             START,
                             END)
from Agent.state import AgentState
from Agent.QualityControl.planner import planner
from Agent.QualityControl.executor import execute_action
from Agent.responder import respond


def create_node_planner(client):
    async def node_planner(state: AgentState):
        action = await planner(state=state, client=client)
        return {"next_action": action}
    return node_planner


def create_node_tool(client):

    async def node_tool(state: AgentState):
        res, images = await execute_action(Client=client, state=state)

        

        return {"observation": (state["observation"] + [{"action": state["next_action"],
                                                         "step_number": state["current_attempt"],
                                                         "result": res,
                                                         "images": images}]
                                ),
                "current_attempt": (state["current_attempt"] + 1),
                "action_list": (state["action_list"] + [state["next_action"]])
                }
    return node_tool


async def node_responder(state: AgentState):
    answer = await respond(state)
    return {"final_answer": answer,
            "history":(state["history"]+ 
                       [{"role":"user","content":state["user_prompt"]},
                        {"role":"assistant","content":answer}])}



def route_from_planner(state: AgentState):

    action = state["next_action"]

    # Works whether the planner returns the string "FINISH"
    # or a dict like {"tool": "FINISH", "arguments": {...}}
    if action == "FINISH":
        return "finish"
    if isinstance(action, dict) and action.get("tool") == "FINISH":
        return "finish"
    return "proceed"


def route_after_tool(state: AgentState):
    return "stop" if state["current_attempt"] >= state["max_attempts"] else "proceed"


def build_graph(client):

    builder = StateGraph(AgentState)
    builder.add_node("planner", create_node_planner(client))
    builder.add_node("tool", create_node_tool(client))
    builder.add_node("responder", node_responder)

    builder.add_edge(START, "planner")
    builder.add_conditional_edges("planner", route_from_planner,
                                  {"finish": "responder",
                                   "proceed": "tool"})
    builder.add_conditional_edges("tool", route_after_tool,
                                  {"stop": "responder",
                                   "proceed": "planner"})
    builder.add_edge("responder", END)
    return builder.compile()
