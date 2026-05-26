"""Tests for the policy DSL + engine."""

from __future__ import annotations

import pytest

from vci_hub.policy import PolicyEngine, parse_policy_bundle


_YAML = """
name: test
rules:
  - id: high_conf_w9
    priority: 10
    when:
      doc_type: w9
      confidence: { gte: 0.9 }
    do: { action: auto_approve }
  - id: low_liability
    priority: 20
    when:
      doc_type: msa
      fields.liability_cap_usd: { lt: 1000000 }
    do: { action: needs_review, reason: "low cap" }
  - id: catch_all
    priority: 90
    when: {}
    do: { action: needs_review }
"""


@pytest.mark.unit
def test_parse_bundle_round_trip() -> None:
    bundle = parse_policy_bundle(_YAML)
    assert bundle.name == "test"
    assert len(bundle.rules) == 3
    # sorted by priority ascending
    assert [r.id for r in bundle.sorted_rules()] == ["high_conf_w9", "low_liability", "catch_all"]


@pytest.mark.unit
def test_engine_first_match_wins_auto_approve() -> None:
    bundle = parse_policy_bundle(_YAML)
    decision = PolicyEngine(bundle).evaluate({"doc_type": "w9", "confidence": 0.95})
    assert decision is not None
    assert decision.matched_rule_id == "high_conf_w9"
    assert decision.action == "auto_approve"


@pytest.mark.unit
def test_engine_field_path_lookup() -> None:
    bundle = parse_policy_bundle(_YAML)
    decision = PolicyEngine(bundle).evaluate(
        {"doc_type": "msa", "confidence": 0.7, "fields": {"liability_cap_usd": 500000}}
    )
    assert decision is not None
    assert decision.matched_rule_id == "low_liability"
    assert decision.action == "needs_review"


@pytest.mark.unit
def test_engine_falls_through_to_catch_all() -> None:
    bundle = parse_policy_bundle(_YAML)
    decision = PolicyEngine(bundle).evaluate({"doc_type": "coi"})
    assert decision is not None
    assert decision.matched_rule_id == "catch_all"


@pytest.mark.unit
def test_invalid_bundle_raises() -> None:
    with pytest.raises(ValueError):
        parse_policy_bundle("name: bad\nrules: []\n")  # min_length=1


@pytest.mark.unit
def test_content_hash_is_semantic() -> None:
    # Comments don't change the hash because we normalise through the Pydantic model.
    a = parse_policy_bundle(_YAML).content_hash()
    b = parse_policy_bundle(_YAML + "\n# noise").content_hash()
    assert a == b
    # Real content changes do change the hash.
    mutated = _YAML.replace("priority: 90", "priority: 5")
    c = parse_policy_bundle(mutated).content_hash()
    assert a != c
