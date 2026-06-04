"""Deterministic fixture-driven extractor used in mock mode.

Mechanism:
1. Look for ``data/fixtures/<doc_type>__<sha256_prefix>.json``; fall back to
   ``data/fixtures/<doc_type>.json`` (the canonical fixture for that doc type).
2. The fixture defines ``fields`` (the expected output) and optional
   ``hints`` per field. The mock anchors each field's evidence span to the
   first occurrence of its hint snippet in the parsed text — so the bbox / char
   offsets are real, not synthetic.
3. The extractor also records the mock call for the operator console.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from vci_hub.config import get_settings
from vci_hub.extraction.base import (
    EvidenceCandidate,
    ExtractedField,
    ExtractionResult,
    Extractor,
    ExtractorError,
)
from vci_hub.parsing import ParsedDocument, ParsedWord
from vci_hub.schemas import SchemaDescriptor


def _resolve_fixture(doc_type: str, sha256: str) -> Path | None:
    settings = get_settings()
    base = Path(settings.doc_fixture_dir)
    if not base.exists():
        return None
    specific = base / f"{doc_type}__{sha256[:8]}.json"
    if specific.exists():
        return specific
    canonical = base / f"{doc_type}.json"
    if canonical.exists():
        return canonical
    return None


def _anchor_evidence(
    parsed: ParsedDocument, hint: str | None
) -> EvidenceCandidate:
    """Anchor a hint string to the first matching word run in the parsed doc."""

    if not hint:
        return EvidenceCandidate(confidence=0.6)
    lowered = hint.lower().strip()
    if not lowered:
        return EvidenceCandidate(confidence=0.6)
    # Word-level search first (gives us real bbox).
    for page in parsed.pages:
        for word in page.words:
            if word.text.lower().startswith(lowered.split()[0]):
                # Probe a small window starting at this word.
                candidate_words = _gather_run(page.words, word, len(lowered.split()))
                joined = " ".join(w.text for w in candidate_words).lower()
                if lowered in joined:
                    bbox = _envelope_bbox(candidate_words)
                    snippet = " ".join(w.text for w in candidate_words)
                    return EvidenceCandidate(
                        page=page.page_number,
                        bbox=bbox,
                        text_snippet=snippet,
                        char_start=candidate_words[0].char_start,
                        char_end=candidate_words[-1].char_end,
                        confidence=0.92,
                    )
        # No word hit on this page; try plain-text substring as a fallback.
        idx = page.text.lower().find(lowered)
        if idx >= 0:
            return EvidenceCandidate(
                page=page.page_number,
                bbox=None,
                text_snippet=page.text[idx : idx + len(hint)],
                char_start=idx,
                char_end=idx + len(hint),
                confidence=0.78,
            )
    return EvidenceCandidate(confidence=0.5)


def _gather_run(words: tuple[ParsedWord, ...], start: ParsedWord, count: int) -> list[ParsedWord]:
    if count <= 1:
        return [start]
    try:
        idx = words.index(start)
    except ValueError:
        return [start]
    return list(words[idx : idx + count])


def _envelope_bbox(words: list[ParsedWord]) -> tuple[float, float, float, float]:
    x0 = min(w.bbox[0] for w in words)
    y0 = min(w.bbox[1] for w in words)
    x1 = max(w.bbox[2] for w in words)
    y1 = max(w.bbox[3] for w in words)
    return (x0, y0, x1, y1)


def _walk(obj: Any, prefix: str = "") -> list[tuple[str, Any]]:
    """Flatten a nested dict to dotted field paths (leaf-only)."""

    out: list[tuple[str, Any]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(_walk(v, f"{prefix}.{k}" if prefix else k))
    else:
        out.append((prefix, obj))
    return out


class MockExtractor(Extractor):
    name = "mock"

    def extract(
        self,
        *,
        parsed: ParsedDocument,
        schema: SchemaDescriptor,
    ) -> ExtractionResult:
        path = _resolve_fixture(schema.doc_type, parsed.sha256)
        if path is None:
            raise ExtractorError(
                f"No fixture found for doc_type={schema.doc_type} sha={parsed.sha256[:8]}"
            )
        fixture = json.loads(path.read_text(encoding="utf-8"))
        fields: dict[str, Any] = fixture.get("fields", {})
        hints: dict[str, str] = fixture.get("hints", {})
        per_field_conf: dict[str, float] = fixture.get("confidence", {})

        evidence: list[ExtractedField] = []
        flat_fields = _walk(fields)
        confidences: list[float] = []
        for path_str, value in flat_fields:
            hint = hints.get(path_str)
            anchored = _anchor_evidence(parsed, hint)
            conf = float(per_field_conf.get(path_str, anchored.confidence))
            confidences.append(conf)
            evidence.append(
                ExtractedField(
                    path=path_str,
                    value=value,
                    confidence=conf,
                    evidence=[anchored],
                )
            )

        # Completeness over schema required paths.
        required = schema.required_paths()
        present = sum(1 for r in required if _has_path(fields, r))
        completeness = 1.0 if not required else present / len(required)
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0

        return ExtractionResult(
            schema_name=schema.doc_type,
            schema_version=schema.version,
            provider="mock",
            model_name="mock-fixture-v1",
            prompt_version=None,
            fields=fields,
            field_confidence=dict(zip([f.path for f in evidence], confidences, strict=False)),
            evidence=evidence,
            completeness=completeness,
            average_field_confidence=avg_conf,
        )


def _has_path(obj: Any, path: str) -> bool:
    current: Any = obj
    for part in path.split("."):
        if isinstance(current, dict) and part in current and current[part] not in (None, ""):
            current = current[part]
            continue
        return False
    return True
