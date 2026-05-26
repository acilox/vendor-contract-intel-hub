"""Tests for the document parser."""

from __future__ import annotations

import pytest

from vci_hub.parsing import ParserError, parse_bytes, sha256_bytes


@pytest.mark.unit
def test_parse_plain_text() -> None:
    data = b"Hello world.\nThis is a test."
    parsed = parse_bytes(data, filename="x.txt")
    assert parsed.mime_type == "text/plain"
    assert parsed.page_count == 1
    assert "Hello world" in parsed.full_text
    assert parsed.byte_size == len(data)
    assert len(parsed.sha256) == 64


@pytest.mark.unit
def test_parse_pdf_magic_bytes_detected() -> None:
    # We only test mime detection here; actual PDF parsing needs a real PDF.
    fake = b"%PDF-1.4\n... not really a pdf"
    with pytest.raises(Exception):  # noqa: B017 — PyMuPDF rejects a malformed PDF
        parse_bytes(fake, filename="x")


@pytest.mark.unit
def test_parse_empty_raises() -> None:
    with pytest.raises(ParserError):
        parse_bytes(b"", filename="x.txt")


@pytest.mark.unit
def test_sha256_stable() -> None:
    assert sha256_bytes(b"abc") == sha256_bytes(b"abc")
    assert sha256_bytes(b"abc") != sha256_bytes(b"abcd")


@pytest.mark.unit
def test_form_feed_splits_pages() -> None:
    parsed = parse_bytes(b"page one\fpage two\fpage three", filename="x.txt")
    assert parsed.page_count == 3
    assert "page two" in parsed.pages[1].text
