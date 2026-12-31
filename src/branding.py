"""The Lora logo, shared by the chat interface and the admin page."""
import streamlit as st

from config import PROJECT_ROOT

ASSETS = PROJECT_ROOT / "assets"
PAGE_ICON = str(ASSETS / "icon.png")     # the browser tab


def show_logo():
    """The logo in the top left corner, in the colors that fit the light or dark theme."""
    suffix = "_dark" if st.context.theme.type == "dark" else ""
    st.logo(str(ASSETS / f"logo{suffix}.png"), size="large")
