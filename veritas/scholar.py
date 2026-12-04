"""Real paper metadata from Semantic Scholar and arXiv (free APIs, no key required).
Uses only the standard library. Any network or parsing failure returns []."""
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = {"User-Agent": "Veritas-Research-Assistant/1.0"}
S2_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
ARXIV_URL = "http://export.arxiv.org/api/query"
ATOM = {"a": "http://www.w3.org/2005/Atom"}


def _get(url, timeout=12):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def parse_semantic_scholar(payload):
    out = []
    for p in (payload or {}).get("data", []) or []:
        title = (p.get("title") or "").strip()
        ext = p.get("externalIds") or {}
        doi = ext.get("DOI") or ""
        url = p.get("url") or (f"https://doi.org/{doi}" if doi else "")
        if not title or not url:
            continue
        out.append({"title": title, "url": url, "doi": doi, "kind": "paper",
                    "authors": [a.get("name", "") for a in p.get("authors") or [] if a.get("name")],
                    "year": p.get("year"), "venue": (p.get("venue") or "").strip(),
                    "snippet": (p.get("abstract") or "")[:500]})
    return out


def parse_arxiv(xml_text):
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    for e in root.findall("a:entry", ATOM):
        title = re.sub(r"\s+", " ", (e.findtext("a:title", "", ATOM) or "")).strip()
        url = (e.findtext("a:id", "", ATOM) or "").strip()
        if not title or not url:
            continue
        pub = e.findtext("a:published", "", ATOM) or ""
        out.append({"title": title, "url": url, "doi": "", "kind": "paper", "venue": "arXiv",
                    "authors": [a.findtext("a:name", "", ATOM) for a in e.findall("a:author", ATOM)],
                    "year": int(pub[:4]) if pub[:4].isdigit() else None,
                    "snippet": re.sub(r"\s+", " ", e.findtext("a:summary", "", ATOM) or "").strip()[:500]})
    return out


def search_semantic_scholar(query, limit=5):
    q = urllib.parse.urlencode({"query": query, "limit": limit,
                                "fields": "title,authors,year,venue,externalIds,url,abstract"})
    try:
        return parse_semantic_scholar(json.loads(_get(f"{S2_URL}?{q}")))
    except Exception:
        return []


def search_arxiv(query, limit=5):
    q = urllib.parse.urlencode({"search_query": f"all:{query}", "max_results": limit})
    try:
        return parse_arxiv(_get(f"{ARXIV_URL}?{q}"))
    except Exception:
        return []


def find_papers(query, limit=5):
    """Semantic Scholar first, arXiv as fallback/extra. Returns source dicts."""
    from .sources import dedupe
    papers = search_semantic_scholar(query, limit)
    if len(papers) < limit:
        papers += search_arxiv(query, limit - len(papers))
    return dedupe(papers)[:limit]
