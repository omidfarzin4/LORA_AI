import config
# from llm import chat
from llm import responder_llm
from planner import format_observations, format_sources
from Memory.Chat_Memory import string_from_msg


async def respond(state) -> str:
    """Write the final answer from the question, the retrieved sources and the tool results."""
    user_prompt = f"""
User Question (asked by {state.get("username") or "the user"}):
{state["user_prompt"]}
===============
Sources (search results from the user's Notion, the users' PDF files in Local_files
and past conversations in Memory):
{format_sources(state["memory"])}
===============
Uploaded image:
{state.get("image_path") or "None"}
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
   and its url), from Local_files (give the file name, page and the user who owns it)
   or from Memory (give the date of that conversation).
3. The current date/time and other live values may ONLY come from the tool results.
   Never take them from the sources: any time or date in Memory is from an old conversation.
   If no tool result has the live value, say you could not get it.
4. If no source or tool result covers the question, say so briefly, then answer from
   your own knowledge.
5. If a needed tool failed or was never run, say what you could not find out.
6. For an image analysis, give the main findings: the yield, the waveguides that failed or
   were not inspected, and any waveguide whose intensity stands out. Copy the numbers exactly.
   The annotated pictures are shown to the user below your answer: don't give their paths.
   If the user asks for an image analysis but there is no uploaded image, ask them to attach it.
"""
    messages = [
        {"role": "system", "content": config.SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    return await responder_llm(messages, model=state.get("model"))
