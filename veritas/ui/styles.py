import streamlit as st

CSS = """
<style>
:root { --accent: #3b82f6; --line: rgba(128,128,128,.28); }
.page-head { padding: .2rem 0 1rem 0; border-bottom: 1px solid var(--line); margin-bottom: 1rem; }
.page-head h1 { margin: 0; padding: 0; font-size: 2rem; font-weight: 700; }
.page-head p { margin: .25rem 0 0 0; opacity: .7; }
section[data-testid="stSidebar"] { border-right: 1px solid var(--line); }
.brand { font-size: 1.45rem; font-weight: 700; }
.brand-sub { font-size: .8rem; opacity: .6; margin-bottom: .6rem; }
.side-label { font-size: .7rem; text-transform: uppercase; letter-spacing: .09em; opacity: .6;
  margin: 1.1rem 0 .2rem 0; padding-bottom: .25rem; border-bottom: 1px solid var(--line); }
.stat { padding: .85rem 1rem; border: 1px solid var(--line); border-radius: 10px; }
.stat .num { font-size: 1.55rem; font-weight: 650; line-height: 1.2; }
.stat .lbl { font-size: .8rem; opacity: .65; }
.role { padding: .9rem 1rem; border: 1px solid var(--line); border-radius: 10px; height: 100%; }
.role .name { font-weight: 650; margin-bottom: .25rem; }
.role .desc { font-size: .88rem; opacity: .75; }
.tl-row { display: flex; align-items: center; gap: 10px; margin: 6px 0; }
.tl-label { width: 170px; font-size: .84rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tl-track { position: relative; flex: 1; height: 10px; background: rgba(128,128,128,.18); border-radius: 6px; }
.tl-track .bar, .tl-track .bar-fail { position: absolute; top: 0; height: 100%; border-radius: 6px; }
.tl-track .bar { background: var(--accent); }
.tl-track .bar-fail { background: #b45454; }
.tl-time { width: 52px; text-align: right; font-size: .8rem; opacity: .7; }
div.stButton > button[kind="primary"], div.stDownloadButton > button { border-radius: 8px; font-weight: 600; }
@media (max-width: 640px) { .tl-label { width: 90px; } .page-head h1 { font-size: 1.5rem; } }
</style>
"""


LIGHT = """
<style>
.stApp, [data-testid="stHeader"] { background: #ffffff !important; color: #111827 !important; }
section[data-testid="stSidebar"] { background: #f3f4f6 !important; }
.stApp p, .stApp label, .stApp span, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp div[data-testid="stMarkdownContainer"], .stApp .stCaption { color: #111827 !important; }
.stApp input, .stApp textarea, .stApp [data-baseweb="select"] > div { background: #ffffff !important;
  color: #111827 !important; }
:root { --line: rgba(0,0,0,.18); }
</style>
"""


def inject(theme="Dark"):
    st.markdown(CSS, unsafe_allow_html=True)
    if theme == "Light":
        st.markdown(LIGHT, unsafe_allow_html=True)


def header(app_name, tagline):
    st.markdown(f'<div class="page-head"><h1>{app_name}</h1><p>{tagline}</p></div>',
                unsafe_allow_html=True)
