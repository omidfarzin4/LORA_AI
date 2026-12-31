import config
# from llm import chat
from llm import responder_llm
# from Agent.planner import format_observations, format_sources
from Memory.Chat_Memory import string_from_msg
import json
import re
FINISH = {"tool": "FINISH"}


def _make_tool_description(tools):
    output = ""
    for tool in tools:
        output += f"- {tool.name} : {tool.description}\n  input: {tool.input_schema}\n"
    return output


def format_observations(observation):
    if not observation:
        return "None yet."
    description = ""
    for o in observation:
        description += f"""
- At step {o["step_number"]}, the following action was taken:

Action : {o["action"]}
Result : {o["result"]}
"""
    return description


# Metadata keys that are noise for the LLM.
_HIDDEN_META = {"page_id", "timestamp", "modified", "path"}
_MAX_DOC_CHARS = 1500


def format_sources(memory):
    """Turn state["memory"] (RAG results from Notion and chat Memory) into prompt text.

    Each entry is {"source": ..., "doc": [[...]], "meta": [[...]]}: Chroma returns one
    inner list per query, and we always send a single query, so we read index 0.
    """
    if not memory:
        return "No sources retrieved."
    text = ""
    for entry in memory:
        docs = (entry.get("doc") or [[]])[0]
        metas = (entry.get("meta") or [[]])[0]
        text += f"\n### Source: {entry['source']}\n"
        if not docs:
            text += "(nothing found)\n"
            continue
        for i, (doc, meta) in enumerate(zip(docs, metas), start=1):
            meta_text = ", ".join(f"{k}: {v}" for k, v in (meta or {}).items()
                                  if k not in _HIDDEN_META)
            if len(doc) > _MAX_DOC_CHARS:
                doc = doc[:_MAX_DOC_CHARS] + " ...[truncated]"
            text += f"\n[{entry['source']} #{i}] ({meta_text})\n{doc}\n"
    return text


def _parse_plan(raw: str) -> dict:
    """Parse the planner's JSON reply. Falls back to FINISH if it can't be parsed."""
    if not raw:
        return FINISH
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    try:
        plan = json.loads(cleaned)
    except json.JSONDecodeError:
        # The model may have wrapped the JSON in extra text: grab the first {...} block.
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            print(f"Planner returned non-JSON output, finishing: {raw!r}")
            return FINISH
        try:
            plan = json.loads(match.group(0))
        except json.JSONDecodeError:
            print(f"Planner returned invalid JSON, finishing: {raw!r}")
            return FINISH
    if not isinstance(plan, dict) or "tool" not in plan:
        return FINISH
    return plan



async def respond(state) -> str:
    """Write the final answer from the question, the retrieved sources and the tool results."""
    user_prompt = f"""
User Question (asked by {state.get("username") or "the user"}):
{state["user_prompt"]}
===============
Sources (search results from the user's Notion, the users' documents in Local_files
and past conversations in Memory):
{format_sources(state["memory"])}
===============
Tool results gathered so far:
{format_observations(state["observation"])}
===============
Current session conversation history:
{string_from_msg(state["history"])}

Answer the user's question:
1. Base your answer on the sources and tool results above. First decide which sources
   actually relate to the question; ignore the rest, since search always returns something.
2. When you use a source, cite it: say whether it came from Notion (give the page title
   and its url), from Local_files (give the file name, the page, slide, sheet or part,
   and the user who owns it)
   or from Memory (give the date of that conversation).
3. The current date/time and other live values may ONLY come from the tool results.
   Never take them from the sources: any time or date in Memory is from an old conversation.
   If no tool result has the live value, say you could not get it.
4. If no source or tool result covers the question, say so briefly, then answer from
   your own knowledge.
5. If a needed tool failed or was never run, say what you could not find out.
"""
    messages = [
        {"role": "system", "content": config.SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    return await responder_llm(messages, model=state.get("model"))
