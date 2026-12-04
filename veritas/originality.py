"""Local self-check: how much report text closely matches the retrieved source snippets,
and how repetitive it is.

This is NOT a plagiarism detector (it cannot search the internet or other students' work)
and NOT an AI-text detector (those are unreliable). Use it as a prompt to paraphrase and cite.
"""
import re

N = 8


def _words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _shingles(words, n=N):
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def _body(full):
    return re.split(r"\n## References", full)[0]


def check(full, sources):
    body = re.sub(r"\[\d+\]|[#*>`]", " ", _body(full))
    ref = set()
    for s in sources:
        snip = s.get("snippet") if isinstance(s, dict) else ""
        ref |= _shingles(_words(snip or ""))
    sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+", body) if len(x.split()) >= N]
    flagged = []
    for sent in sentences:
        sh = _shingles(_words(sent))
        if sh and len(sh & ref) / len(sh) >= 0.5:
            flagged.append(sent)
    words = _words(body)
    own = _shingles(words)
    total = max(1, len(words) - N + 1)
    all6 = [tuple(words[i:i + 6]) for i in range(max(0, len(words) - 5))]
    repeated = 1 - len(set(all6)) / max(1, len(all6))
    return {"close_match_pct": round(100 * len(flagged) / max(1, len(sentences)), 1),
            "repeated_pct": round(100 * repeated, 1),
            "flagged": flagged[:15], "sentences": len(sentences), "shingles": len(own), "total": total}
