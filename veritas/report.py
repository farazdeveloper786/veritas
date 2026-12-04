"""Report pipeline: Planner -> parallel Research Writers -> Editor. No UI code here."""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from . import agents
from .llm import CTX, DailyQuotaError, is_rate_limit
from .sources import dedupe, norm_source
from .templates import INTEGRITY_NOTE, PAPER_SECTIONS, TEMPLATES


class AgentLog:
    def __init__(self):
        self.t0 = time.time()
        self.lock = threading.Lock()
        self.entries = []

    def new(self, agent, role, task):
        entry = {
            "agent": agent, "role": role, "task": task, "status": "Queued",
            "start_s": 0.0, "seconds": 0.0, "requests": 0, "retries": 0,
            "mode": "-", "words": 0, "sources": 0, "output": "", "error": "",
        }
        with self.lock:
            self.entries.append(entry)
        return entry


def run_agent(log, entry, fn, measure=None):
    """Runs one agent job and records what happened in its log entry."""
    stats = {"requests": 0, "calls": 0, "mode": entry.get("mode", "-"), "warn": ""}
    CTX.stats = stats
    previous = entry["status"]
    if previous == "Queued":
        entry["start_s"] = round(time.time() - log.t0, 1)
    entry["status"] = "Running"
    started = time.time()
    try:
        result = fn()
    except Exception as e:
        entry["seconds"] = round(entry["seconds"] + time.time() - started, 1)
        entry["requests"] += stats["requests"]
        entry["retries"] += max(0, stats["requests"] - stats["calls"])
        entry["mode"] = stats["mode"]
        entry["status"] = "Failed"
        entry["error"] = str(e)[:1500]
        raise
    finally:
        CTX.stats = None

    entry["seconds"] = round(entry["seconds"] + time.time() - started, 1)
    entry["requests"] += stats["requests"]
    entry["retries"] += max(0, stats["requests"] - stats["calls"])
    entry["mode"] = stats["mode"]
    if measure:
        entry.update(measure(result))
    entry["error"] = stats["warn"]
    mode_l = stats["mode"].lower()
    if previous == "Failed":
        entry["status"] = "Recovered"
    elif mode_l.startswith(("fallback", "default")):
        entry["status"] = "Done (fallback)"
    else:
        entry["status"] = "Done"
    return result


def count_syllables(word):
    w = word.lower()
    n = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and n > 1:
        n -= 1
    return max(1, n)


def flesch_score(text):
    words = re.findall(r"[A-Za-z']+", text)
    if not words:
        return 0.0
    sentences = max(1, len(re.findall(r"[.!?]+", text)))
    syllables = sum(count_syllables(w) for w in words)
    return 206.835 - 1.015 * (len(words) / sentences) - 84.6 * (syllables / len(words))


def readability_label(score):
    if score >= 60:
        return "Easy to read"
    if score >= 45:
        return "Moderate"
    return "Dense / academic"


def compute_quality(entries, full):
    writers = [e for e in entries if e["agent"].startswith("Research Writer")]
    total = max(1, len(writers))
    ok = sum(1 for e in writers if e["status"] in ("Done", "Done (fallback)", "Recovered"))
    sourced = sum(1 for e in writers if e.get("sources", 0) > 0)

    body = re.split(r"##\s+(?:\d+\.\s*)?References", full)[0]
    words = len(body.split())
    cites = len(re.findall(r"\([^()]{0,80}?\b(?:19|20)\d{2}\)", body))
    per_k = cites / max(1, words) * 1000
    fre = flesch_score(body)

    p_complete = round(ok / total * 40)
    p_source = round(sourced / total * 30)
    p_cite = round(min(1.0, per_k / 8) * 20)
    p_read = 10 if 30 <= fre <= 70 else 5

    return {
        "score": p_complete + p_source + p_cite + p_read,
        "rows": [
            ("Sections completed", f"{ok} of {total}", f"{p_complete} / 40"),
            ("Sections with web sources", f"{sourced} of {total}", f"{p_source} / 30"),
            ("Citations with a year in the text", f"{cites} ({per_k:.1f} per 1000 words)", f"{p_cite} / 20"),
            ("Readability (Flesch)", f"{fre:.0f} - {readability_label(fre)}", f"{p_read} / 10"),
        ],
    }


def _key(s):
    return (s.get("doi") or s.get("url") or "").lower()


