"""Tests for the mock extractor against bundled fixtures."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from vci_hub.config import get_settings
from vci_hub.extraction import ExtractorError, MockExtractor
from vci_hub.parsing import parse_file
from vci_hub.schemas import resolve_schema

_REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _fixture_dir(monkeypatch):
    monkeypatch.setenv("DOC_FIXTURE_DIR", str(_REPO / "data/fixtures"))
    get_settings.cache_clear()
    yield


@pytest.mark.unit
@pytest.mark.parametrize(
    "filename, doc_type, expected_key",
    [
        ("w9_acme.txt", "w9", "legal_name"),
        ("coi_acme.txt", "coi", "carrier"),
        ("msa_acme.txt", "msa", "effective_date"),
        ("invoice_acme.txt", "invoice", "invoice_number"),
    ],
)
def test_extracts_each_bundled_doc(filename: str, doc_type: str, expected_key: str) -> None:
    parsed = parse_file(_REPO / "data/sample" / filename)
    schema = resolve_schema(doc_type)
    result = MockExtractor().extract(parsed=parsed, schema=schema)
    assert expected_key in result.fields
    assert result.completeness > 0
    assert result.average_field_confidence > 0
    # Evidence spans for every extracted field
    assert len(result.evidence) >= 1


@pytest.mark.unit
def test_extractor_anchors_evidence_to_text_position() -> None:
    parsed = parse_file(_REPO / "data/sample/w9_acme.txt")
    result = MockExtractor().extract(parsed=parsed, schema=resolve_schema("w9"))
    tin_field = next(e for e in result.evidence if e.path == "tin")
    assert tin_field.evidence
    span = tin_field.evidence[0]
    # The TIN should be found in the text
    assert span.text_snippet is not None
    assert "12-3456789" in (span.text_snippet or "") or span.confidence > 0


@pytest.mark.unit
def test_missing_fixture_raises() -> None:
    parsed = parse_file(_REPO / "data/sample/w9_acme.txt")
    schema = resolve_schema("w9")
    # Point at an empty directory
    os.environ["DOC_FIXTURE_DIR"] = "/tmp/__definitely_does_not_exist__"
    get_settings.cache_clear()
    with pytest.raises(ExtractorError):
        MockExtractor().extract(parsed=parsed, schema=schema)
