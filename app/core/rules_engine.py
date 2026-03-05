from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping
from collections.abc import Iterable

STRICT_FACT_CONFLICTS = False


@dataclass(slots=True)
class EvalResult:
    passed: bool
    used_facts: dict[str, Any] = field(default_factory=dict)
    children: list["EvalResult"] = field(default_factory=list)
    debug: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


class Expr:
    def evaluate(self, facts: Mapping[str, Any]) -> EvalResult:
        raise NotImplementedError


@dataclass(slots=True)
class Predicate(Expr):
    field: str
    op: str
    expected: Any

    def evaluate(self, facts: Mapping[str, Any]) -> EvalResult:
        meta = {
            "kind": "predicate",
            "field": self.field,
            "op": self.op,
            "expected": self.expected,
        }
        if self.field not in facts:
            return EvalResult(
                passed=False,
                used_facts={self.field: None},
                debug=f"Missing fact: {self.field}",
                meta={**meta, "actual": None, "missing": True},
            )

        actual = facts[self.field]
        try:
            passed = _compare(actual=actual, op=self.op, expected=self.expected)
            compare_error: str | None = None
        except ValueError as exc:
            passed = False
            compare_error = str(exc)

        debug = f"predicate({self.field} {self.op} {self.expected!r}) -> {passed}"
        if compare_error:
            debug = f"{debug}; compare_error={compare_error}"
        return EvalResult(
            passed=passed,
            used_facts={self.field: actual},
            debug=debug,
            meta={**meta, "actual": actual, "missing": False, "compare_error": compare_error},
        )


@dataclass(slots=True)
class And(Expr):
    children_expr: list[Expr]

    def evaluate(self, facts: Mapping[str, Any]) -> EvalResult:
        child_results: list[EvalResult] = []
        used_facts: dict[str, Any] = {}
        conflicts: list[dict[str, Any]] = []
        for child in self.children_expr:
            result = child.evaluate(facts)
            child_results.append(result)
            conflicts.extend(_merge_used_facts(used_facts, result.used_facts))
            if not result.passed:
                return EvalResult(
                    passed=False,
                    used_facts=used_facts,
                    children=child_results,
                    debug="and(short-circuit)",
                    meta={"fact_conflicts": conflicts} if conflicts else {},
                )

        return EvalResult(
            passed=True,
            used_facts=used_facts,
            children=child_results,
            debug="and",
            meta={"fact_conflicts": conflicts} if conflicts else {},
        )


@dataclass(slots=True)
class Or(Expr):
    children_expr: list[Expr]

    def evaluate(self, facts: Mapping[str, Any]) -> EvalResult:
        child_results: list[EvalResult] = []
        used_facts: dict[str, Any] = {}
        conflicts: list[dict[str, Any]] = []
        for child in self.children_expr:
            result = child.evaluate(facts)
            child_results.append(result)
            conflicts.extend(_merge_used_facts(used_facts, result.used_facts))
            if result.passed:
                return EvalResult(
                    passed=True,
                    used_facts=used_facts,
                    children=child_results,
                    debug="or(short-circuit)",
                    meta={"fact_conflicts": conflicts} if conflicts else {},
                )

        return EvalResult(
            passed=False,
            used_facts=used_facts,
            children=child_results,
            debug="or",
            meta={"fact_conflicts": conflicts} if conflicts else {},
        )


@dataclass(slots=True)
class Not(Expr):
    child_expr: Expr

    def evaluate(self, facts: Mapping[str, Any]) -> EvalResult:
        child_result = self.child_expr.evaluate(facts)
        return EvalResult(
            passed=not child_result.passed,
            used_facts=dict(child_result.used_facts),
            children=[child_result],
            debug="not",
        )


def compile_expr(node: dict[str, Any]) -> Expr:
    if not isinstance(node, dict):
        raise ValueError(f"Expression must be a dict, got {type(node).__name__}")

    if "predicate" in node:
        _ensure_allowed_keys(node, {"predicate"})
        predicate_node = node["predicate"]
        if not isinstance(predicate_node, dict):
            raise ValueError("'predicate' must be a dict")
        return compile_expr(predicate_node)

    if "all" in node or "and" in node:
        if "all" in node and "and" in node:
            raise ValueError("Expression node cannot contain both 'all' and 'and'")
        key = "all" if "all" in node else "and"
        _ensure_allowed_keys(node, {key})
        raw_children = node[key]
        if not isinstance(raw_children, list):
            raise ValueError(f"'{key}' must be a list")
        return And([compile_expr(child) for child in raw_children])

    if "any" in node or "or" in node:
        if "any" in node and "or" in node:
            raise ValueError("Expression node cannot contain both 'any' and 'or'")
        key = "any" if "any" in node else "or"
        _ensure_allowed_keys(node, {key})
        raw_children = node[key]
        if not isinstance(raw_children, list):
            raise ValueError(f"'{key}' must be a list")
        return Or([compile_expr(child) for child in raw_children])

    if "not" in node:
        _ensure_allowed_keys(node, {"not"})
        raw_child = node["not"]
        if not isinstance(raw_child, dict):
            raise ValueError("'not' must be a dict")
        return Not(compile_expr(raw_child))

    for key in ("field", "op", "value"):
        if key not in node:
            raise ValueError(f"Invalid predicate, missing '{key}'")
    _ensure_allowed_keys(node, {"field", "op", "value"})

    field_name = node["field"]
    op = node["op"]
    expected = node["value"]
    if not isinstance(field_name, str) or not field_name:
        raise ValueError("'field' must be a non-empty string")
    if not isinstance(op, str) or not op:
        raise ValueError("'op' must be a non-empty string")

    return Predicate(field=field_name, op=op, expected=expected)


