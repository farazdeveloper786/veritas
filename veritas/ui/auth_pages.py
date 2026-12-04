import streamlit as st

from .. import auth
from ..db import PgStore
from ..i18n import t


def _start_session(store, user):
    st.session_state["user"] = user
    try:
        token = auth.create_session(store, user["id"])
        st.session_state["session_token"] = token
        st.query_params["s"] = token  # lets a browser refresh keep the login
    except Exception:
        pass
    st.rerun()


def render():
    store = PgStore()
    if st.session_state.get("mode") == "reset":
        return _reset(store)

    tab_login, tab_signup = st.tabs([t("login"), t("signup")])

    with tab_login:
        with st.form("login_form"):
            email = st.text_input(t("email"), key="li_email")
            pw = st.text_input(t("password"), type="password", key="li_pw")
            go = st.form_submit_button(t("login"), type="primary")
        if go:
            try:
                res = auth.login(store, email, pw)
            except Exception as e:
                st.error(f"Service unavailable: {e}")
            else:
                if res.ok:
                    _start_session(store, res.user)
                else:
                    st.error(res.message)
        if st.button(t("forgot")):
            st.session_state["mode"] = "reset"
            st.rerun()

    with tab_signup:
        pending = st.session_state.get("pending_email")
        if not pending:
            with st.form("signup_form"):
                email = st.text_input(t("email"), key="su_email")
                pw = st.text_input(t("password") + " (min 10 characters, letters and a digit)",
                                   type="password", key="su_pw")
                go = st.form_submit_button(t("send_code"), type="primary")
            if go:
                try:
                    res = auth.start_signup(store, email, pw)
                except Exception as e:
                    st.error(f"Service unavailable: {e}")
                else:
                    if res.ok:
                        st.session_state["pending_email"] = email.strip().lower()
                        st.rerun()
                    else:
                        st.error(res.message)
        else:
            st.info(f"{auth.GENERIC_SENT} Check the inbox of {pending}.")
            with st.form("verify_form"):
                code = st.text_input(t("code6"), max_chars=6, key="su_code")
                go = st.form_submit_button(t("verify"), type="primary")
            if go:
                try:
                    res = auth.verify_signup(store, pending, code)
                except Exception as e:
                    st.error(f"Service unavailable: {e}")
                else:
                    if res.ok:
                        st.session_state.pop("pending_email", None)
                        _start_session(store, res.user)
                    else:
                        st.error(res.message)
            if st.button("Use a different email"):
                st.session_state.pop("pending_email", None)
                st.rerun()
        st.caption("A code proves you can read this mailbox. It does not prove the address "
                   "belongs to any specific provider such as Gmail.")


def _reset(store):
    st.subheader(t("forgot"))
    sent = st.session_state.get("reset_email")
    if not sent:
        with st.form("reset_req"):
            email = st.text_input(t("email"))
            go = st.form_submit_button(t("reset_send"), type="primary")
        if go:
            try:
                res = auth.start_reset(store, email)
            except Exception as e:
                st.error(f"Service unavailable: {e}")
            else:
                if res.ok:
                    st.session_state["reset_email"] = email.strip().lower()
                    st.rerun()
                else:
                    st.error(res.message)
    else:
        st.info("If this account exists, a reset code has been sent to " + sent)
        with st.form("reset_do"):
            code = st.text_input(t("code6"), max_chars=6)
            pw = st.text_input(t("new_password"), type="password")
            go = st.form_submit_button(t("reset_do"), type="primary")
        if go:
            try:
                res = auth.finish_reset(store, sent, code, pw)
            except Exception as e:
                st.error(f"Service unavailable: {e}")
            else:
                if res.ok:
                    st.session_state.pop("reset_email", None)
                    st.session_state["mode"] = "login"
                    st.success(res.message)
                else:
                    st.error(res.message)
    if st.button(t("back")):
        st.session_state.pop("reset_email", None)
        st.session_state["mode"] = "login"
        st.rerun()
