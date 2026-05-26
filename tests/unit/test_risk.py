"""Tests for risk scoring + composite confidence."""

from __future__ import annotations

import pytest

from vci_hub.extraction import ExtractionResult
from vci_hub.risk import compute_composite_confidence, score_document
from vci_hub.validation import RuleEvaluation


def _result(completeness: float = 1.0, avg_conf: float = 0.9) -> ExtractionResult:
    return ExtractionResult(
        schema_name="x", schema_version=1, provider="mock", model_name=None,
        prompt_version=None, fields={}, field_confidence={}, evidence=[],
        completeness=completeness, average_field_confidence=avg_conf,
    )


def _rule(passed: bool, severity: str = "error", rid: str = "r") -> RuleEvaluation:
    return RuleEvaluation(
        rule_id=rid, rule="x", passed=passed, severity=severity,
        field_path=None, message=None, details={},
    )


@pytest.mark.unit
def test_composite_confidence_all_passing_and_complete() -> None:
    comp = compute_composite_confidence(_result(), [_rule(True), _rule(True)])
    assert comp.composite == pytest.approx(0.4 + 0.3 + 0.3 * 0.9, rel=1e-6)
    assert comp.validation_score == 1.0


@pytest.mark.unit
def test_composite_confidence_handles_no_rules() -> None:
    comp = compute_composite_confidence(_result(), [])
    assert comp.validation_score == 0.0
    assert comp.composite > 0.0


@pytest.mark.unit
def test_score_document_bands() -> None:
    # All passing rules
    risk = score_document(_result(), [_rule(True), _rule(True)])
    assert risk.score == 0.0
    assert risk.band == "low"

    # One error-severity failure ≈ 25 → medium
    risk = score_document(_result(), [_rule(False, "error")])
    assert risk.score == 25.0
    assert risk.band == "medium"

    # Multiple error failures + low completeness → high or critical
    risk = score_document(
        _result(completeness=0.2, avg_conf=0.2),
        [_rule(False, "error"), _rule(False, "error")],
    )
    assert risk.band in {"high", "critical"}
