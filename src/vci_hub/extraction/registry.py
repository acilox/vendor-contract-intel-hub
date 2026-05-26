"""Extractor selection based on current settings."""

from __future__ import annotations

from vci_hub.config import Settings, get_settings
from vci_hub.extraction.base import Extractor
from vci_hub.extraction.llm import LLMExtractor
from vci_hub.extraction.mock import MockExtractor


def get_extractor(settings: Settings | None = None) -> Extractor:
    s = settings or get_settings()
    if s.is_mock or s.llm_provider == "mock":
        return MockExtractor()
    return LLMExtractor(provider=s.llm_provider)
