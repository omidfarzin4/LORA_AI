from typing import TypedDict, Any

class AgentState(TypedDict):
    history:list
    memory:list
    model: Any      # LLM name, or None for the default
    username: Any   # signed-in user, or None
    image_path: Any # picture the user uploaded, or None
    images: list    # pictures made by the tools
    observation: list
    user_prompt: str
    max_attempts: int
    current_attempt: int
    action_list: list
    next_action: Any
    final_answer: str
