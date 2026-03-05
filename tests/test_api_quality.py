from pathlib import Path

import pytest
import yaml
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import evaluate, get_pet_types, reload_rules
from app.core.models import EvaluateRequest
from app.main import health


def test_health_endpoint_returns_ok() -> None:
    assert health() == {"status": "ok"}


def test_evaluate_returns_404_for_unknown_pet_type() -> None:
    request = EvaluateRequest(
        pet_type="unknown_pet",
        profile={
            "apartment_size_m2": 35,
            "has_children": False,
            "monthly_budget_rub": 12000,
            "work_hours_per_day": 8,
        },
    )

    with pytest.raises(HTTPException) as exc:
        evaluate(request)

    assert exc.value.status_code == 404
    assert "Unknown pet_type" in str(exc.value.detail)


def test_evaluate_returns_422_when_profile_field_missing() -> None:
    with pytest.raises(ValidationError):
        EvaluateRequest(
            pet_type="dog",
            profile={
                "apartment_size_m2": 35,
                "has_children": False,
                "monthly_budget_rub": 12000,
            },
        )


def test_evaluate_happy_path_has_human_reasons_and_alternatives() -> None:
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

    assert response.reasons
    assert len(response.alternatives) <= 3
    assert all(item.pet_type and item.why for item in response.alternatives)


def test_rules_reload_updates_pets_without_restart() -> None:
    rules_path = Path("rules.yaml")
    original_text = rules_path.read_text(encoding="utf-8")
    data = yaml.safe_load(original_text)

    try:
        data["pets"]["hamster"] = {
            "description": "Тестовый pet_type для проверки reload.",
            "rules": [
                {
                    "id": "hamster_min_budget",
                    "dimension": "budget",
                    "severity": "risk",
                    "message": "Нужен бюджет от 3000 в месяц.",
                    "when": {"field": "budget_monthly", "op": "gte", "value": 3000},
                }
            ],
        }
        rules_path.write_text(
            yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )

        reload_response = reload_rules()
        assert reload_response.status == "ok"

        pets_response = get_pet_types()
        assert "hamster" in pets_response.pet_types
    finally:
        rules_path.write_text(original_text, encoding="utf-8")
        reload_rules()
