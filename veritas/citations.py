"""Deterministic citation formatting from retrieved source data only.

Authors, year, venue and DOI are used when a scholarly API returned them. Missing
fields are never guessed; the output tells the user to add them after checking the source.
"""
from datetime import date

from .sources import norm_source

TODO = "[add author and publication year after checking the source]"


def _accessed(d=None):
    return (d or date.today()).strftime("%d %B %Y")


def _split(name):
    parts = name.replace(",", " ").split()
    return (parts[-1], parts[:-1]) if parts else ("", [])


def _authors(style, names):
    if not names:
        return ""
    fmt = []
    for n in names[:20]:
        last, first = _split(n)
        initials = " ".join(f"{f[0]}." for f in first if f)
        if style == "IEEE":
            fmt.append(f"{initials} {last}".strip())
        elif style == "MLA":
            fmt.append(f"{last}, {' '.join(first)}".strip(", "))
        else:
            fmt.append(f"{last}, {initials}".strip(", "))
    if style == "MLA":
        return fmt[0] + (", et al" if len(fmt) > 1 else "")
    if len(fmt) == 1:
        return fmt[0]
    if style == "IEEE" and len(fmt) == 2:
        return f"{fmt[0]} and {fmt[1]}"
    return ", ".join(fmt[:-1]) + (", and " if style == "IEEE" else ", & ") + fmt[-1]


def format_source(style, n, source, accessed=None):
    s = norm_source(source)
    style = style.upper()
    if style not in ("APA", "MLA", "IEEE"):
        raise ValueError("Unsupported style. Use APA, MLA or IEEE.")
    link = f"https://doi.org/{s['doi']}" if s["doi"] else s["url"]
    who = _authors(style, s["authors"]) or TODO
    year = s["year"]
    venue = f" {s['venue']}." if s["venue"] else ""
    a = _accessed(accessed)
    if style == "APA":
        y = f"({year})" if year else "(n.d.)"
        return f"{who} {y}. {s['title']}.{venue} {link}"
    if style == "MLA":
        y = f" {year}," if year else ""
        return f"{who}. \"{s['title']}.\"{venue}{y} {link}. Accessed {a}."
    y = f", {year}" if year else ""
    return f"[{n}] {who}, \"{s['title']},\"{venue}{y}. [Online]. Available: {link}. Accessed: {a}."


def bibliography(style, sources, accessed=None):
    return "\n".join(format_source(style, i, s, accessed) for i, s in enumerate(sources, 1))
