from Agent.QualityControl.mcp_client import execute_tool


def _result_to_text(result) -> str:
    if result is None:
        return "No result."
    if result.is_error:
        return "Tool error: " + " ".join(getattr(c, "text", "") for c in result.content)
    if result.data is not None:              # structured output, if the tool provides it
        return str(result.data)
    return "\n".join(c.text for c in result.content if hasattr(c, "text"))


async def execute_action(Client, state):
    action = state["next_action"]
    if action.get("tool") == "FINISH":
        return "FINISH (no tool needed)"
    try:
        res = await execute_tool(
            client=Client,
            tool_name=action["tool"],
            arguments=action.get("arguments") or {},
        )
        print(f"Action log:\n TOOL : {action["tool"]} \t result: : {res}")
        return _result_to_text(res)
    except Exception as e:
        # Return the error as the observation so the planner can see it and react
        # (e.g. retry with different arguments or FINISH), instead of a silent None.
        print(f"There was an error: {e!r}")
        return f"Tool error: {e}"
