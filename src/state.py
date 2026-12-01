from typing import TypedDict, Any

class AgentState(TypedDict):
    history:list
    memory:list
    model: Any          # LLM name, or None for the default
    observation: list
    user_prompt: str
    max_attempts: int
    current_attempt: int
    action_list: list
    next_action: Any
    final_answer: str


# memory = {
#     "source":"Notion",
#     "doc":doc,
#     "meta":meta
# }
