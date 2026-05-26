"""Extractor framework + bundled implementations."""

from vci_hub.extraction.base import (
    EvidenceCandidate,
    ExtractedField,
    ExtractionResult,
    Extractor,
    ExtractorError,
)
from vci_hub.extraction.llm import LLMExtractor
from vci_hub.extraction.mock import MockExtractor
from vci_hub.extraction.registry import get_extractor

__all__ = [
    "EvidenceCandidate",
    "ExtractedField",
    "ExtractionResult",
    "Extractor",
    "ExtractorError",
    "LLMExtractor",
    "MockExtractor",
    "get_extractor",
]
