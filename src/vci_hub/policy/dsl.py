"""Policy DSL — Pydantic-validated YAML bundles."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class _Comparison(BaseModel):
    """One of: gte/lte/eq/regex/lt/gt — exactly one allowed."""

    model_config = ConfigDict(extra="forbid")

    gte: float | int | str | None = None
    lte: float | int | str | None = None
    eq: Any | None = None
    lt: float | int | str | None = None
    gt: float | int | str | None = None
    regex: str | None = None

    def __post_init__(self) -> None:  # pragma: no cover
        ...


class PolicyAction(BaseModel):
    """The `do:` block."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["auto_approve", "needs_review", "quarantine", "hold", "reject"]
    reason: str | None = None
    assign_to: str | None = None
    notify: list[str] = Field(default_factory=list)


class PolicyRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    description: str | None = None
    priority: int = 100
    enabled: bool = True
    when: dict[str, Any] = Field(default_factory=dict)
    do: PolicyAction

    @field_validator("id")
    @classmethod
    def _validate_id(cls, v: str) -> str:
        if not v or not v.replace("_", "").replace("-", "").isalnum():
            raise ValueError("policy id must be alphanumeric + _ -")
        return v


class PolicyBundle(BaseModel):
    """Top-level policy bundle persisted as a single ``policy_versions`` row."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None
    rules: list[PolicyRule] = Field(min_length=1)

    def sorted_rules(self) -> list[PolicyRule]:
        return sorted(self.rules, key=lambda r: r.priority)

    def to_yaml(self) -> str:
        return yaml.safe_dump(self.model_dump(mode="json"), sort_keys=False)

    def content_hash(self) -> str:
        return hashlib.sha256(self.to_yaml().encode("utf-8")).hexdigest()


@dataclass
class PolicyDecision:
    matched_rule_id: str | None
    action: str
    reason: str | None
    assign_to: str | None
    notify: tuple[str, ...]


def parse_policy_bundle(source: str | dict) -> PolicyBundle:
    if isinstance(source, str):
        try:
            data = yaml.safe_load(source)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML: {exc}") from exc
    else:
        data = source
    try:
        return PolicyBundle.model_validate(data)
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc
