"""Lora's admin page: users, ingested files and usage. Start it from the project folder:

    uv run streamlit run src/admin.py --server.address localhost --server.port 8502
"""
from datetime import timedelta

import altair as alt
import pandas as pd
import streamlit as st

from Admin import overview

PERIODS = {"Last 7 days": 7, "Last 30 days": 30, "All time": None}
AGENTS = {"LLM": "General chat", "Morphotonics": "Quality control", "Reader": "File reader"}

st.set_page_config(page_title="Lora admin", page_icon=":material/admin_panel_settings:",
                   layout="wide")


def ranking(names):
    """Horizontal bars with the number of messages per name, the highest first."""
    counts = names.value_counts().rename_axis("name").reset_index(name="Messages")
    st.altair_chart(alt.Chart(counts).mark_bar().encode(
        x=alt.X("Messages:Q", axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("name:N", sort="-x", title=None),
        tooltip=[alt.Tooltip("name:N", title="Name"), "Messages:Q"]))


# This page has no login, so it refuses to run where other computers can reach it.
if st.get_option("server.address") not in ("localhost", "127.0.0.1", "::1"):
    st.error("The admin page only runs on this computer. Start it with "
             "`--server.address localhost`.")
    st.stop()

files = overview.files()
messages = overview.messages()
calls = overview.model_calls()
users = overview.users(files, messages)

title, refresh = st.columns([5, 1], vertical_alignment="bottom")
title.title("Lora admin")
refresh.button("Refresh", icon=":material/refresh:", width="stretch")

columns = st.columns(4)
columns[0].metric("Users", len(users))
columns[1].metric("Ingested files", len(files))
columns[2].metric("Saved chats", overview.saved_chats())
columns[3].metric("Messages", f"{len(messages):,}")

users_tab, files_tab, usage_tab = st.tabs(["Users", "Files", "Usage"])

with users_tab:
    if users.empty:
        st.info("Nobody has signed up yet.")
    else:
        st.dataframe(users, hide_index=True, width="stretch", column_config={
            "user": "User", "files": "Files", "messages": "Messages", "folder": "Folder",
            "signed_up": st.column_config.DatetimeColumn("Signed up", format="D MMM YYYY"),
            "last_active": st.column_config.DatetimeColumn("Last active",
                                                           format="D MMM YYYY, HH:mm")})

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
                             "Pages", help="Pages with text that can be searched."),
                         "chunks": st.column_config.NumberColumn(
                             "Chunks", help="Pieces of text stored for the search."),
                         "modified": st.column_config.DatetimeColumn(
                             "Last modified", format="D MMM YYYY, HH:mm")})
    st.caption("PDFs without a text layer, such as scans, are not stored and not listed here.")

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
