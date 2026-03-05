from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["hard", "risk"]
RiskLevel = Literal["low", "medium", "high"]


class UserProfile(BaseModel):
    hours_away_per_day: int = Field(..., ge=0, le=24, description="Сколько часов в день питомец будет один.")
    home_size_m2: int = Field(..., gt=0, description="Площадь жилья в квадратных метрах.")
    has_yard: bool = Field(..., description="Есть ли у семьи двор/придомовая территория.")
    budget_monthly: int = Field(..., ge=0, description="Ежемесячный бюджет на питомца.")
    experience_level: str = Field(..., min_length=1, description="Уровень опыта с питомцами.")
    has_children: bool = Field(default=False, description="Есть ли дети в семье.")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "hours_away_per_day": 10,
                "home_size_m2": 25,
                "has_yard": False,
                "budget_monthly": 12000,
                "experience_level": "beginner",
                "has_children": False,
            }
        }
    )


class Finding(BaseModel):
    code: str = Field(..., min_length=1, description="Идентификатор сработавшего правила.")
    severity: Severity
    message: str = Field(..., min_length=1, description="Человекочитаемое объяснение.")
    facts_used: dict[str, object] = Field(
        default_factory=dict,
        description="Факты профиля, использованные для этого вывода.",
    )


class PetEvaluation(BaseModel):
    pet_type: str = Field(..., min_length=1, description="Тип питомца.")
    compatible: bool
    risk_level: RiskLevel
    hard_fails: int = Field(..., ge=0, description="Количество блокирующих (hard) провалов.")
    risk_score: int = Field(..., ge=0, description="Суммарный риск-скор по risk-правилам.")
    hard_reasons: list[Finding] = Field(default_factory=list, description="Список блокирующих причин.")
    risks: list[Finding] = Field(default_factory=list, description="Список риск-факторов.")


class DecisionRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "profile": {
                    "hours_away_per_day": 10,
                    "home_size_m2": 25,
                    "has_yard": False,
                    "budget_monthly": 12000,
                    "experience_level": "beginner",
                    "has_children": False,
                }
            }
        }
    )

    profile: UserProfile
    pet_type: str | None = Field(
        default=None,
        min_length=1,
        description="Опционально: исходно интересующий тип. Сейчас движок все равно считает все типы.",
    )


class DecisionResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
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
                        "risk_level": "medium",
                        "hard_fails": 0,
                        "risk_score": 1,
                        "hard_reasons": [],
                        "risks": [
                            {
                                "code": "cat_min_home_size",
                                "severity": "risk",
                                "message": "Для комфортного содержания кошки желательно от 20 м2.",
                                "facts_used": {"home_size_m2": 25},
                            }
                        ],
                    }
                ],
                "evaluations": [],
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
    )

    best_match: PetEvaluation
    alternatives: list[PetEvaluation] = Field(default_factory=list)
    evaluations: list[PetEvaluation] = Field(default_factory=list)
    profile_echo: UserProfile | None = None


class PetsResponse(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {"pet_types": ["cat", "dog", "fish"]}})
    pet_types: list[str] = Field(default_factory=list, description="Доступные типы питомцев из rules.yaml.")


class RulesReloadResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {"status": "ok", "pet_types": ["cat", "dog", "fish"], "total_pet_types": 3}
        }
    )
    status: Literal["ok"]
    pet_types: list[str] = Field(default_factory=list)
    total_pet_types: int = Field(..., ge=0)


class EvaluateProfile(BaseModel):
    apartment_size_m2: int = Field(..., gt=0, description="Площадь квартиры в квадратных метрах.")
    has_children: bool = Field(default=False, description="Есть ли дети в семье.")
    monthly_budget_rub: int = Field(..., ge=0, description="Ежемесячный бюджет на питомца в рублях.")
    work_hours_per_day: int = Field(..., ge=0, le=24, description="Сколько часов в день вы вне дома.")
    has_yard: bool = Field(default=False, description="Есть ли двор/придомовая территория.")
    experience_level: str = Field(default="beginner", min_length=1, description="Опыт с питомцами.")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "apartment_size_m2": 40,
                "has_children": True,
                "monthly_budget_rub": 20000,
                "work_hours_per_day": 9,
            }
        }
    )


class EvaluateRequest(BaseModel):
    pet_type: str = Field(..., min_length=1, description="Тип питомца, который пользователь хочет завести.")
    profile: EvaluateProfile

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "pet_type": "dog",
                "profile": {
                    "apartment_size_m2": 40,
                    "has_children": True,
                    "monthly_budget_rub": 20000,
                    "work_hours_per_day": 9,
                },
            }
        }
    )


class AlternativeSuggestion(BaseModel):
    pet_type: str = Field(..., min_length=1)
    why: str = Field(..., min_length=1)


class EvaluateResponse(BaseModel):
    compatible: bool
    risk_level: RiskLevel
    reasons: list[str] = Field(default_factory=list)
    alternatives: list[AlternativeSuggestion] = Field(default_factory=list)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "compatible": False,
                "risk_level": "high",
                "reasons": [
                    "Собаке сложно оставаться одной дольше 8 часов в день.",
                    "Для собаки желательно жилье от 35 м2.",
                ],
                "alternatives": [
                    {"pet_type": "cat", "why": "Для вашего профиля меньше блокирующих ограничений и ниже риск."},
                    {"pet_type": "fish", "why": "Для вашего профиля ниже риск по времени и бюджету."},
                ],
            }
        }
    )
