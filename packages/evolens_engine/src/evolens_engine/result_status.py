"""Deterministic, inspectable scientific result assessment."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

ResultStatus = Literal[
    "Strong evidence",
    "Promising",
    "Uncertain",
    "Fragile",
    "Failed verification",
    "Not evaluated",
]

POLICY_VERSION = "evolens-result-status/v1"


def _primary(task_type: str, metrics: Mapping[str, Any] | None) -> float | None:
    if not metrics:
        return None
    key = "balanced_accuracy" if task_type == "classification" else "r2"
    value = metrics.get(key)
    return float(value) if isinstance(value, (int, float)) else None


def _baseline_scores(
    task_type: str, baselines: Sequence[Mapping[str, Any]] | None
) -> list[tuple[str, float]]:
    values: list[tuple[str, float]] = []
    for index, baseline in enumerate(baselines or []):
        metrics = baseline.get("test_metrics")
        score = _primary(task_type, metrics if isinstance(metrics, Mapping) else None)
        if score is not None:
            values.append((str(baseline.get("name", f"baseline_{index + 1}")), score))
    return values


def assess_result(
    *,
    task_type: str,
    validation_metrics: Mapping[str, Any] | None,
    test_metrics: Mapping[str, Any] | None,
    baselines: Sequence[Mapping[str, Any]] | None = None,
    verification: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Assign a status from measured evidence only; GPT output is not accepted."""

    validation = _primary(task_type, validation_metrics)
    test = _primary(task_type, test_metrics)
    if validation is None or test is None:
        return {
            "policy_version": POLICY_VERSION,
            "status": "Not evaluated",
            "reasons": ["Validation and held-out evidence are both required."],
            "physical_validation": False,
        }

    reasons: list[str] = []
    factors: dict[str, Any] = {
        "validation_primary": validation,
        "held_out_primary": test,
        "validation_test_gap": validation - test,
    }
    leakage = (verification or {}).get("leakage_checks", {})
    shuffle = (verification or {}).get("shuffled_label_test", {})
    if isinstance(leakage, Mapping) and leakage.get("status") == "fail":
        reasons.append("Critical split or group leakage was detected.")
    if isinstance(shuffle, Mapping) and shuffle.get("status") == "fail":
        reasons.append("The shuffled-label control failed.")
    if reasons:
        return {
            "policy_version": POLICY_VERSION,
            "status": "Failed verification",
            "reasons": reasons,
            "factors": factors,
            "physical_validation": False,
        }

    baseline_values = _baseline_scores(task_type, baselines)
    if baseline_values:
        best_name, best_score = max(baseline_values, key=lambda item: item[1])
        factors["best_measured_baseline"] = {"name": best_name, "score": best_score}
        factors["gap_to_best_baseline"] = test - best_score
        if test < best_score - 0.01:
            reasons.append(
                f"Held-out performance is below the best measured baseline ({best_name})."
            )

    gap = validation - test
    if gap >= 0.12:
        reasons.append("The validation-to-test generalization gap is substantial.")

    stability = (verification or {}).get("repeated_seed_stability", {})
    raw_seed_sigma = stability.get("standard_deviation") if isinstance(stability, Mapping) else None
    seed_sigma = float(raw_seed_sigma) if isinstance(raw_seed_sigma, (int, float)) else None
    factors["repeated_seed_standard_deviation"] = seed_sigma
    if seed_sigma is not None and seed_sigma >= 0.12:
        reasons.append("Repeated split/seed performance is unstable.")

    robustness = (verification or {}).get("robustness", [])
    degradations = [
        float(item["degradation"])
        for item in robustness
        if isinstance(item, Mapping) and isinstance(item.get("degradation"), (int, float))
    ]
    worst_degradation = max(degradations) if degradations else None
    factors["worst_robustness_degradation"] = worst_degradation
    if worst_degradation is not None and worst_degradation >= 0.15:
        reasons.append("At least one recorded robustness stress causes a large degradation.")

    statistical = (verification or {}).get("statistical_evidence", {})
    interval = (
        statistical.get("held_out_bootstrap_95_percent_ci", {})
        if isinstance(statistical, Mapping)
        else {}
    )
    lower = interval.get("lower") if isinstance(interval, Mapping) else None
    upper = interval.get("upper") if isinstance(interval, Mapping) else None
    ci_width = (
        float(upper) - float(lower)
        if isinstance(lower, (int, float)) and isinstance(upper, (int, float))
        else None
    )
    factors["held_out_ci_width"] = ci_width

    chance = 0.0
    if isinstance(shuffle, Mapping) and isinstance(shuffle.get("chance_reference"), (int, float)):
        chance = float(shuffle["chance_reference"])
    if task_type == "regression" and test < 0:
        return {
            "policy_version": POLICY_VERSION,
            "status": "Failed verification",
            "reasons": ["Held-out R² is below the constant-reference level.", *reasons],
            "factors": factors,
            "physical_validation": False,
        }
    if reasons:
        return {
            "policy_version": POLICY_VERSION,
            "status": "Fragile",
            "reasons": reasons,
            "factors": factors,
            "physical_validation": False,
            "recommended_action": "Further design work recommended",
        }

    if (
        ci_width is None
        or ci_width > 0.25
        or (isinstance(lower, (int, float)) and float(lower) <= chance)
    ):
        status: ResultStatus = "Uncertain"
        reasons.append("Statistical uncertainty is not yet narrow enough for a stronger claim.")
    elif (
        gap <= 0.05
        and (seed_sigma is None or seed_sigma < 0.05)
        and (worst_degradation is None or worst_degradation < 0.08)
    ):
        status = "Strong evidence"
        reasons.append("Held-out, stability, and robustness checks support the measured claim.")
    else:
        status = "Promising"
        reasons.append("Measured evidence is favorable, with limitations that remain reviewable.")
    return {
        "policy_version": POLICY_VERSION,
        "status": status,
        "reasons": reasons,
        "factors": factors,
        "physical_validation": False,
    }
