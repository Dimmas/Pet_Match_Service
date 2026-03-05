from fastapi import APIRouter, Body, HTTPException

from app.core.decision_engine import evaluate_pet
from app.core.models import (
    AlternativeSuggestion,
    DecisionRequest,
    DecisionResponse,
    EvaluateRequest,
    EvaluateResponse,
    PetEvaluation,
    PetsResponse,
    RulesReloadResponse,
    UserProfile,
)
from app.core.rules_loader import RulesLoaderError, rules_loader

router = APIRouter()


def _collect_evaluations(profile: UserProfile) -> list[PetEvaluation]:
    try:
        pet_types = rules_loader.get_pet_types()
    except RulesLoaderError as exc:
        raise HTTPException(status_code=500, detail=f"Unable to read rules: {exc}") from exc

    if not pet_types:
        raise HTTPException(status_code=500, detail="No pet types configured in rules")

    evaluations: list[PetEvaluation] = []
    for pet_type in pet_types:
        try:
            pet_rules = rules_loader.get_compiled_rules(pet_type)
        except KeyError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        evaluations.append(evaluate_pet(profile=profile, rules=pet_rules, pet_type=pet_type))
    return evaluations


def _rank_evaluations(evaluations: list[PetEvaluation]) -> list[PetEvaluation]:
    return sorted(evaluations, key=lambda item: (item.hard_fails, item.risk_score, item.pet_type))


def _alternative_why(target: PetEvaluation, candidate: PetEvaluation) -> str:
    improvements: list[str] = []
    if candidate.hard_fails < target.hard_fails:
        improvements.append("меньше блокирующих ограничений")
    if candidate.risk_score < target.risk_score:
        improvements.append("ниже суммарный риск")
    if candidate.compatible and not target.compatible:
        improvements.append("выше итоговая совместимость")

    if not improvements:
        improvements.append("профиль рисков не хуже")
    return f"Для вашего профиля у '{candidate.pet_type}' {', '.join(improvements)}."


@router.post(
    "/evaluate",
    response_model=EvaluateResponse,
    tags=["Decision"],
    summary="Оценить выбранный тип питомца",
    description=(
        "Проверяет совместимость указанного `pet_type` с профилем пользователя. "
        "Возвращает человекочитаемые причины и альтернативы, вычисленные из тех же правил."
    ),
    responses={
        200: {"description": "Результат оценки выбранного питомца."},
        404: {"description": "Указанный pet_type отсутствует в rules.yaml."},
        422: {"description": "Некорректный запрос."},
        500: {"description": "Ошибка загрузки/валидации правил."},
    },
)
def evaluate(payload: EvaluateRequest = Body(...)) -> EvaluateResponse:
    internal_profile = UserProfile(
        hours_away_per_day=payload.profile.work_hours_per_day,
        home_size_m2=payload.profile.apartment_size_m2,
        has_yard=payload.profile.has_yard,
        budget_monthly=payload.profile.monthly_budget_rub,
        experience_level=payload.profile.experience_level,
        has_children=payload.profile.has_children,
    )

    ranked = _rank_evaluations(_collect_evaluations(internal_profile))
    by_pet_type = {item.pet_type: item for item in ranked}
    target = by_pet_type.get(payload.pet_type)
    if target is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown pet_type '{payload.pet_type}'. Use GET /pets for available values.",
        )

    reasons = [item.message for item in target.hard_reasons] + [item.message for item in target.risks]
    if not reasons:
        reasons = ["По текущим правилам критичных ограничений не найдено."]

    target_key = (target.hard_fails, target.risk_score, target.pet_type)
    better_candidates = [
        item for item in ranked if item.pet_type != target.pet_type and (item.hard_fails, item.risk_score, item.pet_type) < target_key
    ]
    fallback_candidates = [item for item in ranked if item.pet_type != target.pet_type]
    alternative_source = better_candidates if better_candidates else fallback_candidates
    alternatives = [
        AlternativeSuggestion(pet_type=item.pet_type, why=_alternative_why(target=target, candidate=item))
        for item in alternative_source[:3]
    ]

    return EvaluateResponse(
        compatible=target.compatible,
        risk_level=target.risk_level,
        reasons=reasons,
        alternatives=alternatives,
    )


