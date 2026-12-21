from mcp_client import execute_tool


def _result_to_text(result) -> str:
    if result is None:
        return "No result."
    if result.is_error:
        return "Tool error: " + " ".join(getattr(c, "text", "") for c in result.content)
    if result.data is not None:              # structured output, if the tool provides it
        return str(result.data)
    return "\n".join(c.text for c in result.content if hasattr(c, "text"))


def _result_images(result) -> list:
    """Paths of the pictures a tool made, if any."""
    data = result.structured_content or {}
    return list(data.get("annotated_images") or [])


async def execute_action(Client, state):
    """Run the planned tool. Returns (result text, paths of the pictures it made)."""
    action = state["next_action"]
    if action.get("tool") == "FINISH":
        return "FINISH (no tool needed)", []
    try:
        res = await execute_tool(
            client=Client,
            tool_name=action["tool"],
            arguments=action.get("arguments") or {},
        )
        print(f"Action log:\n TOOL : {action["tool"]} \t result: : {res}")
        return _result_to_text(res), _result_images(res)
    except Exception as e:
        # Return the error as the observation so the planner can see it and react
        # (e.g. retry with different arguments or FINISH), instead of a silent None.
        print(f"There was an error: {e!r}")
        return f"Tool error: {e}", []