def _compare(actual: Any, op: str, expected: Any) -> bool:
    normalized = op.strip().lower()
    aliases = {
        "eq": "=",
        "ne": "!=",
        "gt": ">",
        "lt": "<",
        "gte": ">=",
        "lte": "<=",
    }
    normalized = aliases.get(normalized, normalized)

    if normalized == "=":
        return actual == expected
    if normalized == "!=":
        return actual != expected
    if normalized == ">":
        try:
            return actual > expected
        except TypeError as exc:
            raise ValueError(f"Operator '>' cannot compare {type(actual).__name__} and {type(expected).__name__}") from exc
    if normalized == "<":
        try:
            return actual < expected
        except TypeError as exc:
            raise ValueError(f"Operator '<' cannot compare {type(actual).__name__} and {type(expected).__name__}") from exc
    if normalized == ">=":
        try:
            return actual >= expected
        except TypeError as exc:
            raise ValueError(f"Operator '>=' cannot compare {type(actual).__name__} and {type(expected).__name__}") from exc
    if normalized == "<=":
        try:
            return actual <= expected
        except TypeError as exc:
            raise ValueError(f"Operator '<=' cannot compare {type(actual).__name__} and {type(expected).__name__}") from exc
    if normalized == "in":
        if not _is_membership_container(expected):
            raise ValueError(
                "Operator 'in' expects 'value' to be iterable (list/tuple/set/str/dict)"
            )
        return actual in expected
    if normalized == "contains":
        if not _is_membership_container(actual):
            raise ValueError(
                "Operator 'contains' expects fact value to be iterable (list/tuple/set/str/dict)"
            )
        return expected in actual

    raise ValueError(f"Unsupported operator: {op}")


def _ensure_allowed_keys(node: dict[str, Any], allowed_keys: set[str]) -> None:
    extra_keys = set(node.keys()) - allowed_keys
    if extra_keys:
        raise ValueError(
            f"Invalid expression node: extra keys {sorted(extra_keys)} are not allowed for {sorted(allowed_keys)}"
        )


def _is_membership_container(value: Any) -> bool:
    if isinstance(value, (list, tuple, set, frozenset, str, dict)):
        return True
    return isinstance(value, Iterable)


def _merge_used_facts(target: dict[str, Any], incoming: dict[str, Any]) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    for key, value in incoming.items():
        if key in target and target[key] != value:
            conflict = {"field": key, "left": target[key], "right": value}
            conflicts.append(conflict)
            if STRICT_FACT_CONFLICTS:
                raise ValueError(
                    f"Conflicting used_facts for '{key}': {target[key]!r} vs {value!r}"
                )
            continue
        target[key] = value
    return conflicts


def run_self_check() -> None:
    expr = compile_expr(
        {
            "all": [
                {"field": "home_size_m2", "op": ">=", "value": 30},
                {
                    "any": [
                        {"field": "budget_monthly", "op": ">=", "value": 12000},
                        {"field": "has_yard", "op": "=", "value": True},
                    ]
                },
                {"not": {"field": "hours_away_per_day", "op": ">", "value": 12}},
            ]
        }
    )

    ok_result = expr.evaluate(
        {
            "home_size_m2": 42,
            "budget_monthly": 15000,
            "has_yard": False,
            "hours_away_per_day": 9,
        }
    )
    assert ok_result.passed is True
    assert ok_result.used_facts == {
        "home_size_m2": 42,
        "budget_monthly": 15000,
        "hours_away_per_day": 9,
    }

    fail_result = expr.evaluate(
        {
            "home_size_m2": 25,
            "budget_monthly": 9000,
            "has_yard": False,
            "hours_away_per_day": 13,
        }
    )
    assert fail_result.passed is False


if __name__ == "__main__":
    run_self_check()
    print("rules_engine self-check: ok")
