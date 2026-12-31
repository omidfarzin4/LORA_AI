"""Lora's admin page: users, who can search what, ingested files, the shared
library and usage. Start it from the project folder:

    uv run streamlit run src/admin.py --server.address localhost --server.port 8502
"""
from datetime import timedelta

import altair as alt
import pandas as pd
import streamlit as st

import branding
import config
from Admin import access_graph, delete, overview
from Local_files import library
from Users import access

PERIODS = {"Last 7 days": 7, "Last 30 days": 30, "All time": None}
AGENTS = {"LLM": "General chat", "Morphotonics": "Quality control", "Reader": "File reader"}

st.set_page_config(page_title="Lora admin", page_icon=branding.PAGE_ICON, layout="wide")
branding.show_logo()


def ranking(names):
    """Horizontal bars with the number of messages per name, the highest first."""
    counts = names.value_counts().rename_axis("name").reset_index(name="Messages")
    st.altair_chart(alt.Chart(counts).mark_bar().encode(
        x=alt.X("Messages:Q", axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("name:N", sort="-x", title=None),
        tooltip=[alt.Tooltip("name:N", title="Name"), "Messages:Q"]))


def access_page(names, files):
    """The graph of who can search what, and the controls to change it."""
    if not names:
        st.info("Nobody has signed up yet.")
        return
    if st.session_state.get("access_user") not in names:
        st.session_state.access_user = names[0]
    if message := st.session_state.pop("access_saved", None):
        st.toast(message, icon=":material/check:")

    left, right = st.columns([3, 1], gap="large")
    with left:
        clicked = access_graph.show(names, access.load_access(), st.session_state.access_user)
        st.caption("Click a person to change what they can search. Solid arrows are access "
                   "you gave; dashed lines are people's own files and chats.")
    if clicked and clicked != st.session_state.access_user:
        st.session_state.access_user = clicked
        st.rerun()

    with right:
        name = st.selectbox("User", names, key="access_user")
        rules = access.load_access().get(name, {})
        others = [other for other in names if other != name]
        chosen = {}
        for kind, label in (("files", "Can search the files of"),
                            ("chats", "Can search the saved chats of")):
            saved = [owner for owner in rules.get(kind, []) if owner in others]
            # The saved rules are in the key, so a change made elsewhere is shown here.
            chosen[kind] = st.multiselect(label, others, default=saved, disabled=not others,
                                          key=f"access_{kind}_{name}_{saved}",
                                          placeholder="Only their own")
        changed = any(set(chosen[kind]) != set(rules.get(kind, [])) for kind in chosen)
        if st.button("Save access", icon=":material/save:", type="primary", width="stretch",
                     disabled=not changed):
            for kind, owners in chosen.items():
                access.set_owners(name, kind, owners)
            st.session_state.access_saved = f"Access of {name} saved"
            st.rerun()
        if not others:
            st.info("Access can be given once a second person has signed up.")

    if library.get_folder():
        st.caption("Everyone can also search the shared library.")

    unknown = files[~files["user"].isin([*names, config.LIBRARY_OWNER])]
    if not unknown.empty:
        st.warning(f"{len(unknown)} ingested files belong to usernames that are not signed up "
                   f"here: {', '.join(sorted(unknown['user'].unique()))}. Nobody can search "
                   "them until those people sign up.", icon=":material/person_off:")


@st.dialog("Delete content")
def confirm_content(name, kinds):
    st.write(f"This permanently deletes the following of **{name}**:")
    st.markdown("\n".join(f"- {kind}" for kind in kinds))
    if st.button("Delete", icon=":material/delete:", type="primary"):
        delete.content(name, kinds)
        st.session_state.deleted = f"Content of {name} deleted"
        st.rerun()


@st.dialog("Delete user")
def confirm_user(name):
    st.write(f"This permanently deletes **{name}**: the account, the access rules and all "
             "content, including the usage history.")
    typed = st.text_input("Type the username to confirm")
    if st.button("Delete user", icon=":material/person_remove:", type="primary",
                 disabled=typed != name):
        delete.user(name)
        st.session_state.deleted = f"{name} deleted"
        st.rerun()


def delete_section(names, files, chats, messages):
    """Delete someone's content, or the whole user."""
    st.subheader("Delete")
    if message := st.session_state.pop("deleted", None):
        st.toast(message, icon=":material/check:")
    # Also the names that still have content here, but no account.
    owners = {*files["user"], *chats.dropna(), *messages["user"].dropna()}
    unknown = sorted(owners - {*names, config.LIBRARY_OWNER})
    if not names and not unknown:
        st.caption("There is nothing to delete.")
        return
    left, right = st.columns([1, 2])
    name = left.selectbox("User", [*names, *unknown], key="delete_user",
                          format_func=lambda n: f"{n} (not signed up)" if n in unknown else n)
    kinds = right.multiselect("Content", list(delete.CONTENT), key=f"delete_content_{name}",
                              placeholder="Choose what to delete")
    with st.container(horizontal=True):
        if st.button("Delete content", icon=":material/delete:", disabled=not kinds):
            confirm_content(name, kinds)
        if st.button("Delete user and all content", icon=":material/person_remove:"):
            confirm_user(name)
    st.caption("The documents in people's own folders are never deleted. While someone has an "
               "account, their files are ingested again at the next sign-in or re-scan.")
    if unknown:
        st.caption("A name that is not signed up here can belong to another copy of Lora that "
                   "uses the same databases.")


def scan_library():
    """Read the documents of the shared library, showing the progress."""
    with st.status("Reading the shared library", expanded=True) as status:
        try:
            from Local_files import ingest      # needs the settings of the model server
            updated = ingest.sync_library(progress=st.write)
        except Exception as e:
            st.error(f"{type(e).__name__}: {e}")
            status.update(label="The library could not be read", state="error")
        else:
            status.update(label=f"The library is up to date ({updated} updated)",
                          state="complete")


def library_page(files):
    """Choose the project folder that everyone can search."""
    st.write("Every signed-up user can search the PDF, Word, PowerPoint and Excel files in this "
             "folder and its subfolders. "
             "For a SharePoint folder, sync it to this computer with OneDrive and enter the "
             "path of the synced folder.")
    current = library.get_folder()
    folder = st.text_input("Project folder", value=current or "",
                           placeholder="/Users/you/Library/CloudStorage/OneDrive-…/Project").strip()
    with st.container(horizontal=True):
        save = st.button("Save and read files", icon=":material/save:", type="primary",
                         disabled=not folder or folder == current)
        scan = st.button("Re-scan", icon=":material/sync:", disabled=not current,
                         help="Reads new and edited files and removes deleted ones.")
        remove = st.button("Remove library", icon=":material/link_off:", disabled=not current,
                           help="Deletes Lora's copy. The files in the folder are kept.")
    if save:
        try:
            library.set_folder(folder)
        except ValueError as e:
            st.error(str(e))
        else:
            # Redraw first, so the buttons know the new folder.
            st.session_state.scan_library = True
            st.rerun()
    elif scan or st.session_state.pop("scan_library", False):
        scan_library()
    elif remove:
        library.set_folder(None)
        delete.files(config.LIBRARY_OWNER)
        st.rerun()
    elif current:
        count = int((files["user"] == config.LIBRARY_OWNER).sum())
        st.caption(f"{count} files in the library can be searched. New and edited files are "
                   "found after a re-scan.")


# This page has no login, so it refuses to run where other computers can reach it.
if st.get_option("server.address") not in ("localhost", "127.0.0.1", "::1"):
    st.error("The admin page only runs on this computer. Start it with "
             "`--server.address localhost`.")
    st.stop()

files = overview.files()
messages = overview.messages()
calls = overview.model_calls()
chats = overview.chats()
users = overview.users(files, messages, chats)

title, refresh = st.columns([5, 1], vertical_alignment="bottom")
title.title("Lora admin")
refresh.button("Refresh", icon=":material/refresh:", width="stretch")

columns = st.columns(4)
columns[0].metric("Users", len(users))
columns[1].metric("Ingested files", len(files))
columns[2].metric("Saved chats", len(chats))
columns[3].metric("Messages", f"{len(messages):,}")

# The graph can't measure itself in a hidden tab, so it is only drawn while its tab is open.
users_tab, access_tab, files_tab, library_tab, usage_tab = st.tabs(
    ["Users", "Access", "Files", "Shared library", "Usage"], key="tab", on_change="rerun")

with users_tab:
    if users.empty:
        st.info("Nobody has signed up yet.")
    else:
        st.dataframe(users, hide_index=True, width="stretch", column_config={
            "user": "User", "files": "Files", "chats": "Saved chats",
            "messages": "Messages", "folder": "Folder",
            "signed_up": st.column_config.DatetimeColumn("Signed up", format="D MMM YYYY"),
            "last_active": st.column_config.DatetimeColumn("Last active",
                                                           format="D MMM YYYY, HH:mm")})
    delete_section(sorted(users["user"]), files, chats, messages)

if access_tab.open:
    with access_tab:
        access_page(sorted(users["user"]), files)

with files_tab:
    if files.empty:
        st.info("No files have been ingested yet.")
    else:
        owner = st.selectbox("User", ["All users", *sorted(files["user"].unique())])
        shown = files if owner == "All users" else files[files["user"] == owner]
        st.dataframe(shown.sort_values(["user", "file"]), hide_index=True, width="stretch",
                     column_config={
                         "user": "User", "file": "File", "path": "Path",
                         "pages": st.column_config.NumberColumn(
                             "Sections", help="Pages, slides, sheets or parts (Word) with text that "
                                              "can be searched."),
                         "chunks": st.column_config.NumberColumn(
                             "Chunks", help="Pieces of text stored for the search."),
                         "modified": st.column_config.DatetimeColumn(
                             "Last modified", format="D MMM YYYY, HH:mm")})
    st.caption("Files without text, such as scanned PDFs, are not stored and not listed here.")

with library_tab:
    library_page(files)

with usage_tab:
    days = PERIODS[st.segmented_control("Period", list(PERIODS), default="Last 30 days",
                                        required=True)]
    if days:
        start = pd.Timestamp.now().normalize() - timedelta(days=days - 1)
        messages, calls = messages[messages["time"] >= start], calls[calls["time"] >= start]

    if messages.empty and calls.empty:
        st.info("No usage was recorded in this period.")
        st.stop()

    columns = st.columns(4)
    columns[0].metric("Messages", f"{len(messages):,}")
    columns[1].metric("Active users", messages["user"].nunique())
    typical = messages.loc[messages["error"].isna(), "seconds"].median()
    columns[2].metric("Typical answer time", "–" if pd.isna(typical) else f"{typical:.1f} s",
                      help="The median time of the messages that were answered.")
    columns[3].metric("Failed messages", int(messages["error"].notna().sum()))

    if not messages.empty:
        st.subheader("Messages per day")
        # Days without messages are shown as 0.
        daily = messages.set_index("time").resample("D").size().rename("Messages").reset_index()
        st.altair_chart(alt.Chart(daily).mark_bar().encode(
            x=alt.X("yearmonthdate(time):O", title=None,
                    axis=alt.Axis(format="%-d %b", labelAngle=0, labelOverlap=True)),
            y=alt.Y("Messages:Q", axis=alt.Axis(tickMinStep=1)),
            tooltip=[alt.Tooltip("time:T", title="Day", format="%-d %b %Y"), "Messages:Q"]))

        left, right = st.columns(2)
        with left:
            st.subheader("Messages per agent")
            ranking(messages["agent"].fillna("Not chosen").replace(AGENTS))
        with right:
            st.subheader("Messages per user")
            ranking(messages["user"].fillna("Unknown"))

    if not calls.empty:
        st.subheader("Tokens per model")
        tokens = calls.groupby(["model", "role"], as_index=False).agg(
            calls=("time", "size"), input_tokens=("input_tokens", "sum"),
            output_tokens=("output_tokens", "sum"))
        st.dataframe(tokens, hide_index=True, width="stretch", column_config={
            "model": "Model", "role": "Used as", "calls": "Calls",
            "input_tokens": st.column_config.NumberColumn("Input tokens", format="localized"),
            "output_tokens": st.column_config.NumberColumn("Output tokens", format="localized")})
        st.caption("Embeddings are not counted. Models whose server reports no token "
                   "counts show 0.")
