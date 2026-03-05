from pathlib import Path
from dataclasses import dataclass
from threading import RLock

import yaml
from pydantic import ValidationError

from app.core.config import RulesConfig, Severity
from app.core.rules_engine import Expr, compile_expr


@dataclass(slots=True)
class Rule:
    id: str
    severity: Severity
    dimension: str
    message: str
    when_expr: Expr


class RulesLoader:
    def __init__(self, rules_path: Path):
        self._rules_path = rules_path
        self._config: RulesConfig | None = None
        self._compiled_rules: dict[str, list[Rule]] = {}
        self._lock = RLock()

    @property
    def rules_path(self) -> Path:
        return self._rules_path

    def load(self) -> RulesConfig:
        if not self._rules_path.exists():
            raise FileNotFoundError(f"Rules file not found: {self._rules_path}")

        raw_data = yaml.safe_load(self._rules_path.read_text(encoding="utf-8")) or {}
        new_config = RulesConfig.model_validate(raw_data)
        new_compiled_rules = self._compile_rules(new_config)
        with self._lock:
            self._config = new_config
            self._compiled_rules = new_compiled_rules
            config = self._config
        if config is None:
            raise RuntimeError("Rules loader failed to initialize config")
        return config

    def reload(self) -> RulesConfig:
        return self.load()

    def get_config(self) -> RulesConfig:
        with self._lock:
            cached_config = self._config
        if cached_config is None:
            return self.load()
        return cached_config

    def get_pet_types(self) -> list[str]:
        return sorted(self.get_config().pets.keys())

    def get_compiled_rules(self, pet_type: str) -> list[Rule]:
        self.get_config()
        with self._lock:
            rules = self._compiled_rules.get(pet_type)
        if rules is None:
            raise KeyError(f"Unknown pet_type: {pet_type}")
        return list(rules)

    def _compile_rules(self, config: RulesConfig) -> dict[str, list[Rule]]:
        compiled: dict[str, list[Rule]] = {}
        for pet_type, pet_rules in config.pets.items():
            pet_compiled: list[Rule] = []
            for rule_config in pet_rules.rules:
                pet_compiled.append(
                    Rule(
                        id=rule_config.id,
                        severity=rule_config.severity,
                        dimension=rule_config.dimension,
                        message=rule_config.message,
                        when_expr=compile_expr(rule_config.when),
                    )
                )
            compiled[pet_type] = pet_compiled
        return compiled


RULES_PATH = Path(__file__).resolve().parents[2] / "rules.yaml"
rules_loader = RulesLoader(rules_path=RULES_PATH)


RulesLoaderError = (FileNotFoundError, ValidationError, yaml.YAMLError, ValueError, RuntimeError)


def run_self_check() -> None:
    config = rules_loader.reload()
    assert config.pets, "No pets loaded from rules config"

    first_pet = next(iter(sorted(config.pets.keys())))
    compiled = rules_loader.get_compiled_rules(first_pet)
    assert compiled, f"No compiled rules for pet_type={first_pet}"
    assert all(isinstance(rule, Rule) for rule in compiled)
    assert all(hasattr(rule.when_expr, "evaluate") for rule in compiled)


if __name__ == "__main__":
    run_self_check()
    print("rules_loader self-check: ok")
