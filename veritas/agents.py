"""The three agents: Planner, Research Writer, Editor. Prompts treat all input as untrusted."""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait

from .llm import DailyQuotaError, note_mode, note_warning
from .policy import UNTRUSTED_RULE, untrusted
from . import scholar
from .search import web_lookup
from .sources import dedupe
from .templates import PAPER_BY_TITLE, PAPER_SECTIONS, TEMPLATES

FALLBACK_OUTLINE = [
    "Introduction and Definition", "Background and History", "How It Works",
    "Key Statistics and Data", "Benefits", "Disadvantages and Risks",
    "Real-World Case Studies", "Future Outlook",
]


def is_research_topic(llm, topic):
    """Research-scope classifier. Fails closed: any error or odd answer means 'not research'."""
    prompt = f"""You are a research-scope classifier for an academic research assistant. {UNTRUSTED_RULE}
{untrusted("TOPIC", topic, 300)}
Is this an academic or research topic, question or task (something a student or researcher could
study with scholarly sources)? Answer false for: sexual or adult content, personal stories or
gossip about celebrities, fiction or creative writing, entertainment requests, and anything else
that is not scholarly research, unless it is clearly framed as an academic study.
Return ONLY JSON: {{"research": true}} or {{"research": false}}."""
    try:
        data = json.loads(llm.ask(prompt, json_mode=True, temperature=0, max_tokens=50))
        return isinstance(data, dict) and data.get("research") is True
    except DailyQuotaError:
        raise
    except Exception:
        return False


def plan_sections(llm, topic, n, template):
    prompt = f"""You are a Planner Agent. Create an outline for a detailed report.
{UNTRUSTED_RULE}
{untrusted("TOPIC", topic, 300)}
Report type: {template}
Return ONLY a JSON array of exactly {n} section titles (strings).
The outline must flow logically and cover: {TEMPLATES[template]["hint"]}. Adapt these to the topic."""
    try:
        text = llm.ask(prompt, json_mode=True, temperature=0.3, max_tokens=2000)
        sections = [str(s).strip() for s in json.loads(text) if str(s).strip()]
        if len(sections) >= 3:
            note_mode("Model outline")
            return sections[:n]
    except DailyQuotaError:
        raise
    except Exception as e:
        note_warning(f"Planner failed, default outline used. {e}")
    note_mode("Default outline")
    return FALLBACK_OUTLINE[:n]


def gather_pool(topic, hints, limit=24, timeout=40):
    """Search ONCE for the whole report (papers + web) instead of once per writer.
    This is the biggest speed-up: writers then only pick the sources that fit their section."""
    queries = [topic] + [f"{topic} {h}" for h in hints[:4]]

    def one(q):
        out = []
        try:
            out += scholar.find_papers(q, 5)
        except Exception:
            pass
        try:
            out += [{"title": w["title"], "url": w["url"], "snippet": w["snippet"], "kind": "web"}
                    for w in (web_lookup(q) or [])]
        except Exception:
            pass
        return out

    ex = ThreadPoolExecutor(max_workers=3)
    futures = [ex.submit(one, q) for q in queries]
    done, _ = wait(futures, timeout=timeout)
    pool = []
    for f in futures:
        if f in done:
            try:
                pool += f.result()
            except Exception:
                pass
    ex.shutdown(wait=False, cancel_futures=True)
    return dedupe(pool)[:limit]


def pick_sources(pool, text, k=8):
    """Choose the sources from the shared pool that best match this section."""
    words = set(re.findall(r"[a-z]{4,}", text.lower()))

    def score(s):
        hay = f"{s.get('title', '')} {s.get('snippet', '')}".lower()
        return sum(1 for w in words if w in hay)
    return sorted(pool, key=lambda s: (-score(s), s.get("kind") != "paper"))[:k]


_META = re.compile(r"\b(as an ai|language model|i cannot|i can't|here is the section|sure,)", re.I)


def clean_citations(text, n):
    """Keep only citations that exist ([1..n]) and write them one per bracket: [2][3], not [2, 3]."""
    def fix(m):
        nums = [int(x) for x in re.findall(r"\d+", m.group(2))]
        keep = [x for x in nums if 1 <= x <= n]
        return (m.group(1) + "".join(f"[{x}]" for x in keep)) if keep else ""
    return re.sub(r"(\s?)\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\]", fix, text)


