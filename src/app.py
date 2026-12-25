"""Lora's chat interface. Start it from the project folder with:

    uv run streamlit run src/app.py
"""
import logging

import streamlit as st

import chat_backend as backend

logger = logging.getLogger(__name__)

AGENT_LABELS = {
    None: "Automatic",
    "Notion": "Notion",
    "Research": "Research",
    "Morphotonics": "Quality control",
    backend.GENERAL: "General chat",
}
AGENT_ICONS = {
    "Notion": ":material/description:",
    "Research": ":material/search:",
    "Morphotonics": ":material/biotech:",
    backend.GENERAL: ":material/chat:",
}
SUGGESTIONS = {
    ":material/description: Search my Notion": "What are the most recent pages in my Notion?",
    ":material/history: Recall a past chat": "What did we talk about in our previous chats?",
    ":material/payments: Work out my salary": "What is my monthly salary?",
    ":material/schedule: Check the time": "What is the current date and time?",
}
AVATARS = {"user": ":material/person:", "assistant": ":material/auto_awesome:"}

st.set_page_config(page_title="Lora", page_icon=":material/auto_awesome:")

state = st.session_state
state.setdefault("messages", [])     # {"role", "content", "agent"?, "image"?}
state.setdefault("pending", None)    # the message waiting for an answer
state.setdefault("error", None)
state.setdefault("saved_count", 0)   # how many messages are already in Memory


def chat_history():
    return [{"role": m["role"], "content": m["content"]} for m in state.messages]


def new_chat():
    state.messages, state.pending, state.error, state.saved_count = [], None, None, 0


def submit(text, image=None):
    # A failed message that was never answered is replaced by the new one.
    state.pending, state.error = {"text": text, "image": image}, None


def retry():
    state.error = None


def save_chat():
    try:
        backend.save_to_memory(chat_history())
    except Exception as e:
        logger.exception("Saving to Memory failed")
        st.toast(f"The chat was not saved: {e}", icon=":material/error:")
    else:
        state.saved_count = len(state.messages)
        st.toast("Chat saved to Lora's memory", icon=":material/check:")


def show_message(role, text, agent=None, image=None):
    with st.chat_message(role, avatar=AVATARS[role]):
        if image:
            st.image(image, width=280)
        st.markdown(text)
        if agent:
            st.caption(f"{AGENT_ICONS[agent]} {AGENT_LABELS[agent]}")


# ---------- sidebar ----------
qc_problems = backend.quality_control_problems()

with st.sidebar:
    st.title("Lora")
    st.button("New chat", icon=":material/add:", on_click=new_chat, width="stretch",
              disabled=not (state.messages or state.pending))
    unsaved = len(state.messages) > state.saved_count
    st.button("Save chat to memory" if unsaved or not state.messages else "Saved to memory",
              icon=":material/bookmark:", on_click=save_chat, width="stretch",
              disabled=not unsaved,
              help="Lets Lora find this chat again in later conversations.")

    st.divider()
    agent = st.selectbox("Agent", list(AGENT_LABELS), format_func=AGENT_LABELS.get,
                         help="Automatic lets Lora choose the agent for each message.")
    model_label = st.selectbox(
        "Answer model", [None, *backend.MODELS],
        format_func=lambda m: "Default" if m is None else f"{m} ({backend.MODELS[m]})",
        help="The model that writes the answer. Planning keeps using the model in config.py.")
    model = backend.MODELS.get(model_label)

    if agent == "Morphotonics" and qc_problems:
        st.warning("Image analysis is not ready:\n" + "\n".join(f"- {p}" for p in qc_problems))

# ---------- input ----------
if qc_problems:
    typed = st.chat_input("Message Lora")
    text, files = typed, []
else:
    typed = st.chat_input("Message Lora", accept_file=True,
                          file_type=["png", "jpg", "jpeg", "tif", "tiff", "bmp"])
    text, files = (typed.text, typed.files) if typed else (None, [])

if typed:
    image = backend.save_upload(files[0].name, files[0].getvalue()) if files else None
    submit(text or "Analyze this image.", image)

# ---------- conversation ----------
welcome = st.empty()     # one slot, so the suggestions disappear as soon as a chat starts
if not state.messages and not state.pending:
    with welcome.container():
        st.title("Hi, I'm Lora")
        st.write("Ask me anything, or start with one of these.")
        columns = st.columns(2)
        for i, (label, prompt) in enumerate(SUGGESTIONS.items()):
            columns[i % 2].button(label, on_click=submit, args=(prompt,), width="stretch")

for message in state.messages:
    show_message(message["role"], message["content"], message.get("agent"), message.get("image"))

if state.pending:
    text, image = state.pending["text"], state.pending["image"]
    show_message("user", text, image=image)

    if state.error:
        with st.chat_message("assistant", avatar=AVATARS["assistant"]):
            st.error(f"I couldn't answer that. {state.error}")
            st.button("Try again", icon=":material/refresh:", on_click=retry)
    else:
        with st.chat_message("assistant", avatar=AVATARS["assistant"]):
            status = st.status("Choosing an agent" if agent is None and not image else "Thinking")
            try:
                reply = backend.ask(
                    f"{text}\n\nUploaded image path: {image}" if image else text,
                    history=chat_history(),
                    agent="Morphotonics" if image and agent is None else agent,
                    model=model,
                    on_agent=lambda name: status.update(
                        label=f"{AGENT_LABELS[name]} is working. "
                              "Local models can take a few minutes."),
                )
            except Exception as e:
                logger.exception("Answering failed")
                state.error = f"{type(e).__name__}: {e}"
            else:
                state.messages += [
                    {"role": "user", "content": text, "image": image},
                    {"role": "assistant", "content": reply.text, "agent": reply.agent},
                ]
                state.pending = None
        st.rerun()
