"""Streamlit dashboard for Lora.

Run from the project root:
    uv run streamlit run dashboard/app.py
"""
import asyncio
import sys
from pathlib import Path

# The agent code lives in src/ and uses flat imports (e.g. `from graph import ...`).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import streamlit as st

import llm
from agent import agent
from Memory.Chat_Memory import create_chat_session_emb
from Memory.MemoryDB import Add_to_Memorydb
from Users.users import get_user, add_user
from Local_files import ingest as local_files


st.set_page_config(page_title="Lora AI", page_icon="💬")


# ---------- Sign in / sign up ----------
def sign_in(username, root_dir):
    """Sync the user's PDF files into Local_files, then open the chat."""
    with st.status(f"Reading the PDF files in {root_dir}...", expanded=True) as status:
        local_files.main(username, progress=st.write)
        status.update(label="Your files are ready.", state="complete")
    st.session_state.username = username
    st.rerun()


if "username" not in st.session_state:
    st.title("LoraAI")
    st.subheader("Sign in")
    username = st.text_input("Username").strip()

    if username:
        user = get_user(username)
        if user:
            st.info(f"Welcome back, {username}. Your files: {user['root_dir']}")
            if st.button("Sign in", type="primary"):
                sign_in(username, user["root_dir"])
        else:
            st.info("New user: choose the local folder where you keep your PDF files.")
            root_dir = st.text_input("Root directory",
                                     placeholder="/Users/you/Documents/papers").strip()
            if st.button("Sign up", type="primary", disabled=not root_dir):
                try:
                    user = add_user(username, root_dir)
                except ValueError as e:
                    st.error(str(e))
                else:
                    sign_in(username, user["root_dir"])
    st.stop()

username = st.session_state.username

if "history" not in st.session_state:
    st.session_state.history = []      # [{"role": ..., "content": ...}, ...]
    st.session_state.saved_upto = 0    # messages already saved to Memory

history = st.session_state.history


# ---------- Sidebar: settings ----------
with st.sidebar:
    st.header(f"👤 {username}")
    st.caption(f"Files: {get_user(username)['root_dir']}")
    if st.button("Re-scan my files", use_container_width=True):
        with st.spinner("Reading your PDF files..."):
            n = local_files.main(username)
        st.success(f"{n} files updated in Local_files.")
    if st.button("Sign out", use_container_width=True):
        st.session_state.clear()
        st.rerun()

    st.divider()
    st.header("Settings")

    if not llm.MODELS:
        st.error("No LLMs configured. Add them to MODELS in src/llm.py.")
        st.stop()

    labels = list(llm.MODELS)
    default = next((i for i, l in enumerate(labels)
                    if llm.MODELS[l] == llm.DEFAULT_MODEL), 0)
    model_label = st.selectbox("LLM", labels, index=default,
                               format_func=lambda l: f"{llm.MODELS[l]} ({l})")

    use_notion = st.toggle("Use Notion database", value=True,
                           help="Let Lora search your Notion pages for sources. "
                                "Lora decides itself when to search Notion or "
                                "Local_files. Chat Memory is always searched.")

    st.divider()
    unsaved = len(history) - st.session_state.saved_upto
    if st.button("Save chat to Memory", disabled=unsaved < 2,
                 use_container_width=True):
        embedding, conversation = create_chat_session_emb(
            history[st.session_state.saved_upto:])
        Add_to_Memorydb(embedding, conversation)
        st.session_state.saved_upto = len(history)
        st.success("Chat saved to Memory.")

    if st.button("Clear chat", use_container_width=True):
        st.session_state.history = []
        st.session_state.saved_upto = 0
        st.rerun()


# ---------- Chat ----------
st.title("LoraAI")
st.caption(f"User: {username} · Model: {llm.MODELS[model_label]} · "
           f"Notion: {'on' if use_notion else 'off'} · Local_files: on")

for msg in history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Ask Lora..."):
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                exchange = asyncio.run(agent(user_request=prompt,
                             model=llm.MODELS[model_label],
                             use_notion=use_notion,
                             history=list(history),
                             username=username))
        except Exception as e:
            st.error(f"The agent failed: {e}")
        else:
            st.markdown(exchange[1]["content"])
            history.extend(exchange)
