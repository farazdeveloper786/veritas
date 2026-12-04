"""Upload a PDF, then summarize it or ask questions about it. Text from the PDF is untrusted."""
import io
import re

from . import policy

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 40
MAX_CHARS = 120_000
CHUNK = 3000


class DocumentError(Exception):
    pass


def extract_pdf_text(data):
    if len(data) > MAX_BYTES:
        raise DocumentError("PDF is larger than 10 MB.")
    if not data.startswith(b"%PDF"):
        raise DocumentError("This file is not a valid PDF.")
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocumentError("Password-protected PDFs are not supported.")
        parts = [(p.extract_text() or "") for p in reader.pages[:MAX_PAGES]]
    except DocumentError:
        raise
    except Exception as e:
        raise DocumentError("Could not read this PDF.") from e
    text = re.sub(r"[ \t]+", " ", "\n".join(parts)).strip()[:MAX_CHARS]
    if len(text) < 200:
        raise DocumentError("Very little text found. Scanned PDFs need OCR, which is not supported.")
    return text


def chunks(text, size=CHUNK):
    return [text[i:i + size] for i in range(0, len(text), size)]


def select_chunks(text, question, k=3):
    """Picks the k chunks sharing the most words with the question (no embeddings needed)."""
    words = {w for w in re.findall(r"[a-z0-9]{4,}", question.lower())}
    scored = []
    for i, c in enumerate(chunks(text)):
        cw = set(re.findall(r"[a-z0-9]{4,}", c.lower()))
        scored.append((len(words & cw), -i, c))
    top = sorted(scored, reverse=True)[:k]
    return [c for _, _, c in sorted(top, key=lambda t: -t[1], reverse=True)]


def summarize(llm, text):
    head = text[:12000]
    prompt = f"""You are a research assistant. {policy.UNTRUSTED_RULE}
{policy.untrusted("DOCUMENT", head, 12000)}
Summarize this document for a student: purpose, method, key findings, limitations (about 250 words).
Use only the document. If a part is missing, say so. Do not invent details."""
    return llm.ask(prompt, temperature=0.2, max_tokens=2000).strip()


def answer(llm, text, question):
    q = (question or "").strip()
    if len(q) < 5 or len(q) > 400 or policy.INJECTION.search(q):
        return "Please ask a clear question about the document."
    ctx = "\n".join(policy.untrusted(f"PART{i + 1}", c, CHUNK + 50)
                    for i, c in enumerate(select_chunks(text, q)))
    prompt = f"""You answer questions about an uploaded document. {policy.UNTRUSTED_RULE}
{ctx}
Question: {policy.untrusted("QUESTION", q, 400)}
Answer ONLY from the parts above. If the answer is not there, say "Not found in the document."
Do not invent facts, numbers or citations. Keep it under 200 words."""
    return llm.ask(prompt, temperature=0.2, max_tokens=1500).strip()
