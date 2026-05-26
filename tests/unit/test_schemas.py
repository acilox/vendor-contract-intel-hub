"""Tests for the doc-type schema registry."""

from __future__ import annotations

import pytest

from vci_hub.schemas import list_doc_types, resolve_schema
from vci_hub.schemas.registry import SchemaNotFoundError


@pytest.mark.unit
def test_registry_lists_builtins() -> None:
    types = list_doc_types()
    for expected in ("w9", "coi", "msa", "invoice"):
        assert expected in types


@pytest.mark.unit
def test_resolve_latest_returns_current_version() -> None:
    schema = resolve_schema("w9")
    assert schema.doc_type == "w9"
    assert schema.version >= 1
    assert "legal_name" in schema.field_path_set()


@pytest.mark.unit
def test_resolve_missing_doc_type_raises() -> None:
    with pytest.raises(SchemaNotFoundError):
        resolve_schema("does_not_exist")


@pytest.mark.unit
def test_content_hash_stable() -> None:
    a = resolve_schema("msa").content_hash()
    b = resolve_schema("msa").content_hash()
    assert a == b


@pytest.mark.unit
def test_required_paths_present() -> None:
    schema = resolve_schema("invoice")
    required = schema.required_paths()
    for path in ("vendor_name", "invoice_number", "invoice_date", "currency", "subtotal", "total", "line_items"):
        assert path in required