def remap_citations(text, local_sources, global_sources):
    """Writers number sources [1..k] per section; the reference list is global.
    Rewrite each [k] to the source's number in the global list."""
    index = {_key(g): n for n, g in enumerate(map(norm_source, global_sources), 1)}
    local = [norm_source(x) for x in local_sources]

    def fix(m):
        k = int(m.group(1))
        if 1 <= k <= len(local):
            n = index.get(_key(local[k - 1]))
            if n:
                return f"[{n}]"
        return m.group(0)
    return re.sub(r"\[(\d{1,3})\]", fix, text)


def assemble_full(topic, summary, sections, conclusion, sources):
    refs = "\n".join(_ref_line(i, x) for i, x in enumerate(sources, 1))
    references = "## References\n\n" + (refs or "No web sources were returned. Treat all content as unsourced.")
    body = "\n\n".join(sections)
    return (f"# {topic}\n\n{summary}\n\n{body}\n\n{conclusion}\n\n{references}\n\n*{INTEGRITY_NOTE}*")


def assemble_paper(p, sections, sources):
    """Teacher's order: Title, Author, Affiliation, Abstract, Keywords, sections 1-7, 8. References."""
    refs = "\n\n".join(_ref_line(i, x, ieee=True) for i, x in enumerate(sources, 1))
    references = "## 8. References\n\n" + (refs or "No web sources were returned. Treat all content as unsourced.")
    head = (f"# {p['title']}\n\n**Author:** {p['author']}\n\n**Affiliation:** {p['affiliation']}\n\n"
            f"{p['abstract_md']}\n\n**Keywords:** {', '.join(p['keywords'])}")
    return f"{head}\n\n" + "\n\n".join(sections) + f"\n\n{references}\n\n*{INTEGRITY_NOTE}*"


def regenerate_section(llm, report, idx):
    """Rewrites one section with fresh research; returns a new report dict (the old is untouched)."""
    cfg = report["settings"]
    titles = report["titles"]
    text, found = agents.write_section(llm, report["topic"], titles[idx], titles, cfg["words"],
                                       cfg["audience"], cfg["search"])
    merged = dedupe(list(report["sources"]) + list(found))  # existing numbers stay stable
    new = dict(report)
    sections = list(report["sections"])
    sections[idx] = remap_citations(text, found, merged)
    if report.get("paper"):
        full = assemble_paper(report["paper"], sections, merged)
    else:
        full = assemble_full(report["topic"], report["summary"], sections, report["conclusion"], merged)
    new.update(sections=sections, sources=merged, full=full)
    return new


def _ref_line(i, s, ieee=False):
    s = norm_source(s)
    who = ", ".join(s["authors"][:3]) + (" et al." if len(s["authors"]) > 3 else "")
    bits = " ".join(x for x in (who, f"({s['year']})" if s["year"] else "") if x)
    label = f"[{i}]" if ieee else f"{i}."
    return f"{label} {bits + '. ' if bits else ''}[{s['title']}]({s['url']})"