def check_section(text, words):
    """Cheap local quality check (no API call). Returns a list of problems."""
    problems = []
    if len(text.split()) < max(40, int(words * 0.4)):
        problems.append("it was too short")
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    last = lines[-1].strip() if lines else ""
    if last and not last.startswith(("-", "*", "#", "|", ">")) and not re.match(r"\d+[.)]\s", last) \
            and re.search(r"[A-Za-z,;:]$", last):
        problems.append("it stopped in the middle of a sentence")
    if _META.search(text[:300]):
        problems.append("it contained chatty text instead of only the section")
    return problems


def write_section(llm, topic, title, all_titles, words, audience, search_on, pool=None):
    outline = "\n".join(f"- {t}" for t in all_titles)
    spec = PAPER_BY_TITLE.get(title)
    query_title = spec["query"] if spec else title
    found = []
    if search_on:
        if pool is not None:                      # shared pool: no extra searching per writer
            found = pick_sources(pool, f"{title} {query_title}")
        else:
            found = scholar.find_papers(f"{topic} {query_title}", 4)
            for q in (f"{topic} {query_title}", f"{topic} {query_title.split(' and ')[0]}", topic):
                web = web_lookup(q)
                if web:
                    found += [{"title": w["title"], "url": w["url"], "snippet": w["snippet"], "kind": "web"}
                              for w in web]
                    break
                time.sleep(3)
    found = dedupe(found)[:8]

    if found:
        note_mode("Papers + web search" if any(f["kind"] == "paper" for f in found) else "Web search")
        lines = []
        for i, f in enumerate(found, 1):
            who = ", ".join(f["authors"][:3]) or "unknown authors"
            meta = f"{who}; {f['year'] or 'n.d.'}; {f['venue'] or 'n/a'}; {f['url']}"
            lines.append(f"[{i}] " + untrusted(f"SOURCE{i}", f"{f['title']} ({meta}): {f['snippet']}", 700))
        context = "\n".join(lines)
        data_rule = ("1. Use the SOURCES for facts, numbers, dates and names. Cite as [n] right after each\n"
                     "   sourced claim, ONE number per bracket ([2][3], never [2, 3]). Use only numbers listed.")
    else:
        note_mode("Fallback: no search" if search_on else "Search off")
        context = "No sources available."
        data_rule = ("1. Include only well-known, verifiable facts and say they are NOT sourced.\n"
                     "   Do not guess numbers; describe trends without a number if unsure. Write no citations.")

    if spec:
        subs = "; ".join(f"### {s}" for s in spec["structure"])
        structure_rule = f"Use exactly these sub-headings, in this order: {subs}."
        brief = f"\n10. Section brief: {spec['guide']}"
    else:
        structure_rule = ("Use 2 to 4 short ### sub-headings only if the section is over 400 words; "
                          "otherwise write plain paragraphs.")
        brief = ""
    lo, hi = int(words * 0.85), int(words * 1.2)

    prompt = f"""You are a Research Writer Agent. You write ONE section of an academic report: authentic, clean, well structured.
{UNTRUSTED_RULE}
Report topic: {untrusted("TOPIC", topic, 300)}
Writing level: {audience}
Full outline (context only; do not write the other sections):
{outline}

YOUR SECTION: "{title}"

SOURCES (the only material you may cite):
{context}

HOW TO WRITE. Follow every rule:
{data_rule}
2. NEVER invent statistics, quotes, authors, citations, datasets or experiments. If the sources do not
   support a point, say plainly that evidence is limited instead of guessing.
3. Begin every sentence that is your own interpretation (not a sourced fact) with "Interpretation:".
4. Voice: formal academic, third person, precise and concrete. No filler such as "in today's world",
   "it is important to note", "delve". Define an acronym at its first use.
5. Paragraphs: one idea each, in this order: claim, evidence, what it means. Explain, do not just list.
   Use a short bullet list only where it truly helps.
6. Length: about {words} words (between {lo} and {hi}). Finish every sentence.
7. Structure: {structure_rule}
8. Output only the section, in Markdown, starting exactly with: ## {title}
9. No preamble, no closing remarks, no source list at the end, never mention being an AI.{brief}"""

    max_tokens = min(32000, int(words * 2.2) + 4000)   # room for thinking tokens as well as the text
    text = llm.ask(prompt, temperature=0.3, max_tokens=max_tokens).strip()
    problems = check_section(text, words)
    if problems:                                       # one repair attempt, then keep the better draft
        note_warning("Repaired once: " + "; ".join(problems))
        retry = llm.ask(prompt + f"\n\nIMPORTANT: your previous attempt was rejected because {' and '.join(problems)}. "
                        f"Write the complete section now, with the full length, ending on a finished sentence.",
                        temperature=0.3, max_tokens=int(max_tokens * 1.5), thinking="low").strip()
        if len(retry.split()) >= len(text.split()):
            text = retry
    text = clean_citations(text, len(found))
    if spec:  # paper mode: the numbered heading must be exactly the teacher's section title
        body = re.sub(r"^\s*#{1,6}[^\n]*\n?", "", text, count=1) if text.lstrip().startswith("#") else text
        text = f"## {title}\n\n{body.strip()}"
    return text, found


