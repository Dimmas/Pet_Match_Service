from app.core.models import Finding, PetEvaluation, RiskLevel, UserProfile
from app.core.rules_loader import Rule

MISSING_POLICY_BY_SEVERITY: dict[str, str] = {
    "hard": "fail",
    "risk": "skip",
}


def evaluate_pet(profile: UserProfile, rules: list[Rule], pet_type: str = "unknown") -> PetEvaluation:
    facts = profile.model_dump()
    hard_reasons: list[Finding] = []
    risks: list[Finding] = []
    risk_score = 0

    for rule in rules:
        result = rule.when_expr.evaluate(facts)
        if result.passed:
            continue

        is_missing = bool(result.meta.get("missing"))
        missing_policy = MISSING_POLICY_BY_SEVERITY.get(rule.severity, "fail")
        if is_missing and missing_policy == "skip":
            # Unknown fact for risk rule is treated as neutral (no score impact).
            continue

        facts_used = dict(result.used_facts)
        message = _render_message(rule.message, {**facts_used, **result.meta})
        finding = Finding(
            code=rule.id,
            severity=rule.severity,
            message=message,
            facts_used=facts_used,
        )

        if rule.severity == "hard":
            hard_reasons.append(finding)
            continue

        risks.append(finding)
        risk_score += 1

    hard_fails = len(hard_reasons)
    risk_level = _risk_level(risk_score=risk_score)
    compatible = hard_fails == 0 and risk_score <= 1

    return PetEvaluation(
        pet_type=pet_type,
        compatible=compatible,
        risk_level=risk_level,
        hard_fails=hard_fails,
        risk_score=risk_score,
        hard_reasons=hard_reasons,
        risks=risks,
    )


def _risk_level(risk_score: int) -> RiskLevel:
    if risk_score == 0:
        return "low"
    if risk_score <= 2:
        return "medium"
    return "high"


def _render_message(message_template: str, facts_used: dict[str, object]) -> str:
    try:
        return message_template.format(**facts_used)
    except KeyError:
        return message_template
