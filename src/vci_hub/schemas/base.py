"""Schema primitives shared by every document type."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Literal

import yaml

FieldType = Literal[
    "string",
    "integer",
    "number",
    "money",
    "bool",
    "date",
    "list[string]",
    "list[object]",
    "object",
]


@dataclass(frozen=True)
class ValidationRuleSpec:
    """Declarative validation rule. Interpreted by ``vci_hub.validation``."""

    id: str
    rule: str  # required | gte | lte | regex | date_before | sum_equals | one_of
    severity: Literal["info", "warn", "error"] = "error"
    field_path: str | None = None
    value: Any = None
    fields: tuple[str, ...] | None = None
    target: str | None = None
    tolerance: float | None = None
    message: str | None = None


@dataclass(frozen=True)
class FieldDescriptor:
    """Per-field descriptor used to build prompts + validate output."""

    path: str
    type: FieldType
    required: bool = False
    description: str = ""
    extractor_hint: str | None = None
    example: Any = None


@dataclass(frozen=True)
class SchemaDescriptor:
    """Full schema for one document type."""

    doc_type: str
    version: int
    title: str
    description: str
    fields: tuple[FieldDescriptor, ...]
    rules: tuple[ValidationRuleSpec, ...] = field(default_factory=tuple)

    def field_path_set(self) -> set[str]:
        return {f.path for f in self.fields}

    def required_paths(self) -> tuple[str, ...]:
        return tuple(f.path for f in self.fields if f.required)

    def to_yaml(self) -> str:
        data = {
            "doc_type": self.doc_type,
            "version": self.version,
            "title": self.title,
            "description": self.description,
            "fields": [
                {
                    "path": f.path,
                    "type": f.type,
                    "required": f.required,
                    "description": f.description,
                    "extractor_hint": f.extractor_hint,
                    "example": f.example,
                }
                for f in self.fields
            ],
            "rules": [
                {k: v for k, v in r.__dict__.items() if v is not None} for r in self.rules
            ],
        }
        return yaml.safe_dump(data, sort_keys=False)

    def content_hash(self) -> str:
        return hashlib.sha256(self.to_yaml().encode("utf-8")).hexdigest()
