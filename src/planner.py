from mcp_client import connect,discover_tools,disconnect
# from llm import chat, OPENAI_MODELS
from Memory.Chat_Memory import string_from_msg
from llm import planner_llm
import json
import asyncio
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


# async def planner(state, client):
#     tools = await discover_tools(client)
#     tool_names = {tool.name for tool in tools}

#     system_prompt = """
# You are an AI planner. Choose the next action for the user's request.

# Rules:
# 1. Select at most ONE tool per step, using its name exactly as written in the tool list.
# 2. The question may have several parts. Each part that needs a tool must have a
#    matching entry in Previous actions before you choose FINISH.
# 3. LIVE DATA (this rule overrides rule 6): you do NOT know the current date, time or any
#    other live value. If the question needs one, you MUST call a tool for it before FINISH,
#    even if the Available sources contain an answer: those are old and out of date.
# 4. Never repeat a tool call that already succeeded with the same arguments.
# 5. If a tool needs arguments you don't have (from the question or the sources), do not invent them.
#    Choose FINISH instead.
# 6. Check the Available sources first (the user's Notion pages and past conversations from Memory).
#    They are search results and may be irrelevant: use only the ones that relate to the question.
#    - If the relevant sources already answer a part of the question that is not live data
#      (see rule 3), do not call a tool for that part.
#    - Sources may supply arguments for a tool (names, numbers, dates mentioned in them).
#    - If the question is about the user's own data and no source covers it, use a tool if one fits.
# 7. Do not explain. Respond with JSON only, in one of these forms:
# {"tool": "<tool name>", "arguments": {...}}
# {"tool": "FINISH"}
# """
#     user_prompt = f"""
# User Question:
# {state["user_prompt"]}
# ===============
# List of Available tools:
# {_make_tool_description(tools)}
# ===============
# Previous actions:
# {format_observations(state["observation"])}
# ===============
# Available sources:
# {format_sources(state["memory"])}
# """
#     messages = [
#         {"role": "system", "content": system_prompt},
#         {"role": "user", "content": user_prompt},
#     ]

#     reply = await chat(messages, model=state.get("model") )
#     plan = _parse_plan(reply)

#     if plan["tool"] != "FINISH" and plan["tool"] not in tool_names:
#         print(f"Planner chose unknown tool {plan['tool']!r}, finishing.")
#         return FINISH
#     return plan


SOURCES = {
    "Notion": "the user's start-up Notion workspace: company pages, meetings, "
              "stakeholders, plans, tasks and notes.",
    "Local_files": "a shared database of PDF files (papers, reports, manuals, "
                   "contracts and other documents) that the users keep on their computers.",
}


async def choose_sources(user_request, allowed, history=None):
    """Decide which knowledge bases to search for this request.

    allowed: the source names the agent may pick from (keys of SOURCES).
    Returns a sub-list of allowed. If the LLM fails, every allowed source is searched.
    """
    if not allowed:
        return []
    system_prompt = """
You decide which knowledge bases to search to answer the user's question.
Choose every source that could help. Choose none for small talk, general knowledge,
or live data such as the current date or time.
Do not explain. Respond with JSON only, in this form:
{"tool": "SEARCH", "sources": ["<source name>", ...]}
"""
    user_prompt = f"""
User Question:
{user_request}
===============
Available sources:
{"".join(f"- {name} : {SOURCES[name]}" + chr(10) for name in allowed)}
===============
Current session chat history:
{string_from_msg(history or [])}
"""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    try:
        plan = _parse_plan(await planner_llm(messages=messages))
    except Exception as e:
        print(f"Source router failed, searching all sources: {e!r}")
        return list(allowed)
    if "sources" not in plan:
        return list(allowed)
    chosen = [s for s in plan["sources"] if s in allowed]
    print(f"Source router chose: {chosen}")
    return chosen


async def planner(state, client):
    tools = await discover_tools(client)
    tool_names = {tool.name for tool in tools}

    system_prompt = """
You are an AI planner. Choose the next action for the user's request.

Rules:
1. Select at most ONE tool per step, using its name exactly as written in the tool list.
2. The question may have several parts. Each part that needs a tool must have a
   matching entry in Previous actions before you choose FINISH.
3. LIVE DATA (this rule overrides rule 6): you do NOT know the current date, time or any
   other live value. If the question needs one, you MUST call a tool for it before FINISH,
   even if the Available sources contain an answer: those are old and out of date.
4. Never repeat a tool call that already succeeded with the same arguments.
5. If a tool needs arguments you don't have (from the question or the sources), do not invent them.
   Choose FINISH instead.
6. Check the Available sources first (the user's Notion pages, the users' PDF files from Local_files,
   past conversations from Memory, and current session history).
   They are search results and may be irrelevant: use only the ones that relate to the question.
   - If the relevant sources already answer a part of the question that is not live data
     (see rule 3), do not call a tool for that part.
   - Sources may supply arguments for a tool (names, numbers, dates mentioned in them).
   - If the question is about the user's own data and no source covers it, use a tool if one fits.
7. If the question is about the Uploaded image, pass its path exactly as written to the image
   tool. If there is no uploaded image, never invent a path. If the question is not about the
   image, ignore it.
8. Do not explain. Respond with JSON only, in one of these forms:
{"tool": "<tool name>", "arguments": {...}}
{"tool": "FINISH"}
"""
    user_prompt = f"""
User Question:
{state["user_prompt"]}
===============
Uploaded image:
{state.get("image_path") or "None"}
===============
List of Available tools:
{_make_tool_description(tools)}
===============
Previous actions:
{format_observations(state["observation"])}
===============
Available sources:
{format_sources(state["memory"])} 
===============
Current session chat history:
{string_from_msg(state["history"])}

"""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    reply = await planner_llm(messages=messages)
    plan = _parse_plan(reply)

    if plan["tool"] != "FINISH" and plan["tool"] not in tool_names:
        print(f"Planner chose unknown tool {plan['tool']!r}, finishing.")
        return FINISH
    return plan
















# ==============================================
def main():
    prompt = input("Prompt: ")
    state = {
        "user_prompt": prompt,
        "observation": [],                  # no previous actions
        "memory": [],                       # no Notion/Memory search results
        "model": OPENAI_MODELS["openai"],   # gpt-5.5
    }

    async def run():
        client = await connect()
        try:
            tools = await discover_tools(client)
            print("\nTools the planner can see:")
            for t in tools:
                print(f"  - {t.name}")

            action = await planner(state, client)
            print("\nPlanner action:")
            print(json.dumps(action, indent=2, ensure_ascii=False))
        finally:
            await disconnect(client)

    asyncio.run(run())


if __name__ == "__main__":
    main()

# ===================================================