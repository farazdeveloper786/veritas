import difflib
import html
import math

import pandas as pd
import streamlit as st

from .. import (APP_NAME, auth, citations, documents, evidence, export, originality, research,
                scholar)
from ..config import settings
from ..db import PgStore
from ..i18n import LANGS, t
from ..llm import LLM
from ..report import compute_quality, regenerate_section
from ..sources import norm_source
from ..templates import INTEGRITY_NOTE, MODEL_PRESETS, PAPER_SECTIONS, TEMPLATES

OK_STATUS = ("Done", "Done (fallback)", "Recovered")


@st.cache_data(show_spinner=False)
def _docx(md):
    return export.build_docx(md)


@st.cache_data(show_spinner=False)
def _pdf(md):
    return export.build_pdf(md)


def stat_cards(items):
    for col, (num, label) in zip(st.columns(len(items)), items):
        col.markdown(f'<div class="stat"><div class="num">{html.escape(str(num))}</div>'
                     f'<div class="lbl">{html.escape(label)}</div></div>', unsafe_allow_html=True)


def timeline_html(entries):
    if not entries:
        return ""
    total = max((e["start_s"] + e["seconds"]) for e in entries) or 1
    rows = []
    for e in entries:
        left = e["start_s"] / total * 100
        width = min(100 - left, max(1.0, e["seconds"] / total * 100))
        cls = "bar-fail" if e["status"] == "Failed" else "bar"
        rows.append(f'<div class="tl-row"><div class="tl-label">{html.escape(e["agent"])}</div>'
                    f'<div class="tl-track"><div class="{cls}" style="left:{left:.2f}%;width:{width:.2f}%"></div></div>'
                    f'<div class="tl-time">{e["seconds"]:.1f} s</div></div>')
    return "".join(rows)


def sidebar(user):
    with st.sidebar:
        st.markdown(f'<div class="brand">{APP_NAME}</div><div class="brand-sub">Signed in as '
                    f'{html.escape(user["email"])}</div>', unsafe_allow_html=True)
        if st.button(t("logout")):
            try:
                auth.end_session(PgStore(), st.session_state.get("session_token"))
            except Exception:
                pass
            for k in ("user", "result", "project_id", "pending_email", "questions", "session_token"):
                st.session_state.pop(k, None)
            st.query_params.clear()
            st.rerun()
        st.selectbox(t("language"), LANGS, key="lang")
        st.radio(t("theme"), ["Dark", "Light"], horizontal=True, key="theme")

        st.markdown('<div class="side-label">Report</div>', unsafe_allow_html=True)
        cfg = {"template": st.selectbox("Report type", list(TEMPLATES))}
        if TEMPLATES[cfg["template"]].get("paper"):
            cfg["author"] = st.text_input("Author (student name)")
            cfg["affiliation"] = st.text_input("Affiliation (university, department)")
            cfg["sections"] = len(PAPER_SECTIONS)
            st.caption("Fixed outline: 1 Introduction to 7 Conclusion, then 8 References. "
                       "The Abstract is written last and keywords are taken from the title.")
        else:
            cfg["sections"] = st.slider("Sections", 5, 12, 8)
        cfg["words"] = st.slider("Words per section", 300, 900, 500, step=50)
        cfg["audience"] = st.selectbox("Writing level", ["Simple English (college student)",
                                                         "Professional", "Academic"])
        st.markdown('<div class="side-label">Model</div>', unsafe_allow_html=True)
        options = list(MODEL_PRESETS) + ["Custom"]
        default = settings.default_model
        idx = options.index(default) if default in MODEL_PRESETS else len(MODEL_PRESETS)
        choice = st.selectbox("Gemini model", options, index=idx)
        if choice == "Custom":
            model = st.text_input("Custom model name", default).strip()
        else:
            model = choice
            st.caption(MODEL_PRESETS[choice])
        with st.expander("Speed and limits"):
            cfg["search"] = st.checkbox("Use web search", value=True,
                                        help="Off: no sources; content is model knowledge only.")
            cfg["workers"] = st.slider("Parallel writers", 1, 6, 4)
            cfg["rpm"] = st.slider("Max requests per minute", 2, 60, 10)
        st.caption("API key: " + ("configured" if settings.gemini_key else "missing"))
    return cfg, model


