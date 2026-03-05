from typing import Any, Literal

from pydantic import BaseModel, Field

Severity = Literal["hard", "risk"]


class RuleConfig(BaseModel):
    id: str = Field(..., min_length=1)
    dimension: str = Field(default="general", min_length=1)
    severity: Severity
    message: str = Field(..., min_length=1)
    when: dict[str, Any]


class PetRulesConfig(BaseModel):
    description: str = Field(..., min_length=1)
    rules: list[RuleConfig] = Field(default_factory=list)


class RulesConfig(BaseModel):
    pets: dict[str, PetRulesConfig] = Field(default_factory=dict)