def build_report(llm, topic, cfg, on_progress=lambda f: None, on_status=lambda m: None):
    started = time.time()
    log = AgentLog()
    n, words, audience = cfg["sections"], cfg["words"], cfg["audience"]
    template, search_on = cfg["template"], cfg["search"]
    is_paper = bool(TEMPLATES[template].get("paper"))
    total_steps = (len(PAPER_SECTIONS) if is_paper else n) + 2
    paper_title = topic

    if is_paper:
        on_status("Step 1 of 3: The Planner is creating the paper title (outline is fixed).")
        planner = log.new("Planner", "Creates the paper title, fixed outline", f"Title for: {topic}")
        paper_title, titles = run_agent(log, planner, lambda: agents.plan_paper(llm, topic),
                                        measure=lambda r: {"output": f"title + {len(r[1])} fixed sections"})
    else:
        on_status("Step 1 of 3: The Planner is creating the outline.")
        planner = log.new("Planner", "Creates the outline", f"Outline for: {topic}")
        titles = run_agent(log, planner, lambda: agents.plan_sections(llm, topic, n, template),
                           measure=lambda r: {"output": f"{len(r)} section titles"})
    on_progress(1 / total_steps)

    pool = None
    if search_on:
        on_status("Searching papers and the web once for all writers.")
        hints = [s["query"] for s in PAPER_SECTIONS] if is_paper else list(titles)
        pool = agents.gather_pool(topic, hints)

    on_status(f"Step 2 of 3: {len(titles)} Research Writers are working.")
    entries = [log.new(f"Research Writer {i + 1}", "Researches and writes one section", f"Section: {t}")
               for i, t in enumerate(titles)]

    def make_job(idx):
        return lambda: agents.write_section(llm, topic, titles[idx], titles, words, audience, search_on, pool)

    def measure_section(result):
        text, sources = result
        w = len(text.split())
        return {"words": w, "sources": len(sources), "output": f"{w} words, {len(sources)} sources"}

    results, per_section, failed = {}, {}, {}
    with ThreadPoolExecutor(max_workers=cfg["workers"]) as executor:
        futures = {executor.submit(run_agent, log, entries[i], make_job(i), measure_section): i
                   for i in range(len(titles))}
        done = 1
        for future in as_completed(futures):
            idx = futures[future]
            try:
                text, sources = future.result()
                results[idx] = text
                per_section[idx] = sources
                on_status(f"Research Writer {idx + 1} finished: {titles[idx]} ({entries[idx]['seconds']} s)")
            except Exception as e:
                failed[idx] = e
                on_status(f"Research Writer {idx + 1} failed: {titles[idx]}")
            done += 1
            on_progress(done / total_steps)

    if failed and not any(isinstance(e, DailyQuotaError) for e in failed.values()):
        on_status("Retrying the failed sections (backup models are used automatically).")
        time.sleep(8)
        for idx in list(failed):
            try:
                text, sources = run_agent(log, entries[idx], make_job(idx), measure_section)
                results[idx] = text
                per_section[idx] = sources
                failed.pop(idx)
                on_status(f"Research Writer {idx + 1} recovered: {titles[idx]}")
            except Exception as e:
                failed[idx] = e
                if isinstance(e, DailyQuotaError):
                    break

    if not results:
        reason = next(iter(failed.values()), "unknown error")
        raise RuntimeError(f"No section could be generated. Last error: {str(reason)[:400]}")

    for idx, e in failed.items():
        short = "quota limit reached" if is_rate_limit(e) or isinstance(e, DailyQuotaError) else str(e)[:150]
        results[idx] = (f"## {titles[idx]}\n\n*This section could not be generated ({short}). "
                        f"Please generate the report again later.*")

    unique_sources = dedupe([x for i in sorted(per_section) for x in per_section[i]])
    ordered = [remap_citations(results[i], per_section.get(i, []), unique_sources) for i in sorted(results)]
    body = "\n\n".join(ordered)

    paper = None
    if is_paper:
        on_status("Step 3 of 3: The Editor is writing the Abstract (last) and taking keywords from the title.")
        editor = log.new("Editor", "Writes the Abstract last, keywords from title", "Abstract from all sections")
        try:
            abstract = run_agent(log, editor,
                                 lambda: agents.write_abstract(llm, topic, paper_title, body, audience),
                                 measure=lambda r: {"words": len(r.split()), "output": f"{len(r.split())} words"})
        except Exception as e:
            abstract = f"*Could not be generated ({str(e)[:120]}).*"
        summary, conclusion = f"## Abstract\n\n{abstract}", ""
        paper = {"title": paper_title, "author": (cfg.get("author") or "").strip() or "[Student name]",
                 "affiliation": (cfg.get("affiliation") or "").strip() or "[University, department]",
                 "abstract_md": summary, "keywords": agents.keywords_from_title(paper_title)}
        on_progress(1.0)
        full = assemble_paper(paper, ordered, unique_sources)
    else:
        on_status("Step 3 of 3: The Editor is writing the summary and the conclusion.")
        editor = log.new("Editor", "Writes summary and conclusion", "Summary and conclusion from all sections")
        try:
            summary, conclusion = run_agent(
                log, editor, lambda: agents.write_framing(llm, topic, body, audience, template),
                measure=lambda r: {"words": len(r[0].split()) + len(r[1].split()),
                                   "output": f"{len(r[0].split()) + len(r[1].split())} words"})
        except Exception as e:
            summary = ""
            conclusion = f"## {TEMPLATES[template]['conclusion']}\n\n*Could not be generated ({str(e)[:120]}).*"
        on_progress(1.0)
        full = assemble_full(topic, summary, ordered, conclusion, unique_sources)

    return {
        "created": datetime.now().isoformat(timespec="seconds"),
        "topic": topic, "template": template, "model": llm.model,
        "settings": {k: cfg[k] for k in ("sections", "words", "workers", "rpm", "search", "audience")},
        "titles": titles, "sections": ordered, "summary": summary, "conclusion": conclusion,
        "paper": paper,
        "sources": unique_sources, "full": full,
        "seconds": int(time.time() - started), "failed_count": len(failed),
        "agent_log": log.entries, "quality": compute_quality(log.entries, full),
    }
