"""Lora's chat interface. Start it from the project folder with:

    uv run streamlit run src/app.py
"""
import logging
from pathlib import Path

import streamlit as st

import branding
import chat_backend as backend

logger = logging.getLogger(__name__)

AGENT_LABELS = {
    None: "Automatic",
    "Notion": "Notion",
    "Research": "Research",
    "Morphotonics": "Quality control",
    "Reader": "File reader",
    backend.GENERAL: "General chat",
}
AGENT_ICONS = {
    "Notion": ":material/description:",
    "Research": ":material/search:",
    "Reader": ":material/draft:",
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

st.set_page_config(page_title="Lora", page_icon=branding.PAGE_ICON)
branding.show_logo()

state = st.session_state
state.setdefault("username", None)   # the signed-in user
state.setdefault("scan_error", None) # why the last scan of the user's files failed
state.setdefault("messages", [])     # {"role", "content", "agent"?, "file"?, "images"?}
state.setdefault("pending", None)    # the message waiting for an answer
state.setdefault("error", None)
state.setdefault("saved_count", 0)   # how many messages are already in Memory


def chat_history(with_files=False):
    """The chat as LLM messages. with_files adds the paths of uploaded files, so an agent
    can open them again for a follow-up question."""
    return [{"role": m["role"],
             "content": backend.with_file(m["content"], m.get("file") if with_files else None)}
            for m in state.messages]


def last_document():
    files = [m["file"] for m in state.messages if m.get("file")]
    return next((f for f in reversed(files) if not backend.is_image(f)), None)


def new_chat():
    state.messages, state.pending, state.error, state.saved_count = [], None, None, 0


def submit(text, file=None):
    # A failed message that was never answered is replaced by the new one.
    state.pending, state.error = {"text": text, "file": file}, None


def retry():
    state.error = None


def sign_out():
    state.clear()


def scan_files(username):
    """Read the user's documents into Local_files, showing the progress."""
    state.scan_error = None
    with st.status("Reading your documents", expanded=True) as status:
        try:
            updated = backend.sync_files(username, progress=st.write)
        except Exception as e:
            logger.exception("Reading the user's files failed")
            state.scan_error = f"{type(e).__name__}: {e}"
            status.update(label="Your files could not be read", state="error")
        else:
            status.update(label=f"Files are up to date ({updated} updated)",
                          state="complete", expanded=False)


def sign_in(username):
    # A failed scan doesn't block the chat; the sidebar shows what went wrong.
    scan_files(username)
    state.username = username
    st.rerun()


def sign_in_page():
    st.title("Hi, I'm Lora")
    st.write("Enter your username to sign in, or choose a new one to sign up.")
    username = st.text_input("Username").strip()
    if not username:
        return

    known = backend.get_user(username)
    if known:
        st.caption(f":material/folder: {known['root_dir']}")
        if st.button("Sign in", icon=":material/login:", type="primary"):
            sign_in(username)
        return

    st.write(f"**{username}** is new here. Which folder holds your documents?")
    root_dir = st.text_input("Root directory", placeholder="/Users/you/Documents/papers",
                             help="Lora reads every PDF, Word (.docx), PowerPoint (.pptx) and "
                                  "Excel (.xlsx) file in this folder and its subfolders.").strip()
    if st.button("Sign up", icon=":material/person_add:", type="primary", disabled=not root_dir):
        try:
            backend.add_user(username, root_dir)
        except ValueError as e:
            st.error(str(e))
        else:
            sign_in(username)


def save_chat():
    try:
        backend.save_to_memory(chat_history(), state.username)
    except Exception as e:
        logger.exception("Saving to Memory failed")
        st.toast(f"The chat was not saved: {e}", icon=":material/error:")
    else:
        state.saved_count = len(state.messages)
        st.toast("Chat saved to Lora's memory", icon=":material/check:")


def show_message(role, text, agent=None, file=None, images=()):
    with st.chat_message(role, avatar=AVATARS[role]):
        # The system may have deleted a temporary file; then only its name is shown.
        if file and backend.is_image(file) and Path(file).exists():
            st.image(file, width=280)
        elif file:
            # save_upload puts 8 characters and "_" before the original name.
            st.caption(f":material/attach_file: {Path(file).name[9:]}")
        st.markdown(text)
        for image in images:
            if Path(image).exists():
                kind = "Defects" if "_defects_" in Path(image).name else "Components"
                st.image(image, caption=kind)
            else:
                st.caption(f":material/broken_image: {Path(image).name} is no longer available")
        if agent:
            st.caption(f"{AGENT_ICONS[agent]} {AGENT_LABELS[agent]}")


# ---------- sign in ----------
user = backend.get_user(state.username) if state.username else None
if user is None:
    if state.username:      # deleted on the admin page: the next person must not see this chat
        sign_out()
        st.rerun()
    sign_in_page()
    st.stop()

# ---------- sidebar ----------
qc_problems = backend.quality_control_problems()

with st.sidebar:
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

    st.divider()
    st.markdown(f":material/person: **{state.username}**")
    st.caption(f":material/folder: {user['root_dir']}")
    if st.button("Re-scan my files", icon=":material/sync:", width="stretch",
                 help="Reads new and edited documents, so the Research agent can search them."):
        scan_files(state.username)
    if state.scan_error:
        st.warning(f"Your files were not updated. {state.scan_error}")
    st.button("Sign out", icon=":material/logout:", on_click=sign_out, width="stretch")

# ---------- input ----------
# Images are only accepted when the quality control agent can analyze them.
file_types = backend.DOCUMENT_TYPES + ([] if qc_problems else backend.IMAGE_TYPES)
typed = st.chat_input("Message Lora", accept_file=True, file_type=file_types)

if typed:
    file = None
    if typed.files:
        file = backend.save_upload(typed.files[0].name, typed.files[0].getvalue(),
                                   state.username)
    default = "Analyze this image." if file and backend.is_image(file) else "Summarize this document."
    submit(typed.text or default, file)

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
    show_message(message["role"], message["content"], message.get("agent"), message.get("file"),
                 message.get("images", ()))

if state.pending:
    text, file = state.pending["text"], state.pending["file"]
    show_message("user", text, file=file)
    chosen = agent
    if file and agent is None:
        chosen = "Morphotonics" if backend.is_image(file) else "Reader"

    if state.error:
        with st.chat_message("assistant", avatar=AVATARS["assistant"]):
            st.error(f"I couldn't answer that. {state.error}")
            st.button("Try again", icon=":material/refresh:", on_click=retry)
    else:
        with st.chat_message("assistant", avatar=AVATARS["assistant"]):
            status = st.status("Choosing an agent" if chosen is None else "Thinking")
            try:
                reply = backend.ask(
                    backend.with_file(text, file),
                    history=chat_history(with_files=True),
                    agent=chosen,
                    model=model,
                    document=last_document(),
                    username=state.username,
                    on_agent=lambda name: status.update(
                        label=f"{AGENT_LABELS[name]} is working. "
                              "Local models can take a few minutes."),
                )
            except Exception as e:
                logger.exception("Answering failed")
                state.error = f"{type(e).__name__}: {e}"
            else:
                state.messages += [
                    {"role": "user", "content": text, "file": file},
                    {"role": "assistant", "content": reply.text, "agent": reply.agent,
                     "images": reply.images},
                ]
                state.pending = None
        st.rerun()
