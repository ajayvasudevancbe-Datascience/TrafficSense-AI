"""Safe text extraction and lightweight retrieval for chat attachments."""
from __future__ import annotations

import io
import re


class DocumentError(ValueError):
    pass


MAX_DOCUMENT_BYTES = 8 * 1024 * 1024
MAX_DOCUMENT_TEXT = 250_000
MAX_CONTEXT_CHARS = 18_000
SUPPORTED_DOCUMENTS = {".pdf", ".docx", ".txt"}


def extract_text(filename: str, content: bytes) -> str:
    if len(content) > MAX_DOCUMENT_BYTES:
        raise DocumentError("Documents must be 8 MB or smaller.")
    suffix = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    if suffix == "txt":
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DocumentError("The text file must use UTF-8 encoding.") from exc
    elif suffix == "pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(content))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except DocumentError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise DocumentError("Could not read this PDF. Check that it is a valid, text-based PDF.") from exc
    elif suffix == "docx":
        try:
            from docx import Document

            document = Document(io.BytesIO(content))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
            for table in document.tables:
                text += "\n" + "\n".join(" | ".join(cell.text for cell in row.cells) for row in table.rows)
        except Exception as exc:  # noqa: BLE001
            raise DocumentError("Could not read this Word document.") from exc
    else:
        raise DocumentError("Attach a PDF, DOCX, or TXT document. Load CSV, Excel, or JSON as a dataset.")
    clean = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not clean:
        raise DocumentError("No readable text was found in this document.")
    return clean[:MAX_DOCUMENT_TEXT]


def retrieve_relevant_text(question: str, document_text: str, limit: int = MAX_CONTEXT_CHARS) -> str:
    """Select the most question-relevant paragraphs without embedding or external storage."""
    paragraphs = [p.strip() for p in re.split(r"\n{1,}|(?<=[.!?])\s+(?=[A-Z0-9])", document_text) if p.strip()]
    if not paragraphs:
        return document_text[:limit]
    stop = {"about", "after", "again", "also", "answer", "does", "from", "have", "into", "more", "most", "that", "their", "there", "these", "this", "what", "when", "where", "which", "with", "would", "your"}
    terms = {term.lower() for term in re.findall(r"[A-Za-z0-9_]{3,}", question) if term.lower() not in stop}
    scored = []
    for index, paragraph in enumerate(paragraphs):
        words = {term.lower() for term in re.findall(r"[A-Za-z0-9_]{3,}", paragraph)}
        score = sum(1 for term in terms if term in words)
        scored.append((score, index, paragraph))
    if terms and any(score > 0 for score, _, _ in scored):
        # Keep only matching paragraphs when the document is longer than the
        # requested context. Unrelated boilerplate otherwise fills the prompt.
        scored = [item for item in scored if item[0] > 0]
        scored.sort(key=lambda item: (-item[0], item[1]))
    else:
        scored.sort(key=lambda item: item[1])
    selected: list[str] = []
    size = 0
    for _, index, paragraph in scored:
        excerpt = f"[Excerpt {index + 1}] {paragraph}"
        if size + len(excerpt) + 2 > limit:
            continue
        selected.append(excerpt)
        size += len(excerpt) + 2
    return "\n\n".join(selected) or document_text[:limit]
