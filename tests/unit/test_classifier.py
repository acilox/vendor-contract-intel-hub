"""Tests for the heuristic classifier."""

from __future__ import annotations

from pathlib import Path

import pytest

from vci_hub.classifiers import HeuristicClassifier

_REPO = Path(__file__).resolve().parents[2]
_SAMPLES = _REPO / "data/sample"


@pytest.mark.unit
@pytest.mark.parametrize(
    "filename, expected",
    [
        ("w9_acme.txt", "w9"),
        ("coi_acme.txt", "coi"),
        ("msa_acme.txt", "msa"),
        ("invoice_acme.txt", "invoice"),
    ],
)
def test_classifier_picks_correct_doc_type(filename: str, expected: str) -> None:
    text = (_SAMPLES / filename).read_text(encoding="utf-8")
    predictions = HeuristicClassifier().predict(text)
    assert predictions, "classifier returned no predictions"
    assert predictions[0].doc_type == expected
    assert predictions[0].confidence > 0


@pytest.mark.unit
def test_classifier_returns_no_predictions_for_random_text() -> None:
    text = "totally unrelated content with no obvious vendor terms"
    predictions = HeuristicClassifier().predict(text)
    assert predictions == [] or predictions[0].confidence <= 0.5
