"""Validation-only channel-count evidence and deterministic recommendation policy."""

from __future__ import annotations

import io
import math
import time
from collections.abc import Mapping, Sequence
from typing import Any

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import balanced_accuracy_score, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .datasets import SpectralDataset
from .sensor import transform_with_channels
from .splits import DataSplit

POLICY_VERSION = "evolens-channel-count/v1"


def _mean(values: Sequence[float]) -> float:
    return float(np.mean(np.asarray(values, dtype=float)))


def _standard_error(values: Sequence[float]) -> float:
    array = np.asarray(values, dtype=float)
    return float(np.std(array, ddof=1) / math.sqrt(array.size)) if array.size > 1 else 0.0


def _ci(values: Sequence[float]) -> dict[str, float]:
    mean = _mean(values)
    half = 1.96 * _standard_error(values)
    return {"lower": mean - half, "mean": mean, "upper": mean + half}


def recommend_channel_count(
    evidence: Sequence[Mapping[str, Any]],
    *,
    maximum_channels: int,
    performance_retention: float = 0.98,
    noninferiority_margin: float = 0.02,
    maximum_robustness_degradation: float = 0.12,
    maximum_redundancy: float = 0.45,
) -> dict[str, Any]:
    """Recommend the smallest defensible K without using held-out test evidence."""

    if not evidence:
        raise ValueError("at least one K-level validation result is required")
    ordered = sorted(evidence, key=lambda item: int(item["k"]))
    if any(int(item["k"]) < 1 for item in ordered):
        raise ValueError("channel counts must be positive")
    eligible_budget = [item for item in ordered if int(item["k"]) <= maximum_channels]
    if not eligible_budget:
        raise ValueError("no evaluated channel count satisfies the hardware budget")
    best = max(eligible_budget, key=lambda item: _mean(item["validation_scores"]))
    best_scores = [float(value) for value in best["validation_scores"]]
    best_mean = _mean(best_scores)
    retention_floor = best_mean - max(abs(best_mean) * (1.0 - performance_retention), 1e-12)
    rows: list[dict[str, Any]] = []
    previous_scores: list[float] | None = None
    for item in ordered:
        scores = [float(value) for value in item["validation_scores"]]
        paired_best = np.asarray(best_scores[: min(len(best_scores), len(scores))]) - np.asarray(
            scores[: min(len(best_scores), len(scores))]
        )
        paired_se = _standard_error(paired_best.tolist()) if paired_best.size else 0.0
        allowed_difference = max(noninferiority_margin, 1.96 * paired_se)
        mean_score = _mean(scores)
        marginal = None
        paired_marginal_se = None
        if previous_scores is not None:
            size = min(len(previous_scores), len(scores))
            paired_gain = np.asarray(scores[:size]) - np.asarray(previous_scores[:size])
            marginal = _mean(paired_gain.tolist())
            paired_marginal_se = _standard_error(paired_gain.tolist())
        robustness_degradation = float(item.get("worst_robustness_degradation", 1.0))
        redundancy = float(item.get("spectral_redundancy", 1.0))
        noninferior = best_mean - mean_score <= allowed_difference
        retained = mean_score >= retention_floor
        satisfies = (
            int(item["k"]) <= maximum_channels
            and noninferior
            and retained
            and robustness_degradation <= maximum_robustness_degradation
            and redundancy <= maximum_redundancy
        )
        rows.append(
            {
                **dict(item),
                "validation_distribution": scores,
                "validation_ci_95": _ci(scores),
                "validation_mean": mean_score,
                "marginal_gain_over_previous_k": marginal,
                "paired_marginal_standard_error": paired_marginal_se,
                "paired_difference_to_best": best_mean - mean_score,
                "paired_difference_standard_error": paired_se,
                "noninferiority_margin_used": allowed_difference,
                "statistically_noninferior": noninferior,
                "retains_required_performance": retained,
                "satisfies_recommendation_policy": satisfies,
            }
        )
        previous_scores = scores
    recommended = next((item for item in rows if item["satisfies_recommendation_policy"]), None)
    fallback = False
    if recommended is None:
        recommended = max(
            (item for item in rows if int(item["k"]) <= maximum_channels),
            key=lambda item: float(item["validation_mean"]),
        )
        fallback = True
    maximum_performance = max(
        (item for item in rows if int(item["k"]) <= maximum_channels),
        key=lambda item: float(item["validation_mean"]),
    )
    acceptable = [
        item
        for item in rows
        if int(item["k"]) <= maximum_channels
        and float(item["validation_mean"]) >= retention_floor
        and float(item.get("worst_robustness_degradation", 1.0)) <= maximum_robustness_degradation
    ]
    smallest = acceptable[0] if acceptable else recommended
    resamples = min(len(item["validation_scores"]) for item in rows)
    confidence = (
        "high" if resamples >= 6 and not fallback else "moderate" if resamples >= 3 else "low"
    )
    uncertainty = (
        "No K satisfied every noninferiority, robustness, and redundancy threshold; the "
        "highest validated score within budget is shown as a fallback."
        if fallback
        else "Recommendation uncertainty reflects matched group resamples, validation intervals, "
        "response stability, and the configured engineering proxies."
    )
    return {
        "policy_version": POLICY_VERSION,
        "selection_data": "matched_group_aware_validation_only",
        "held_out_test_used": False,
        "thresholds": {
            "maximum_channels": maximum_channels,
            "performance_retention": performance_retention,
            "retention_floor": retention_floor,
            "noninferiority_margin": noninferiority_margin,
            "maximum_robustness_degradation": maximum_robustness_degradation,
            "maximum_redundancy": maximum_redundancy,
        },
        "recommended_balance": int(recommended["k"]),
        "maximum_validated_performance": int(maximum_performance["k"]),
        "smallest_acceptable_design": int(smallest["k"]),
        "recommendation_confidence": confidence,
        "main_uncertainty": uncertainty,
        "fallback_used": fallback,
        "k_results": rows,
        "override": {
            "allowed": True,
            "consequence": (
                "Selecting another K creates a new sensor-design version and requires new "
                "model training, verification, inference, and export."
            ),
        },
    }


