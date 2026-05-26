"""Composite confidence + per-document risk scoring."""

from __future__ import annotations

from dataclasses import dataclass

from vci_hub.extraction import ExtractionResult
from vci_hub.validation import RuleEvaluation


@dataclass(frozen=True)
class CompositeConfidence:
    completeness: float
    validation_score: float
    field_confidence: float
    composite: float


@dataclass(frozen=True)
class RiskFactor:
    code: str
    description: str
    weight: float


@dataclass(frozen=True)
class RiskAssessment:
    score: float
    band: str  # low | medium | high | critical
    factors: tuple[dict, ...]


_COMP_WEIGHTS = {"completeness": 0.4, "validation": 0.3, "field": 0.3}


def compute_composite_confidence(
    extraction: ExtractionResult,
    rule_results: list[RuleEvaluation],
) -> CompositeConfidence:
    total = max(1, len(rule_results))
    passing = sum(1 for r in rule_results if r.passed)
    validation_score = passing / total
    composite = (
        _COMP_WEIGHTS["completeness"] * extraction.completeness
        + _COMP_WEIGHTS["validation"] * validation_score
        + _COMP_WEIGHTS["field"] * extraction.average_field_confidence
    )
    return CompositeConfidence(
        completeness=extraction.completeness,
        validation_score=validation_score,
        field_confidence=extraction.average_field_confidence,
        composite=round(composite, 4),
    )


def _band(score: float) -> str:
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


def score_document(
    extraction: ExtractionResult,
    rule_results: list[RuleEvaluation],
) -> RiskAssessment:
    factors: list[dict] = []
    score = 0.0
    severity_weights = {"info": 5.0, "warn": 10.0, "error": 25.0}

    for r in rule_results:
        if r.passed:
            continue
        w = severity_weights.get(r.severity, 10.0)
        score += w
        factors.append({
            "code": r.rule_id,
            "severity": r.severity,
            "message": r.message or r.rule,
            "weight": w,
        })

    if extraction.completeness < 0.5:
        score += 15
        factors.append({
            "code": "low_completeness",
            "severity": "warn",
            "message": f"Only {extraction.completeness:.0%} of required fields populated.",
            "weight": 15,
        })
    if extraction.average_field_confidence < 0.5:
        score += 10
        factors.append({
            "code": "low_field_confidence",
            "severity": "warn",
            "message": (
                f"Average field confidence {extraction.average_field_confidence:.0%} below 50%."
            ),
            "weight": 10,
        })

    return RiskAssessment(score=round(score, 2), band=_band(score), factors=tuple(factors))
