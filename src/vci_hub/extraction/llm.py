"""LLM extractor adapter (Phase 3 will wire Anthropic / OpenAI / Ollama).

In Phase 1 this class exists so the rest of the pipeline can target the same
interface. Calling ``extract`` raises until the live providers land — switching
back to mock mode (the default) keeps everything working.
"""

from __future__ import annotations

from vci_hub.extraction.base import ExtractionResult, Extractor, ExtractorError
from vci_hub.parsing import ParsedDocument
from vci_hub.schemas import SchemaDescriptor


class LLMExtractor(Extractor):
    name = "llm"

    def __init__(self, provider: str) -> None:
        self.provider = provider

    def extract(
        self,
        *,
        parsed: ParsedDocument,
        schema: SchemaDescriptor,
    ) -> ExtractionResult:
        raise ExtractorError(
            f"LLM extractor for provider={self.provider!r} is not wired yet. "
            "Run with CONNECTOR_MODE=mock (the default) — live providers ship in Phase 3."
        )
