"""Document parser: PDF via PyMuPDF, DOCX via python-docx, plain text fallback."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ParserError(ValueError):
    """Raised when a document cannot be parsed."""


@dataclass(frozen=True)
class ParsedWord:
    """One word from the document with its bounding box."""

    page: int
    text: str
    bbox: tuple[float, float, float, float]
    char_start: int
    char_end: int


@dataclass(frozen=True)
class ParsedPage:
    page_number: int
    text: str
    words: tuple[ParsedWord, ...] = field(default_factory=tuple)
    width: float = 0.0
    height: float = 0.0


@dataclass(frozen=True)
class ParsedDocument:
    mime_type: str
    pages: tuple[ParsedPage, ...]
    full_text: str
    sha256: str
    byte_size: int

    @property
    def page_count(self) -> int:
        return len(self.pages)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _detect_mime(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf") or data[:4] == b"%PDF":
        return "application/pdf"
    if name.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if name.endswith((".txt", ".md")):
        return "text/plain"
    if data[:4] == b"%PDF":
        return "application/pdf"
    return "text/plain"


def _parse_pdf(data: bytes) -> tuple[tuple[ParsedPage, ...], str]:
    try:
        import fitz  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise ParserError("PyMuPDF (fitz) is required to parse PDFs") from exc

    doc = fitz.open(stream=data, filetype="pdf")
    pages: list[ParsedPage] = []
    char_offset = 0
    full_text_parts: list[str] = []
    try:
        for index, page in enumerate(doc):
            text = page.get_text("text") or ""
            words_raw = page.get_text("words") or []
            words: list[ParsedWord] = []
            for w in words_raw:
                # PyMuPDF returns (x0, y0, x1, y1, word, block_no, line_no, word_no)
                x0, y0, x1, y1, text_word, *_rest = w
                # Find the word's position in the page text (best-effort).
                start = text.find(text_word, max(0, len("".join(p.text for p in pages))))
                if start == -1:
                    start = 0
                end = start + len(text_word)
                words.append(
                    ParsedWord(
                        page=index + 1,
                        text=text_word,
                        bbox=(float(x0), float(y0), float(x1), float(y1)),
                        char_start=char_offset + start,
                        char_end=char_offset + end,
                    )
                )
            pages.append(
                ParsedPage(
                    page_number=index + 1,
                    text=text,
                    words=tuple(words),
                    width=float(page.rect.width),
                    height=float(page.rect.height),
                )
            )
            full_text_parts.append(text)
            char_offset += len(text) + 1
    finally:
        doc.close()
    return tuple(pages), "\n".join(full_text_parts)


def _parse_docx(data: bytes) -> tuple[tuple[ParsedPage, ...], str]:
    try:
        from docx import Document as DocxDocument  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise ParserError("python-docx is required to parse DOCX files") from exc

    doc = DocxDocument(io.BytesIO(data))
    paragraphs = [p.text for p in doc.paragraphs if p.text]
    text = "\n".join(paragraphs)
    page = ParsedPage(page_number=1, text=text)
    return (page,), text


def _parse_text(data: bytes) -> tuple[tuple[ParsedPage, ...], str]:
    text = data.decode("utf-8", errors="replace")
    # Treat blank-line-separated form-feed sections as pages when present.
    if "\f" in text:
        chunks = text.split("\f")
    else:
        chunks = [text]
    pages = tuple(
        ParsedPage(page_number=i + 1, text=chunk) for i, chunk in enumerate(chunks)
    )
    return pages, text


def parse_bytes(data: bytes, *, filename: str = "") -> ParsedDocument:
    """Parse arbitrary bytes into a ``ParsedDocument``."""

    if not data:
        raise ParserError("Empty document body")
    mime = _detect_mime(filename, data)
    if mime == "application/pdf":
        pages, full_text = _parse_pdf(data)
    elif mime.endswith("wordprocessingml.document"):
        pages, full_text = _parse_docx(data)
    else:
        pages, full_text = _parse_text(data)

    return ParsedDocument(
        mime_type=mime,
        pages=pages,
        full_text=full_text,
        sha256=sha256_bytes(data),
        byte_size=len(data),
    )


def parse_file(path: str | Path) -> ParsedDocument:
    p = Path(path)
    data = p.read_bytes()
    return parse_bytes(data, filename=p.name)
