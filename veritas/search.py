"""Free web search (DuckDuckGo). Results are untrusted data."""
import threading
import time

SEARCH_LOCK = threading.Lock()
SEARCH_GAP = 2.0


def web_lookup(query, max_results=5):
    """Returns [{title, url, snippet}]. Returns [] on any failure so the app never crashes."""
    try:
        from ddgs import DDGS
        with SEARCH_LOCK:
            try:
                rows = DDGS(timeout=10).text(query, max_results=max_results)
            finally:
                time.sleep(SEARCH_GAP)
    except Exception:
        return []
    out = []
    for r in rows or []:
        url = r.get("href") or r.get("url")
        if url and str(url).startswith(("http://", "https://")):
            out.append({"title": (r.get("title") or url).strip(),
                        "url": url, "snippet": (r.get("body") or "").strip()})
    return out
