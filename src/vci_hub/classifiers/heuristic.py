"""Keyword-driven heuristic classifier.

Returns the top-N most likely doc types with confidence scores in [0, 1].
Used as the default classifier in mock mode and as a fast pre-filter in live mode.
"""

from __future__ import annotations

from dataclasses import dataclass

# Per-doc-type signal keywords. Each match contributes 1.0; the highest score wins.
KEYWORDS: dict[str, tuple[str, ...]] = {
    "w9": (
        "form w-9",
        "request for taxpayer identification number",
        "tin",
        "employer identification number",
        "federal tax classification",
        "irs",
    ),
    "coi": (
        "certificate of liability insurance",
        "certificate of insurance",
        "acord 25",
        "policy number",
        "each occurrence",
        "general aggregate",
        "additional insured",
        "named insured",
    ),
    "msa": (
        "master service agreement",
        "master services agreement",
        "this agreement",
        "limitation of liability",
        "indemnification",
        "governing law",
        "auto-renew",
        "auto renewal",
        "term of this agreement",
    ),
    "invoice": (
        "invoice",
        "invoice number",
        "bill to",
        "subtotal",
        "amount due",
        "tax",
        "total due",
        "line item",
    ),
}


@dataclass(frozen=True)
class Prediction:
    doc_type: str
    confidence: float
    score: float
    matched_terms: tuple[str, ...]


class HeuristicClassifier:
    name = "heuristic"

    def predict(self, text: str, *, top_k: int = 3) -> list[Prediction]:
        lowered = text.lower()
        per_type: list[Prediction] = []
        for doc_type, keywords in KEYWORDS.items():
            hits = tuple(kw for kw in keywords if kw in lowered)
            if not hits:
                continue
            score = len(hits)
            # Normalise: a doc that matches 3 of 6 keywords scores 0.5.
            confidence = min(1.0, len(hits) / max(1, len(keywords)))
            per_type.append(
                Prediction(doc_type=doc_type, confidence=confidence, score=score, matched_terms=hits)
            )
        per_type.sort(key=lambda p: (-p.score, -p.confidence, p.doc_type))
        return per_type[:top_k]


def classify(text: str, *, top_k: int = 3) -> list[Prediction]:
    return HeuristicClassifier().predict(text, top_k=top_k)
