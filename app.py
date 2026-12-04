"""Entry point. Run with: streamlit run app.py"""
import streamlit as st

from veritas import APP_NAME, TAGLINE, auth
from veritas.db import PgStore
from veritas.ui import auth_pages, styles, workspace

st.set_page_config(page_title=f"{APP_NAME} | {TAGLINE}", layout="wide")
st.session_state.setdefault("theme", "Dark")
st.session_state.setdefault("lang", "English")
styles.inject(st.session_state["theme"])
styles.header(APP_NAME, f"{TAGLINE}. Sign in to plan, research and write with cited sources.")

user = st.session_state.get("user")
if not user and st.query_params.get("s"):  # restore login after a browser refresh
    try:
        user = auth.user_from_session(PgStore(), st.query_params.get("s"))
    except Exception:
        user = None
    if user:
        st.session_state["user"] = user
        st.session_state["session_token"] = st.query_params.get("s")
    else:
        st.query_params.clear()

if not user:
    auth_pages.render()
else:
    workspace.render(user)

    
