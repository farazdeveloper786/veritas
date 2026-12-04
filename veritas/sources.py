"""Source records. A source is a dict: title, url, authors[], year, venue, doi, snippet, kind.
Older saved reports stored sources as (title, url) pairs; norm_source handles both."""


def norm_source(s):
    if isinstance(s, dict):
        d = dict(s)
    else:
        title, url = (list(s) + ["", ""])[:2]
        d = {"title": title, "url": url}
    d.setdefault("title", d.get("url", ""))
    d.setdefault("url", "")
    d["authors"] = list(d.get("authors") or [])
    d.setdefault("year", None)
    d.setdefault("venue", "")
    d.setdefault("doi", "")
    d.setdefault("snippet", "")
    d.setdefault("kind", "web")
    return d


def dedupe(sources):
    seen, out = set(), []
    for s in map(norm_source, sources):
        key = (s["doi"] or s["url"]).lower()
        if key and key not in seen:
            seen.add(key)
            out.append(s)
    return out