def write_framing(llm, topic, body, audience, template):
    s_title, c_title = TEMPLATES[template]["summary"], TEMPLATES[template]["conclusion"]
    prompt = f"""You are an Editor Agent. {UNTRUSTED_RULE}
Topic: {untrusted("TOPIC", topic, 300)}
Writing level: {audience}
Write TWO things using ONLY information in the body below:
1. "## {s_title}" (about 200 words): key findings.
2. "## {c_title}" (about 250 words): takeaways, balanced view, limitations of the evidence, future outlook.
Add no new statistics. Return the first part, then the exact line
===SPLIT===
then the second part.

REPORT BODY:
{body}"""
    text = llm.ask(prompt, temperature=0.3, max_tokens=6000)
    if "===SPLIT===" in text:
        summary, conclusion = text.split("===SPLIT===", 1)
    else:
        summary, conclusion = "", text
    return summary.strip(), conclusion.strip()


def refine_topic(llm, topic):
    """Suggests 3-5 sharper research questions for the topic (used by the Suggest button)."""
    prompt = f"""You are a Planner Agent for an academic research assistant. {UNTRUSTED_RULE}
{untrusted("TOPIC", topic, 300)}
Suggest 4 focused, answerable research questions about this topic.
Return ONLY a JSON array of strings."""
    try:
        items = json.loads(llm.ask(prompt, json_mode=True, temperature=0.4, max_tokens=800))
        return [str(q).strip() for q in items if str(q).strip()][:5]
    except DailyQuotaError:
        raise
    except Exception:
        return []


def plan_paper(llm, topic):
    """Research-paper mode: the outline is FIXED (teacher's format); the Planner only writes the title."""
    titles = [s["title"] for s in PAPER_SECTIONS]
    prompt = f"""You are a Planner Agent. {UNTRUSTED_RULE}
{untrusted("TOPIC", topic, 300)}
Write one formal, specific research paper title (maximum 16 words) for this topic.
Return ONLY JSON: {{"title": "..."}}"""
    try:
        data = json.loads(llm.ask(prompt, json_mode=True, temperature=0.3, max_tokens=200))
        title = str(data.get("title", "")).strip().strip('"')
        if 5 <= len(title) <= 200:
            note_mode("Model title + fixed paper outline")
            return title, titles
    except DailyQuotaError:
        raise
    except Exception as e:
        note_warning(f"Title generation failed, topic used as title. {e}")
    note_mode("Default title (topic) + fixed paper outline")
    return topic.strip(), titles


def write_abstract(llm, topic, title, body, audience):
    """Editor Agent: the Abstract is written LAST, from the finished sections only."""
    prompt = f"""You are an Editor Agent. {UNTRUSTED_RULE}
Paper title: {untrusted("TITLE", title, 300)}
Writing level: {audience}
Write the Abstract of this paper, 150 to 250 words, as ONE paragraph: background and problem,
approach, main findings, conclusion. Use ONLY information in the body below. Add no new statistics
and no citations. Return only the paragraph, with no heading.

PAPER BODY:
{body}"""
    text = llm.ask(prompt, temperature=0.3, max_tokens=1500).strip()
    return re.sub(r"^#+\s*Abstract\s*", "", text, flags=re.I).strip()


_BREAK = {"a", "an", "the", "of", "on", "in", "for", "to", "and", "or", "with", "by", "from", "at",
          "using", "based", "approach", "study", "analysis", "novel", "review", "towards", "toward",
          "improved", "comprehensive", "case", "via", "into", "its", "their", "is", "are"}


def keywords_from_title(title, limit=6):
    """Keywords come from the title (teacher's rule): split it into phrases at filler words."""
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-']*", title or "")
    phrases, cur = [], []
    for w in words:
        if w.lower() in _BREAK:
            if cur:
                phrases.append(" ".join(cur))
            cur = []
        else:
            cur.append(w)
    if cur:
        phrases.append(" ".join(cur))
    out, seen = [], set()
    for p in phrases:
        if p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return out[:limit]
