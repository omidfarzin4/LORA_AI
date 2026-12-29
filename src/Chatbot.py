
from Agent.agent import agent

from Memory.Chat_Memory import create_chat_session_emb
from Memory.MemoryDB import Add_to_Memorydb
import asyncio
# messages = [{"role": "system", "content": planner.SYSTEM_PROMPT}]
# messages = [{"role": "system", "content": config.SYSTEM_PROMPT}] ##without planner
history = []


async def main():
    # One event loop for the whole chat: the shared AsyncOpenAI client in
    # planner.py keeps pooled connections tied to the loop that opened them,
    # so calling asyncio.run() per message breaks on the second message.
    while True:

        print("=" * 20)
        user_request = input("\nUser: ").strip()

        if user_request.lower() in ("bye", "exit", "quit"):
            print("Goodbye!")
            if len(history) > 1:
                embedding,conversation = create_chat_session_emb(history)

                Add_to_Memorydb(embedding,conversation)


            break
        if not user_request:
            continue

        res = await agent(user_request=user_request)
        history.extend(res)


if __name__ == "__main__":
    asyncio.run(main())
