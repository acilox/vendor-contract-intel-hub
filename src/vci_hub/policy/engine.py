"""Policy engine — evaluates a bundle against an extraction + risk context."""

from __future__ import annotations

import re
from typing import Any

from vci_hub.policy.dsl import PolicyBundle, PolicyDecision, PolicyRule
from vci_hub.validation import get_path


def _check_comparison(spec: dict[str, Any], value: Any) -> bool:
    """Evaluate one comparison block like ``{"gte": 0.9}``."""

    if value is None:
        return False
    if "gte" in spec:
        return _as_number(value) >= _as_number(spec["gte"])
    if "lte" in spec:
        return _as_number(value) <= _as_number(spec["lte"])
    if "gt" in spec:
        return _as_number(value) > _as_number(spec["gt"])
    if "lt" in spec:
        return _as_number(value) < _as_number(spec["lt"])
    if "eq" in spec:
        return value == spec["eq"]
    if "regex" in spec:
        return re.match(str(spec["regex"]), str(value)) is not None
    return False


def _as_number(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _evaluate_when(when: dict[str, Any], context: dict[str, Any]) -> bool:
    """Generic ``when`` evaluator.

    Supported keys:
    * top-level scalars (``doc_type``, ``validation_passed``, ``risk_band``,
      ``duplicate``) — match by equality.
    * top-level objects — evaluated as comparison blocks against
      ``context["confidence"]`` / ``context["risk_score"]``.
    * dotted keys like ``fields.expiry`` — resolved against the extracted fields
      and compared.
    """

    for key, expected in when.items():
        actual = _resolve(key, context)
        if isinstance(expected, dict):
            if not _check_comparison(expected, actual):
                return False
        else:
            if actual != expected:
                return False
    return True


def _resolve(key: str, context: dict[str, Any]) -> Any:
    if key.startswith("fields."):
        return get_path(context.get("fields", {}), key[len("fields."):])
    return context.get(key)


class PolicyEngine:
    def __init__(self, bundle: PolicyBundle) -> None:
        self._rules = [r for r in bundle.sorted_rules() if r.enabled]

    def evaluate(self, context: dict[str, Any]) -> PolicyDecision | None:
        for rule in self._rules:
            if _evaluate_when(rule.when, context):
                return PolicyDecision(
                    matched_rule_id=rule.id,
                    action=rule.do.action,
                    reason=rule.do.reason or rule.description,
                    assign_to=rule.do.assign_to,
                    notify=tuple(rule.do.notify),
                )
        return None


def evaluate(bundle: PolicyBundle, context: dict[str, Any]) -> PolicyDecision | None:
    return PolicyEngine(bundle).evaluate(context)
