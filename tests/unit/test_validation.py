"""Tests for the validation rule engine."""

from __future__ import annotations

import datetime as _dt

import pytest

from vci_hub.schemas import resolve_schema
from vci_hub.schemas.base import SchemaDescriptor, ValidationRuleSpec
from vci_hub.validation import evaluate_rules, get_path


@pytest.mark.unit
def test_w9_clean_passes() -> None:
    schema = resolve_schema("w9")
    fields = {
        "legal_name": "Acme Robotics, Inc.",
        "tin": "12-3456789",
        "entity_type": "c_corp",
    }
    results = evaluate_rules(schema, fields)
    assert all(r.passed for r in results)


@pytest.mark.unit
def test_w9_bad_tin_fails_regex() -> None:
    schema = resolve_schema("w9")
    fields = {"legal_name": "X", "tin": "abc-de-fghi", "entity_type": "c_corp"}
    results = evaluate_rules(schema, fields)
    tin_rule = next(r for r in results if r.rule_id == "tin_format")
    assert tin_rule.passed is False


@pytest.mark.unit
def test_invoice_sum_equals_passes_within_tolerance() -> None:
    schema = resolve_schema("invoice")
    fields = {
        "vendor_name": "X", "invoice_number": "1", "invoice_date": "2026-05-01",
        "currency": "USD", "subtotal": 100.00, "tax": 8.875, "total": 108.88,
        "line_items": [{"description": "x", "quantity": 1, "unit_price": 100, "total": 100}],
    }
    results = evaluate_rules(schema, fields)
    assert next(r for r in results if r.rule_id == "totals_consistent").passed


@pytest.mark.unit
def test_invoice_sum_equals_fails_outside_tolerance() -> None:
    schema = resolve_schema("invoice")
    fields = {
        "vendor_name": "X", "invoice_number": "1", "invoice_date": "2026-05-01",
        "currency": "USD", "subtotal": 100.00, "tax": 8.00, "total": 200.00,
        "line_items": [{"description": "x", "quantity": 1, "unit_price": 100, "total": 100}],
    }
    results = evaluate_rules(schema, fields)
    assert next(r for r in results if r.rule_id == "totals_consistent").passed is False


@pytest.mark.unit
def test_coi_date_before_now_plus_30_days() -> None:
    schema = resolve_schema("coi")
    fields = {
        "carrier": "X", "policy_number": "1",
        "effective_date": "2025-01-01",
        "expiry_date": "2026-01-01",
        "coverage_limits_usd": {"each_occurrence": 2000000, "aggregate": 4000000},
    }
    # Pretend today is well before expiry so "expiring_within_30d" should fail (i.e. expiry NOT < now+30d)
    today = _dt.date(2025, 6, 1)
    results = evaluate_rules(schema, fields, now=today)
    rule = next(r for r in results if r.rule_id == "expiring_within_30d")
    assert rule.passed is False  # not expiring soon


@pytest.mark.unit
def test_get_path_returns_none_for_missing() -> None:
    assert get_path({"a": {"b": 1}}, "a.b") == 1
    assert get_path({"a": {"b": 1}}, "a.c") is None


@pytest.mark.unit
def test_one_of_rule() -> None:
    schema = SchemaDescriptor(
        doc_type="x", version=1, title="x", description="",
        fields=(),
        rules=(
            ValidationRuleSpec(id="enum", rule="one_of", field_path="kind", value=("a", "b")),
        ),
    )
    assert evaluate_rules(schema, {"kind": "a"})[0].passed
    assert not evaluate_rules(schema, {"kind": "z"})[0].passed
