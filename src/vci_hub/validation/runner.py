"""Rule evaluation engine."""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass
from typing import Any

from vci_hub.schemas import SchemaDescriptor, ValidationRuleSpec


@dataclass(frozen=True)
class RuleEvaluation:
    rule_id: str
    rule: str
    passed: bool
    severity: str
    field_path: str | None
    message: str | None
    details: dict[str, Any]


def get_path(fields: dict[str, Any], path: str) -> Any:
    current: Any = fields
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            return None
        if current is None:
            return None
    return current


def _resolve_time_token(token: Any, now: _dt.date) -> _dt.date | None:
    if isinstance(token, _dt.date):
        return token
    if not isinstance(token, str):
        return None
    if token == "now":
        return now
    if token.startswith("now+") and token.endswith("d"):
        try:
            days = int(token[4:-1])
            return now + _dt.timedelta(days=days)
        except ValueError:
            return None
    if token.startswith("now-") and token.endswith("d"):
        try:
            days = int(token[4:-1])
            return now - _dt.timedelta(days=days)
        except ValueError:
            return None
    return _parse_date(token)


def _parse_date(value: Any) -> _dt.date | None:
    if isinstance(value, _dt.date):
        return value
    if not isinstance(value, str):
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"):
        try:
            return _dt.datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _to_number(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.replace(",", "").replace("$", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _eval_one(rule: ValidationRuleSpec, fields: dict[str, Any], now: _dt.date) -> RuleEvaluation:
    if rule.rule == "required":
        val = get_path(fields, rule.field_path or "")
        passed = val not in (None, "", [], {})
        return _result(rule, passed, "required", {})

    if rule.rule == "regex":
        val = get_path(fields, rule.field_path or "")
        if val is None:
            return _result(rule, False, "regex_missing", {"value": val})
        passed = re.match(str(rule.value), str(val)) is not None
        return _result(rule, passed, "regex", {"value": val, "pattern": rule.value})

    if rule.rule == "one_of":
        val = get_path(fields, rule.field_path or "")
        choices = tuple(rule.value or ())
        passed = val in choices
        return _result(rule, passed, "one_of", {"value": val, "choices": list(choices)})

    if rule.rule in {"gte", "lte"}:
        val = _to_number(get_path(fields, rule.field_path or ""))
        threshold = _to_number(rule.value)
        if val is None or threshold is None:
            return _result(rule, False, rule.rule, {"value": val, "threshold": threshold})
        passed = val >= threshold if rule.rule == "gte" else val <= threshold
        return _result(rule, passed, rule.rule, {"value": val, "threshold": threshold})

    if rule.rule == "date_before":
        if not rule.fields or len(rule.fields) != 2:
            return _result(rule, False, "date_before_misconfigured", {})
        a, b = rule.fields
        d_a = _resolve_time_token(get_path(fields, a) if not _is_time_token(a) else a, now)
        d_b = _resolve_time_token(get_path(fields, b) if not _is_time_token(b) else b, now)
        if d_a is None or d_b is None:
            return _result(rule, False, "date_before_missing", {"a": str(d_a), "b": str(d_b)})
        passed = d_a <= d_b
        return _result(rule, passed, "date_before", {"a": str(d_a), "b": str(d_b)})

    if rule.rule == "sum_equals":
        if not rule.fields or not rule.target:
            return _result(rule, False, "sum_equals_misconfigured", {})
        addends = [_to_number(get_path(fields, f)) or 0.0 for f in rule.fields]
        target = _to_number(get_path(fields, rule.target))
        if target is None:
            return _result(rule, False, "sum_equals_missing_target", {"target": rule.target})
        total = sum(addends)
        tolerance = rule.tolerance or 0.0
        passed = abs(total - target) <= tolerance
        return _result(
            rule, passed, "sum_equals",
            {"sum": total, "target": target, "tolerance": tolerance, "fields": list(rule.fields)},
        )

    return _result(rule, False, "unknown_rule", {"rule": rule.rule})


def _is_time_token(token: str) -> bool:
    return token == "now" or token.startswith("now+") or token.startswith("now-")


def _result(
    rule: ValidationRuleSpec, passed: bool, kind: str, details: dict[str, Any]
) -> RuleEvaluation:
    return RuleEvaluation(
        rule_id=rule.id,
        rule=rule.rule,
        passed=passed,
        severity=rule.severity,
        field_path=rule.field_path or (rule.fields[0] if rule.fields else None),
        message=rule.message,
        details={"kind": kind, **details},
    )


def evaluate_rules(
    schema: SchemaDescriptor,
    fields: dict[str, Any],
    *,
    now: _dt.date | None = None,
) -> list[RuleEvaluation]:
    today = now or _dt.date.today()
    return [_eval_one(rule, fields, today) for rule in schema.rules]
