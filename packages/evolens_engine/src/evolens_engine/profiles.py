"""CPU deployment profiles with explicit compute envelopes."""

from __future__ import annotations

from typing import Any, Literal

ProfileName = Literal["quick", "balanced", "thorough"]

_PROFILES: dict[ProfileName, dict[str, Any]] = {
    "quick": {
        "population_size": 8,
        "generations": 3,
        "extra_trees_estimators": 60,
        "robustness_trials": 3,
        "intent": "interactive CPU preview; measured duration depends on dataset size",
    },
    "balanced": {
        "population_size": 20,
        "generations": 10,
        "extra_trees_estimators": 160,
        "robustness_trials": 5,
        "intent": "default workstation exploration",
    },
    "thorough": {
        "population_size": 48,
        "generations": 30,
        "extra_trees_estimators": 320,
        "robustness_trials": 10,
        "intent": "longer CPU study; benchmark locally before use",
    },
}


def deployment_profile(name: ProfileName = "balanced") -> dict[str, Any]:
    if name not in _PROFILES:
        raise ValueError(f"unknown deployment profile: {name}")
    return dict(_PROFILES[name])
