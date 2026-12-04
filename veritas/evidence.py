"""Evidence table and chart data built ONLY from retrieved source text (nothing generated)."""
import re
from collections import Counter

from .sources import norm_source

NUM = re.compile(r"\d[\d,.]*\s?(%|percent|per cent|million|billion|thousand|trillion|x\b)", re.I)


def numeric_facts(sources, limit=30):
    rows = []
    for s in map(norm_source, sources):
        for sent in re.split(r"(?<=[.!?])\s+", s["snippet"] or ""):
            m = NUM.search(sent)
            if m and 20 <= len(sent) <= 300:
                rows.append({"Value": m.group(0).strip(), "Statement": sent.strip(),
                             "Source": s["title"][:80], "Year": s["year"] or "", "URL": s["url"]})
            if len(rows) >= limit:
                return rows
    return rows


def year_counts(sources):
    c = Counter(s["year"] for s in map(norm_source, sources) if s["year"])
    return dict(sorted(c.items()))