@router.post(
    "/decision",
    response_model=DecisionResponse,
    tags=["Decision"],
    summary="Оценить совместимость профиля с питомцами",
    description=(
        "Проверяет профиль пользователя по всем типам питомцев из текущих правил, "
        "выбирает best match и возвращает альтернативы. "
        "Решения детерминированные: только на основе правил из `rules.yaml`."
    ),
    response_description="Лучшая рекомендация, альтернативы и полный ранжированный список.",
    responses={
        200: {
            "description": "Оценка успешно выполнена.",
            "content": {
                "application/json": {
                    "example": {
                        "best_match": {
                            "pet_type": "fish",
                            "compatible": True,
                            "risk_level": "low",
                            "hard_fails": 0,
                            "risk_score": 0,
                            "hard_reasons": [],
                            "risks": [],
                        },
                        "alternatives": [
                            {
                                "pet_type": "cat",
                                "compatible": True,
                                "risk_level": "low",
                                "hard_fails": 0,
                                "risk_score": 0,
                                "hard_reasons": [],
                                "risks": [],
                            }
                        ],
                        "evaluations": [
                            {
                                "pet_type": "fish",
                                "compatible": True,
                                "risk_level": "low",
                                "hard_fails": 0,
                                "risk_score": 0,
                                "hard_reasons": [],
                                "risks": [],
                            },
                            {
                                "pet_type": "dog",
                                "compatible": False,
                                "risk_level": "medium",
                                "hard_fails": 1,
                                "risk_score": 1,
                                "hard_reasons": [
                                    {
                                        "code": "dog_max_hours_away",
                                        "severity": "hard",
                                        "message": "Собаке сложно оставаться одной дольше 8 часов в день.",
                                        "facts_used": {"hours_away_per_day": 10},
                                    }
                                ],
                                "risks": [
                                    {
                                        "code": "dog_min_home_size",
                                        "severity": "risk",
                                        "message": "Для собаки желательно жилье от 35 м2.",
                                        "facts_used": {"home_size_m2": 25},
                                    }
                                ],
                            },
                        ],
                        "profile_echo": {
                            "hours_away_per_day": 10,
                            "home_size_m2": 25,
                            "has_yard": False,
                            "budget_monthly": 12000,
                            "experience_level": "beginner",
                            "has_children": False,
                        },
                    }
                }
            },
        },
        500: {"description": "Ошибка загрузки/валидации правил."},
        422: {"description": "Невалидный JSON или некорректные поля профиля."},
    },
)
def decision(
    payload: DecisionRequest = Body(
        ...,
        examples={
            "small_apartment_busy_schedule": {
                "summary": "Маленькая квартира и мало времени",
                "description": "Профиль, где собака вероятно получит hard fail по времени.",
                "value": {
                    "profile": {
                        "hours_away_per_day": 10,
                        "home_size_m2": 25,
                        "has_yard": False,
                        "budget_monthly": 12000,
                        "experience_level": "beginner",
                        "has_children": False,
                    }
                },
            },
            "comfortable_profile": {
                "summary": "Комфортный профиль",
                "value": {
                    "profile": {
                        "hours_away_per_day": 6,
                        "home_size_m2": 55,
                        "has_yard": True,
                        "budget_monthly": 25000,
                        "experience_level": "intermediate",
                        "has_children": True,
                    }
                },
            },
        },
    )
) -> DecisionResponse:
    ranked = _rank_evaluations(_collect_evaluations(payload.profile))
    best_match = ranked[0]
    alternatives = ranked[1:4]

    return DecisionResponse(
        best_match=best_match,
        alternatives=alternatives,
        evaluations=ranked,
        profile_echo=payload.profile,
    )


@router.get(
    "/pets",
    response_model=PetsResponse,
    tags=["Rules"],
    summary="Список доступных типов питомцев",
    description="Возвращает все `pet_type`, доступные в загруженном rules-конфиге.",
    responses={500: {"description": "Ошибка чтения rules.yaml"}},
)
def get_pet_types() -> PetsResponse:
    try:
        return PetsResponse(pet_types=rules_loader.get_pet_types())
    except RulesLoaderError as exc:
        raise HTTPException(status_code=500, detail=f"Unable to read rules: {exc}") from exc


@router.post(
    "/rules/reload",
    response_model=RulesReloadResponse,
    tags=["Rules"],
    summary="Перезагрузить правила с диска",
    description=(
        "Перечитывает `rules.yaml`, валидирует структуру и перекомпилирует выражения "
        "без перезапуска сервиса."
    ),
    responses={
        200: {"description": "Правила успешно перезагружены."},
        500: {"description": "Ошибка чтения или валидации rules.yaml."},
    },
)
def reload_rules() -> RulesReloadResponse:
    try:
        config = rules_loader.reload()
    except RulesLoaderError as exc:
        raise HTTPException(status_code=500, detail=f"Unable to reload rules: {exc}") from exc

    pet_types = sorted(config.pets.keys())
    return RulesReloadResponse(status="ok", pet_types=pet_types, total_pet_types=len(pet_types))
