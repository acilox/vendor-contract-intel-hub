"""Extractor primitives shared by mock and LLM implementations."""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any

from vci_hub.parsing import ParsedDocument
from vci_hub.schemas import SchemaDescriptor


class ExtractorError(RuntimeError):
    """Raised when an extractor cannot produce a result."""


@dataclass
class EvidenceCandidate:
    """Where in the source document a value came from."""

    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    text_snippet: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    confidence: float = 0.0


@dataclass
class ExtractedField:
    path: str
    value: Any
    confidence: float = 0.0
    evidence: list[EvidenceCandidate] = field(default_factory=list)


@dataclass
class ExtractionResult:
    schema_name: str
    schema_version: int
    provider: str
    model_name: str | None
    prompt_version: str | None
    fields: dict[str, Any]
    field_confidence: dict[str, float]
    evidence: list[ExtractedField]
    completeness: float
    average_field_confidence: float
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    latency_ms: int | None = None

    def to_summary(self) -> dict[str, Any]:
        return {
            "schema": f"{self.schema_name} v{self.schema_version}",
            "provider": self.provider,
            "model": self.model_name,
            "fields": self.fields,
            "completeness": self.completeness,
            "average_field_confidence": self.average_field_confidence,
        }


class Extractor(abc.ABC):
    """Base class for every extractor."""

    name: str = "base"

    @abc.abstractmethod
    def extract(
        self,
        *,
        parsed: ParsedDocument,
        schema: SchemaDescriptor,
    ) -> ExtractionResult: ...