def measure_design_engineering(
    dataset: SpectralDataset,
    split: DataSplit,
    channels: list[dict[str, float]],
    task_type: str,
    seed: int,
) -> dict[str, float]:
    """Measure exact-response robustness, size, latency, redundancy, and drift stability."""

    compact, _, responses = transform_with_channels(
        dataset.X, dataset.wavelengths, channels, seed=seed
    )
    estimator: Any = Pipeline(
        [
            ("scale", StandardScaler()),
            (
                "model",
                LogisticRegression(max_iter=1_500, class_weight="balanced", random_state=seed)
                if task_type == "classification"
                else Ridge(alpha=1.0),
            ),
        ]
    )
    target = np.asarray(dataset.y).reshape(-1)
    estimator.fit(compact[split.train], target[split.train])

    def score(values: np.ndarray) -> float:
        prediction = estimator.predict(values)
        return float(
            balanced_accuracy_score(target[split.validation], prediction)
            if task_type == "classification"
            else r2_score(target[split.validation], prediction)
        )

    base = score(compact[split.validation])
    degradations: list[float] = []
    shifted_centers: list[list[float]] = []
    for shift in (-2.0, 2.0):
        shifted = [{**item, "center": float(item["center"]) + shift} for item in channels]
        shifted_values, _, _ = transform_with_channels(
            dataset.X[split.validation], dataset.wavelengths, shifted, seed=seed
        )
        shifted_score = score(shifted_values)
        degradations.append(base - shifted_score)
        shifted_centers.append([float(item["center"]) for item in shifted])
    rng = np.random.default_rng(seed)
    scale = float(np.std(dataset.X[split.train]))
    noisy_source = dataset.X[split.validation] + rng.normal(
        0.0, max(scale, 1e-12) * 0.01, dataset.X[split.validation].shape
    )
    noisy_values, _, _ = transform_with_channels(
        noisy_source, dataset.wavelengths, channels, seed=seed
    )
    degradations.append(base - score(noisy_values))
    norms = np.linalg.norm(responses, axis=1, keepdims=True)
    cosine = (responses / np.maximum(norms, 1e-12)) @ (responses / np.maximum(norms, 1e-12)).T
    redundancy = float(np.max(cosine - np.eye(cosine.shape[0]))) if cosine.shape[0] > 1 else 0.0
    started = time.perf_counter()
    transform_with_channels(dataset.X, dataset.wavelengths, channels, seed=seed)
    latency_ms = (time.perf_counter() - started) * 1000.0 / max(dataset.n_samples, 1)
    buffer = io.BytesIO()
    joblib.dump(estimator, buffer, compress=3)
    span = float(dataset.wavelengths[-1] - dataset.wavelengths[0])
    manufacturing_proxy = float(
        np.mean([min(1.0, 8.0 / max(float(item["fwhm"]), 1e-12)) for item in channels]) * 0.5
        + redundancy * 0.5
    )
    return {
        "base_validation_score": base,
        "worst_robustness_degradation": max(0.0, max(degradations)),
        "spectral_redundancy": redundancy,
        "model_size_bytes": float(len(buffer.getvalue())),
        "transform_latency_ms_per_sample": latency_ms,
        "manufacturing_proxy": manufacturing_proxy,
        "wavelength_span": span,
        "drift_center_stability_proxy": float(
            np.std(np.asarray(shifted_centers, dtype=float), axis=0).mean()
        ),
    }
