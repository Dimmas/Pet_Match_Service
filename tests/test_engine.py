from app.api import decision, evaluate
from app.core.decision_engine import evaluate_pet
from app.core.models import DecisionRequest, EvaluateRequest, UserProfile
from app.core.rules_engine import _merge_used_facts, compile_expr
from app.core.rules_loader import Rule
import pytest


def _profile(**overrides) -> UserProfile:
    data = {
        "hours_away_per_day": 8,
        "home_size_m2": 40,
        "has_yard": False,
        "budget_monthly": 20000,
        "experience_level": "beginner",
        "has_children": False,
    }
    data.update(overrides)
    return UserProfile(**data)


def test_predicate_evaluate_pass_and_fail() -> None:
    expr = compile_expr({"field": "home_size_m2", "op": ">=", "value": 30})

    ok = expr.evaluate({"home_size_m2": 35})
    bad = expr.evaluate({"home_size_m2": 20})

    assert ok.passed is True
    assert bad.passed is False
    assert ok.used_facts == {"home_size_m2": 35}
    assert bad.used_facts == {"home_size_m2": 20}


def test_compile_and_or_not() -> None:
    expr = compile_expr(
        {
            "all": [
                {"field": "home_size_m2", "op": ">=", "value": 30},
                {
                    "any": [
                        {"field": "budget_monthly", "op": ">=", "value": 15000},
                        {"field": "has_yard", "op": "=", "value": True},
                    ]
                },
                {"not": {"field": "hours_away_per_day", "op": ">", "value": 12}},
            ]
        }
    )

    passed = expr.evaluate(
        {
            "home_size_m2": 40,
            "budget_monthly": 16000,
            "has_yard": False,
            "hours_away_per_day": 9,
        }
    )
    failed = expr.evaluate(
        {
            "home_size_m2": 25,
            "budget_monthly": 9000,
            "has_yard": False,
            "hours_away_per_day": 13,
        }
    )

    assert passed.passed is True
    assert failed.passed is False
    # Short-circuit in "any": has_yard should not be read when budget predicate already passed.
    assert "has_yard" not in passed.used_facts


def test_evaluate_pet_hard_vs_risk() -> None:
    rules = [
        Rule(
            id="hard_time",
            severity="hard",
            dimension="time",
            message="Слишком долго отсутствуете: {hours_away_per_day}",
            when_expr=compile_expr(
                {"field": "hours_away_per_day", "op": "<=", "value": 8}
            ),
        ),
        Rule(
            id="risk_budget",
            severity="risk",
            dimension="budget",
            message="Бюджет низкий: {budget_monthly}",
            when_expr=compile_expr({"field": "budget_monthly", "op": ">=", "value": 15000}),
        ),
    ]

    evaluation = evaluate_pet(
        profile=_profile(hours_away_per_day=10, budget_monthly=10000),
        rules=rules,
        pet_type="dog",
    )

    assert evaluation.hard_fails == 1
    assert evaluation.risk_score == 1
    assert len(evaluation.hard_reasons) == 1
    assert len(evaluation.risks) == 1
    assert evaluation.hard_reasons[0].facts_used == {"hours_away_per_day": 10}
    assert evaluation.risks[0].facts_used == {"budget_monthly": 10000}
    assert evaluation.compatible is False


def test_decision_ranks_alternatives_for_non_dog_profile() -> None:
    request = DecisionRequest(
        profile=_profile(hours_away_per_day=10, home_size_m2=25, budget_monthly=12000),
    )

    response = decision(request)

    assert response.best_match.pet_type in {"cat", "fish"}
    dog_eval = next(item for item in response.evaluations if item.pet_type == "dog")
    assert dog_eval.hard_fails >= 1
    assert dog_eval.hard_reasons
    assert len(response.alternatives) <= 3


def test_decision_sorted_by_hard_then_risk() -> None:
    request = DecisionRequest(
        profile=_profile(hours_away_per_day=10, home_size_m2=25, budget_monthly=12000),
    )

    response = decision(request)
    ranked = response.evaluations
    ranking_keys = [(item.hard_fails, item.risk_score, item.pet_type) for item in ranked]

    assert ranking_keys == sorted(ranking_keys)


def test_evaluate_endpoint_non_dog_profile_has_reasons_and_alternatives() -> None:
    request = EvaluateRequest(
        pet_type="dog",
        profile={
            "apartment_size_m2": 25,
            "has_children": False,
            "monthly_budget_rub": 12000,
            "work_hours_per_day": 10,
        },
    )

    response = evaluate(request)

    assert response.compatible is False
    assert response.reasons
    alt_pet_types = {item.pet_type for item in response.alternatives}
    assert "cat" in alt_pet_types or "fish" in alt_pet_types


def test_compile_expr_rejects_mixed_node_keys() -> None:
    with pytest.raises(ValueError):
        compile_expr(
            {
                "and": [{"field": "home_size_m2", "op": ">=", "value": 30}],
                "field": "home_size_m2",
                "op": ">=",
                "value": 30,
            }
        )


def test_membership_compare_type_error_goes_to_meta() -> None:
    expr = compile_expr({"field": "home_size_m2", "op": "in", "value": 35})
    result = expr.evaluate({"home_size_m2": 30})

    assert result.passed is False
    assert result.meta.get("compare_error")


def test_merge_used_facts_detects_conflicts() -> None:
    target = {"field_a": 1}
    conflicts = _merge_used_facts(target, {"field_a": 2, "field_b": 3})

    assert conflicts == [{"field": "field_a", "left": 1, "right": 2}]
    assert target == {"field_a": 1, "field_b": 3}