def render(user):
    cfg, model = sidebar(user)
    store = PgStore()
    is_admin = auth.is_admin(user["email"])
    names = [t("generate"), t("report"), t("agents"), t("sources"), t("evidence"), t("documents"), t("history")]
    if is_admin:
        names.append(t("admin"))
    tabs = st.tabs(names)
    tab_gen, tab_report, tab_agents, tab_sources, tab_evidence, tab_docs, tab_history = tabs[:7]

    # ---- Generate ----
    with tab_gen:
        st.subheader(t("new_project"))
        topic = st.text_input(t("topic"), max_chars=300,
                              placeholder="e.g. The impact of AI on healthcare diagnosis")
        est = cfg["sections"] + 2
        st.caption(f"{cfg['template']} | {cfg['sections']} sections | about "
                   f"{cfg['sections'] * cfg['words']:,} words | about {est} requests, at least "
                   f"{math.ceil(est * 60 / cfg['rpm'])} s at {cfg['rpm']} requests per minute.")
        st.caption("This assistant only handles research and academic tasks. Automated checks can "
                   "make mistakes; if a valid request is declined, rephrase it as a research question.")

        c1, c2 = st.columns(2)
        if c2.button(t("suggest")):
            try:
                out = research.refine(user, topic, model)
                if out.ok:
                    st.session_state["questions"] = out.report["questions"]
                else:
                    st.warning(out.message)
            except Exception as e:
                st.error(f"Error: {e}")
        for q in st.session_state.get("questions", []):
            st.markdown(f"- {q}")

        if c1.button(t("gen_btn"), type="primary"):
            progress, status = st.progress(0.0), st.status("Agents are working", expanded=True)
            try:
                out = research.generate(user, topic, {**cfg, "rpm": cfg["rpm"]}, model,
                                        on_progress=progress.progress, on_status=status.write, store=store)
            except Exception as e:
                status.update(label="Failed", state="error")
                st.error(f"Error: {e}")
            else:
                if not out.ok:
                    status.update(label="Request declined" if out.declined else "Failed", state="error")
                    st.warning(out.message)
                else:
                    pid = store.save_project(user["id"], topic.strip(), cfg["template"], model, out.report)
                    store.save_version(user["id"], pid, out.report, "Initial report")
                    st.session_state["result"], st.session_state["project_id"] = out.report, pid
                    status.update(label="Report ready", state="complete", expanded=False)
                    st.success("Report ready and saved to History. Open the Report tab.")

    result = st.session_state.get("result")

    # ---- Report ----
    with tab_report:
        if not result:
            st.info("No report yet.")
        else:
            if result.get("failed_count"):
                st.warning(f"{result['failed_count']} section(s) failed because of API limits.")
            q = result.get("quality") or compute_quality(result.get("agent_log", []), result["full"])
            stat_cards([(f"{len(result['full'].split()):,}", "Total words"),
                        (len(result["sections"]), "Sections"), (len(result["sources"]), "Sources"),
                        (f"{result['seconds']} s", "Time taken"), (f"{q['score']} / 100", "Quality check")])
            st.write("")
            st.info(INTEGRITY_NOTE)
            d1, d2, d3 = st.columns(3)
            d1.download_button("Download Markdown", result["full"], "report.md", "text/markdown")
            try:
                d2.download_button("Download Word", _docx(result["full"]), "report.docx",
                                   "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                d3.download_button("Download PDF", _pdf(result["full"]), "report.pdf", "application/pdf")
            except Exception:
                st.caption("Word/PDF export needs python-docx and reportlab.")
            with st.expander("Quality check details"):
                st.dataframe(pd.DataFrame(q["rows"], columns=["Check", "Result", "Points"]), hide_index=True)
                st.caption("Checks structure, sources and readability only; it does not prove facts are correct.")
            with st.container(border=True):
                st.markdown(result["full"])

            st.markdown("##### Notes")
            pid = st.session_state.get("project_id")
            row = store.get_project(user["id"], pid) if pid else None
            notes = st.text_area("Your notes for this project", value=(row or {}).get("notes", ""),
                                 height=140, key=f"notes_{pid}")
            if pid and st.button("Save notes"):
                store.update_notes(user["id"], pid, notes)
                st.success("Notes saved.")

            _report_extras(user, store, result, model)

    # ---- Agent activity ----
    with tab_agents:
        st.subheader("Agent activity")
        entries = (result or {}).get("agent_log") or []
        if not entries:
            st.info("No agent log yet.")
        else:
            stat_cards([(len(entries), "Agents"),
                        (sum(e["status"] in OK_STATUS for e in entries), "Completed"),
                        (sum(e["status"] == "Failed" for e in entries), "Failed"),
                        (sum(e["requests"] for e in entries), "Requests sent"),
                        (sum(e["retries"] for e in entries), "Retries"),
                        (f"{result['seconds']} s", "Total time")])
            df = pd.DataFrame([{"Agent": e["agent"], "Task": e["task"], "Status": e["status"],
                                "Output": e["output"], "Time (s)": e["seconds"], "Requests": e["requests"],
                                "Retries": e["retries"], "Mode": e["mode"], "Sources": e["sources"]}
                               for e in entries])
            st.dataframe(df, hide_index=True)
            st.markdown(timeline_html(entries), unsafe_allow_html=True)
            st.download_button("Download agent log (CSV)", df.to_csv(index=False).encode(),
                               "agent_log.csv", "text/csv")

    # ---- Sources ----
    with tab_sources:
        st.subheader(t("sources"))
        if not result:
            st.info("No report yet.")
        elif not result["sources"]:
            st.info("No sources were returned. Treat the report as unsourced.")
        else:
            srcs = [norm_source(x) for x in result["sources"]]
            style = st.radio("Bibliography style", ["APA", "MLA", "IEEE"], horizontal=True)
            for i, x in enumerate(srcs, 1):
                who = ", ".join(x["authors"][:3]) or "authors not retrieved"
                st.markdown(f"{i}. [{x['title']}]({x['url']}) | {who} | {x['year'] or 'n.d.'} | "
                            f"{'paper' if x['kind'] == 'paper' else 'web page'}")
            st.markdown("##### Formatted bibliography")
            st.code(citations.bibliography(style, srcs), language=None)
            st.caption("Details come from Semantic Scholar/arXiv when available. Missing fields are "
                       "never guessed. Open each source and confirm it before you cite it.")

        st.markdown("##### " + t("papers"))
        with st.form("paper_form"):
            q = st.text_input("Search Semantic Scholar and arXiv", key="paper_q")
            go = st.form_submit_button("Search")
        if go and q.strip():
            st.session_state["papers"] = scholar.find_papers(q.strip()[:200], 8)
            if not st.session_state["papers"]:
                st.warning("No papers found, or the services are unreachable.")
        for x in st.session_state.get("papers", []):
            st.markdown(f"- [{x['title']}]({x['url']}) | {', '.join(x['authors'][:3])} | "
                        f"{x['year'] or 'n.d.'} | {x['venue'] or 'n/a'}")

    # ---- Evidence ----
    with tab_evidence:
        st.subheader(t("evidence"))
        if not result:
            st.info("No report yet.")
        else:
            years = evidence.year_counts(result["sources"])
            if years:
                st.markdown("Publication years of the sources")
                st.bar_chart(pd.DataFrame({"Sources": years}))
            else:
                st.caption("No source had a publication year, so there is nothing to chart.")
            facts = evidence.numeric_facts(result["sources"])
            if facts:
                st.markdown("Numeric statements found in the retrieved source text")
                st.dataframe(pd.DataFrame(facts), hide_index=True)
            else:
                st.caption("No numeric statements were found in the retrieved text.")
            st.caption("Built only from retrieved source text; nothing here is generated. "
                       "Check each statement in the original source.")

    # ---- PDF Q&A ----
    with tab_docs:
        st.subheader(t("documents"))
        st.caption("Upload a PDF (max 10 MB, text-based). Questions are answered only from the document.")
        up = st.file_uploader("PDF file", type=["pdf"])
        if up is not None:
            try:
                text = documents.extract_pdf_text(up.getvalue())
            except documents.DocumentError as e:
                st.error(str(e))
            else:
                st.caption(f"{len(text.split()):,} words read.")
                if not settings.gemini_key:
                    st.error("GEMINI_API_KEY is not configured.")
                else:
                    llm = LLM(settings.gemini_key, model, cfg["rpm"])
                    if st.button("Summarize document"):
                        with st.spinner("Summarizing"):
                            st.session_state["doc_out"] = documents.summarize(llm, text)
                    qd = st.text_input("Ask a question about this document", max_chars=400)
                    if st.button("Ask") and qd.strip():
                        with st.spinner("Searching the document"):
                            st.session_state["doc_out"] = documents.answer(llm, text, qd)
                    if st.session_state.get("doc_out"):
                        with st.container(border=True):
                            st.markdown(st.session_state["doc_out"])

    # ---- History ----
    with tab_history:
        _history(user, store)

    # ---- Admin ----
    if is_admin:
        with tabs[7]:
            _admin(user, store)


def _report_extras(user, store, result, model):
    pid = st.session_state.get("project_id")
    with st.expander("Originality self-check"):
        o = originality.check(result["full"], result["sources"])
        c1, c2 = st.columns(2)
        c1.metric("Sentences closely matching source snippets", f"{o['close_match_pct']}%")
        c2.metric("Repeated phrasing", f"{o['repeated_pct']}%")
        for sent in o["flagged"]:
            st.markdown(f"- {sent}")
        st.caption("This only compares the report with the retrieved snippets. It is NOT a plagiarism "
                   "detector and NOT an AI-text detector (those are unreliable). Paraphrase and cite "
                   "anything flagged.")

    with st.expander("Rewrite one section"):
        titles = result.get("titles", [])
        if not pid or not titles:
            st.caption("Open or generate a saved project first.")
        else:
            idx = st.selectbox("Section", range(len(titles)), format_func=lambda i: titles[i])
            if st.button("Regenerate this section"):
                if not settings.gemini_key:
                    st.error("GEMINI_API_KEY is not configured.")
                else:
                    try:
                        with st.spinner("Researching and rewriting"):
                            llm = LLM(settings.gemini_key, model, result["settings"].get("rpm", 12))
                            new = regenerate_section(llm, result, idx)
                        store.update_project_report(user["id"], pid, new)
                        v = store.save_version(user["id"], pid, new, f"Rewrote section: {titles[idx]}")
                        st.session_state["result"] = new
                        st.success(f"Saved as version {v}.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error: {e}")


def _history(user, store):
    st.subheader(t("history"))
    rows = store.list_projects(user["id"])
    if not rows:
        st.info("No saved projects yet.")
        return
    c1, c2 = st.columns(2)
    q = c1.text_input("Search topics").strip().lower()
    kinds = ["All"] + sorted({r["template"] for r in rows})
    kind = c2.selectbox("Report type", kinds)
    rows = [r for r in rows if q in r["topic"].lower() and kind in ("All", r["template"])]
    if not rows:
        st.info("No project matches the filter.")
        return
    labels = {f"{r['created_at']:%Y-%m-%d %H:%M} | {r['topic'][:70]}": r["id"] for r in rows}
    pid = labels[st.selectbox("Choose a project", list(labels))]
    a, b = st.columns(2)
    if a.button("Open project"):
        row = store.get_project(user["id"], pid)
        if row:
            st.session_state["result"], st.session_state["project_id"] = row["report"], pid
            st.success("Loaded. Open the Report tab.")
    confirm = b.checkbox("I want to delete this project")
    if b.button("Delete project", disabled=not confirm):
        store.delete_project(user["id"], pid)
        st.rerun()

    versions = store.list_versions(user["id"], pid)
    if len(versions) >= 2:
        st.markdown("##### Compare versions")
        nums = [v["version"] for v in versions]
        x, y = st.columns(2)
        old = x.selectbox("Older", nums, index=len(nums) - 1)
        new = y.selectbox("Newer", nums, index=0)
        ro, rn = store.get_version(user["id"], pid, old), store.get_version(user["id"], pid, new)
        if ro and rn:
            diff = difflib.unified_diff(ro["report"]["full"].splitlines(), rn["report"]["full"].splitlines(),
                                        f"v{old}", f"v{new}", lineterm="", n=1)
            text = "\n".join(diff)
            st.code(text[:20000] or "No differences.", language="diff")
            if st.button(f"Restore version {old}"):
                store.update_project_report(user["id"], pid, ro["report"])
                store.save_version(user["id"], pid, ro["report"], f"Restored version {old}")
                st.session_state["result"], st.session_state["project_id"] = ro["report"], pid
                st.success("Restored as a new version.")


def _admin(user, store):
    st.subheader(t("admin"))
    users = store.admin_users()
    st.dataframe(pd.DataFrame(users), hide_index=True)
    st.caption(f"Daily report limit per user: {settings.daily_report_limit}. "
               "Admins are set with ADMIN_EMAILS in .env.")
    victim = st.selectbox("Delete a user (and all their projects)",
                          [u["email"] for u in users if u["id"] != user["id"]] or ["(none)"])
    ok = st.checkbox("I understand this cannot be undone")
    if st.button("Delete user", disabled=not ok or victim == "(none)"):
        target = next(u for u in users if u["email"] == victim)
        store.admin_delete_user(target["id"])
        st.rerun()
