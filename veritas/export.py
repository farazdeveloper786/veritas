"""Word / PDF export of a markdown report."""
import io
import re

from . import APP_NAME


def sanitize(text):
    table = {
        "\u2013": "-", "\u2014": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"',
        "\u201d": '"', "\u2022": "-", "\u2026": "...", "\u00a0": " ",
    }
    for a, b in table.items():
        text = text.replace(a, b)
    return text.encode("latin-1", "ignore").decode("latin-1")


def strip_md(text):
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", text)
    return text.replace("`", "")


def parse_blocks(md):
    blocks, buf = [], []

    def flush():
        if buf:
            blocks.append(("p", " ".join(buf)))
            buf.clear()

    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush()
        elif line.startswith("# "):
            flush(); blocks.append(("h1", line[2:].strip()))
        elif line.startswith("## "):
            flush(); blocks.append(("h2", line[3:].strip()))
        elif line.startswith("### ") or line.startswith("#### "):
            flush(); blocks.append(("h3", line.lstrip("#").strip()))
        elif re.match(r"^\s*[-*\u2022]\s+", line):
            flush(); blocks.append(("bullet", re.sub(r"^\s*[-*\u2022]\s+", "", line)))
        elif re.match(r"^\s*\d+[.)]\s+", line):
            flush(); blocks.append(("number", line.strip()))
        else:
            buf.append(line.strip())
    flush()
    return blocks


def build_docx(md):
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    def add_runs(paragraph, text):
        for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
            if part:
                run = paragraph.add_run(strip_md(part))
                run.bold = (i % 2 == 1)

    for kind, text in parse_blocks(md):
        if kind == "h1":
            doc.add_heading(strip_md(text), 0)
        elif kind == "h2":
            doc.add_heading(strip_md(text), 1)
        elif kind == "h3":
            doc.add_heading(strip_md(text), 2)
        elif kind == "bullet":
            add_runs(doc.add_paragraph(style="List Bullet"), text)
        else:
            add_runs(doc.add_paragraph(), text)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def pdf_markup(text):
    t = sanitize(text)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", t)
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    return t.replace("`", "")


def build_pdf(md):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    base = ParagraphStyle("base", fontName="Helvetica", fontSize=10.5, leading=15, spaceAfter=6)
    styles = {
        "h1": ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=25, spaceAfter=12),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=14.5, leading=19, spaceBefore=10, spaceAfter=6),
        "h3": ParagraphStyle("h3", parent=base, fontName="Helvetica-Bold", fontSize=11.5, leading=15, spaceBefore=6),
        "p": base,
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=16, bulletIndent=4),
        "number": ParagraphStyle("number", parent=base, wordWrap="CJK", fontSize=9.5, leading=13),
    }

    story = []
    for kind, text in parse_blocks(md):
        if kind == "bullet":
            story.append(Paragraph(pdf_markup(text), styles["bullet"], bulletText="\u2022"))
        else:
            story.append(Paragraph(pdf_markup(text), styles.get(kind, base)))
    if not story:
        story.append(Spacer(1, 1))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawCentredString(A4[0] / 2, 1.1 * cm, f"{APP_NAME}  |  Page {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm,
        topMargin=2 * cm, bottomMargin=2 * cm, title=APP_NAME,
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
