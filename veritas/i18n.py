"""Tiny UI translation table. Languages: English and Roman Urdu (Latin letters).
Missing keys fall back to English. Reports are still written in English."""
import streamlit as st

LANGS = ["English", "Roman Urdu"]

T = {
    "login": ("Log in", "Login karein"),
    "signup": ("Sign up", "Naya account"),
    "email": ("Email", "Email"),
    "password": ("Password", "Password"),
    "forgot": ("Forgot password", "Password bhool gaye"),
    "send_code": ("Send verification code", "Code bhejein"),
    "verify": ("Verify and create account", "Verify karein aur account banayein"),
    "logout": ("Log out", "Logout"),
    "generate": ("Generate", "Report banayein"),
    "report": ("Report", "Report"),
    "agents": ("Agent Activity", "Agents ki activity"),
    "sources": ("Sources", "Sources"),
    "papers": ("Find papers", "Papers dhoondhein"),
    "evidence": ("Evidence", "Saboot"),
    "documents": ("PDF Q&A", "PDF se sawal"),
    "history": ("History", "History"),
    "admin": ("Admin", "Admin"),
    "topic": ("Research topic or question", "Research topic ya sawal"),
    "gen_btn": ("Generate report", "Report banayein"),
    "suggest": ("Suggest research questions", "Research questions suggest karein"),
    "new_project": ("New research project", "Naya research project"),
    "language": ("Language", "Zabaan"),
    "theme": ("Theme", "Theme"),
    "reset_send": ("Send reset code", "Reset code bhejein"),
    "reset_do": ("Change password", "Password badlein"),
    "new_password": ("New password", "Naya password"),
    "code6": ("6-digit code", "6 digit ka code"),
    "back": ("Back to login", "Login par wapas"),
}


def t(key):
    en, ur = T[key]
    return ur if st.session_state.get("lang") == "Roman Urdu" else en
