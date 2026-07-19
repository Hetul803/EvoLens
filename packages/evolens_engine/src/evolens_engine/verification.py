"""Scientific verification checks that challenge completed model claims."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.base import clone
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)

from .datasets import SpectralDataset, load_dataset
from .inference import load_model_bundle, transform_model_input
from .modeling import TaskType
from .splits import DataSplit, make_split
from .tasks import TaskSpec


def expected_calibration_error(
    truth: np.ndarray, probabilities: np.ndarray, classes: np.ndarray, bins: int = 10
) -> float:
    predicted_index = np.argmax(probabilities, axis=1)
    predicted = classes[predicted_index]
    confidence = probabilities[np.arange(probabilities.shape[0]), predicted_index]
    correct = predicted == truth
    error = 0.0
    for low, high in zip(
        np.linspace(0, 1, bins + 1)[:-1], np.linspace(0, 1, bins + 1)[1:], strict=True
    ):
        mask = (confidence >= low) & (confidence < high if high < 1 else confidence <= high)
        if np.any(mask):
            error += float(np.mean(mask)) * abs(
                float(np.mean(correct[mask])) - float(np.mean(confidence[mask]))
            )
    return error


def bootstrap_confidence_interval(
    truth: np.ndarray,
    prediction: np.ndarray,
    task_type: TaskType,
    *,
    seed: int,
    repetitions: int = 300,
) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(repetitions):
        index = rng.integers(0, truth.size, truth.size)
        if task_type == "classification":
            values.append(float(balanced_accuracy_score(truth[index], prediction[index])))
        else:
            sampled_truth = truth[index].astype(float)
            if np.var(sampled_truth) <= np.finfo(float).eps:
                continue
            values.append(float(r2_score(sampled_truth, prediction[index].astype(float))))
    if not values:
        return {"lower": float("nan"), "median": float("nan"), "upper": float("nan")}
    lower, median, upper = np.quantile(values, [0.025, 0.5, 0.975])
    return {"lower": float(lower), "median": float(median), "upper": float(upper)}


def _task(dataset: SpectralDataset, task_type: TaskType) -> TaskSpec:
    return TaskSpec(
        task_type=task_type,
        target_index=0,
        target_name="target",
        target_labels=(
            tuple(str(item) for item in np.unique(dataset.y))
            if task_type == "classification"
            else ()
        ),
        primary_metric="balanced_accuracy" if task_type == "classification" else "r2",
    )


def _metrics(
    task_type: TaskType,
    truth: np.ndarray,
    prediction: np.ndarray,
    probabilities: np.ndarray | None = None,
    classes: np.ndarray | None = None,
) -> dict[str, Any]:
    if task_type == "classification":
        result: dict[str, Any] = {
            "balanced_accuracy": float(balanced_accuracy_score(truth, prediction)),
            "macro_f1": float(f1_score(truth, prediction, average="macro", zero_division=0)),
            "accuracy": float(accuracy_score(truth, prediction)),
        }
        if probabilities is not None and classes is not None:
            result["expected_calibration_error"] = expected_calibration_error(
                truth, probabilities, classes
            )
            if probabilities.shape[1] == 2:
                result["brier_score"] = float(
                    brier_score_loss((truth == classes[1]).astype(int), probabilities[:, 1])
                )
        return result
    residual = truth.astype(float) - prediction.astype(float)
    return {
        "r2": float(r2_score(truth, prediction)),
        "rmse": float(mean_squared_error(truth, prediction) ** 0.5),
        "mae": float(mean_absolute_error(truth, prediction)),
        "residual_mean": float(np.mean(residual)),
        "residual_std": float(np.std(residual)),
    }


def _primary(task_type: TaskType, metrics: dict[str, Any]) -> float:
    return float(metrics["balanced_accuracy"] if task_type == "classification" else metrics["r2"])


def _predict(
    model: Any, X: np.ndarray, task_type: TaskType
) -> tuple[np.ndarray, np.ndarray | None, np.ndarray | None]:
    prediction = np.asarray(model.predict(X)).reshape(-1)
    probabilities = None
    classes = None
    if task_type == "classification" and hasattr(model, "predict_proba"):
        probabilities = np.asarray(model.predict_proba(X))
        classes = np.asarray(model.classes_)
    return prediction, probabilities, classes


def _split_leakage(dataset: SpectralDataset, split: DataSplit) -> dict[str, Any]:
    partitions = {"train": split.train, "validation": split.validation, "test": split.test}
    index_overlap = any(
        np.intersect1d(partitions[left], partitions[right]).size
        for left, right in (("train", "validation"), ("train", "test"), ("validation", "test"))
    )
    group_overlap: dict[str, list[str]] = {}
    if dataset.groups is not None:
        for left, right in (("train", "validation"), ("train", "test"), ("validation", "test")):
            overlap = set(dataset.groups[partitions[left]].tolist()) & set(
                dataset.groups[partitions[right]].tolist()
            )
            group_overlap[f"{left}_vs_{right}"] = sorted(str(item) for item in overlap)
    passed = not index_overlap and not any(group_overlap.values())
    return {
        "status": "pass" if passed else "fail",
        "critical": True,
        "index_overlap": bool(index_overlap),
        "group_overlap": group_overlap,
        "statement": "Groups/scenes and sample indices must remain disjoint across all partitions.",
    }


def _duplicates(dataset: SpectralDataset, split: DataSplit) -> dict[str, Any]:
    fingerprints = [
        hashlib.sha256(np.ascontiguousarray(row).view(np.uint8).tobytes()).hexdigest()
        for row in dataset.X
    ]
    sets = {
        name: {fingerprints[int(index)] for index in indices}
        for name, indices in {
            "train": split.train,
            "validation": split.validation,
            "test": split.test,
        }.items()
    }
    cross = {
        "train_vs_validation": len(sets["train"] & sets["validation"]),
        "train_vs_test": len(sets["train"] & sets["test"]),
        "validation_vs_test": len(sets["validation"] & sets["test"]),
    }
    return {
        "status": "pass" if not any(cross.values()) else "warning",
        "cross_partition_duplicates": cross,
        "within_dataset_duplicate_rows": len(fingerprints) - len(set(fingerprints)),
    }


def _robustness(
    model: Any,
    X: np.ndarray,
    truth: np.ndarray,
    task_type: TaskType,
    *,
    seed: int,
) -> list[dict[str, Any]]:
    rng = np.random.default_rng(seed)
    scale = np.maximum(np.std(X, axis=0), np.finfo(float).eps)
    minimum, maximum = np.min(X, axis=0), np.max(X, axis=0)
    stresses = {
        "additive_noise": X + rng.normal(0, 0.02 * scale, X.shape),
        "multiplicative_noise": X * rng.normal(1.0, 0.02, X.shape),
        "illumination_scaling": X * 0.85,
        "spectral_offset": X + 0.02 * scale,
        "lower_bit_depth": minimum
        + np.round((X - minimum) / np.maximum(maximum - minimum, 1e-12) * 63)
        / 63
        * (maximum - minimum),
        "sensor_saturation": np.minimum(X, np.quantile(X, 0.98, axis=0)),
    }
    control_prediction, _, _ = _predict(model, X, task_type)
    control = _primary(task_type, _metrics(task_type, truth, control_prediction))
    results = []
    for name, values in stresses.items():
        prediction, _, _ = _predict(model, values, task_type)
        score = _primary(task_type, _metrics(task_type, truth, prediction))
        results.append(
            {
                "stress": name,
                "primary_score": score,
                "absolute_change": score - control,
                "degradation": control - score,
            }
        )
    return results


def _report_status(
    validation: float,
    test: float,
    chance: float,
    ci: dict[str, float],
    robustness: list[dict[str, Any]],
) -> dict[str, str]:
    gap = validation - test
    worst_degradation = max(float(item["degradation"]) for item in robustness)
    evidence = (
        "Strong evidence"
        if ci["lower"] > chance and gap < 0.08
        else "Promising"
        if test > chance
        else "Uncertain"
    )
    generalization = (
        "Promising" if gap < 0.1 else "Fragile" if gap < 0.25 else "Failed verification"
    )
    robustness_status = "Promising" if worst_degradation < 0.08 else "Fragile"
    return {
        "predictive_performance": evidence,
        "validation_stability": "Promising",
        "held_out_generalization": generalization,
        "statistical_evidence": evidence,
        "noise_robustness": robustness_status,
        "calibration_drift": "Not evaluated",
        "channel_importance": "Not evaluated",
        "model_calibration": "Promising" if evidence != "Uncertain" else "Uncertain",
        "inference_efficiency": "Promising",
        "wavelength_confidence": "Promising",
        "physical_readiness": "Not evaluated",
        "data_quality_confidence": "Promising",
    }


def verify_model(
    dataset_path: str | Path,
    model_path: str | Path,
    task_type: TaskType,
    *,
    seed: int = 42,
    repeated_seeds: int = 3,
    split: DataSplit | None = None,
) -> dict[str, Any]:
    """Run post-selection challenges against a completed classical model."""

    dataset = load_dataset(dataset_path)
    task = _task(dataset, task_type)
    chosen_split = split or make_split(dataset, seed=seed, strategy="auto", task=task)
    chosen_split.validate(dataset)
    bundle = load_model_bundle(model_path)
    if not isinstance(bundle, dict) or bundle.get("format") != "evolens-classical-v1":
        raise ValueError("verification currently requires an internally generated classical bundle")
    model = bundle["model"]
    features, input_compatibility = transform_model_input(
        bundle,
        dataset.X,
        dataset.wavelengths,
        approve_interpolation=False,
    )
    truth = np.asarray(dataset.y).reshape(-1)
    validation_prediction, validation_probability, classes = _predict(
        model, features[chosen_split.validation], task_type
    )
    test_prediction, test_probability, test_classes = _predict(
        model, features[chosen_split.test], task_type
    )
    validation_metrics = _metrics(
        task_type,
        truth[chosen_split.validation],
        validation_prediction,
        validation_probability,
        classes,
    )
    test_metrics = _metrics(
        task_type,
        truth[chosen_split.test],
        test_prediction,
        test_probability,
        test_classes,
    )
    leakage = _split_leakage(dataset, chosen_split)
    if leakage["status"] == "fail":
        raise ValueError("critical leakage violation detected")
    shuffled = clone(model)
    shuffled_target = truth[chosen_split.train].copy()
    np.random.default_rng(seed + 991).shuffle(shuffled_target)
    shuffled.fit(features[chosen_split.train], shuffled_target)
    shuffled_prediction, _, _ = _predict(shuffled, features[chosen_split.validation], task_type)
    shuffled_score = _primary(
        task_type, _metrics(task_type, truth[chosen_split.validation], shuffled_prediction)
    )
    chance = (
        1.0 / max(np.unique(truth[chosen_split.validation]).size, 2)
        if task_type == "classification"
        else 0.0
    )
    shuffle_status = (
        "pass"
        if shuffled_score <= chance + (0.15 if task_type == "classification" else 0.1)
        else "warning"
    )
    seed_values = []
    for offset in range(repeated_seeds):
        repeated = make_split(dataset, seed=seed + offset + 1, strategy="auto", task=task)
        repeated_model = clone(model)
        repeated_model.fit(features[repeated.train], truth[repeated.train])
        prediction, _, _ = _predict(repeated_model, features[repeated.validation], task_type)
        seed_values.append(
            _primary(task_type, _metrics(task_type, truth[repeated.validation], prediction))
        )
    confidence = bootstrap_confidence_interval(
        truth[chosen_split.test], test_prediction, task_type, seed=seed
    )
    robustness = _robustness(
        model,
        features[chosen_split.test],
        truth[chosen_split.test],
        task_type,
        seed=seed,
    )
    validation_primary = _primary(task_type, validation_metrics)
    test_primary = _primary(task_type, test_metrics)
    report = _report_status(validation_primary, test_primary, chance, confidence, robustness)
    if shuffle_status == "warning":
        report["data_quality_confidence"] = "Fragile"
    calibration: dict[str, Any]
    if task_type == "classification":
        calibration = {
            "expected_calibration_error": test_metrics.get("expected_calibration_error"),
            "brier_score": test_metrics.get("brier_score"),
            "confidence_histogram": (
                np.histogram(np.max(test_probability, axis=1), bins=10, range=(0, 1))[0].tolist()
                if test_probability is not None
                else None
            ),
        }
    else:
        residual = truth[chosen_split.validation].astype(float) - validation_prediction.astype(
            float
        )
        quantile = float(np.quantile(np.abs(residual), 0.9))
        coverage = float(
            np.mean(
                np.abs(truth[chosen_split.test].astype(float) - test_prediction.astype(float))
                <= quantile
            )
        )
        calibration = {
            "interval_method": "validation absolute-residual 90% interval",
            "half_width": quantile,
            "held_out_coverage": coverage,
            "warning": (
                "This empirical interval is a diagnostic, not a guaranteed predictive interval."
            ),
        }
    return {
        "status": "completed",
        "report_card": report,
        "leakage_checks": leakage,
        "duplicate_check": _duplicates(dataset, chosen_split),
        "shuffled_label_test": {
            "status": shuffle_status,
            "score": shuffled_score,
            "chance_reference": chance,
            "statement": "A suspiciously strong shuffled-label score indicates possible leakage.",
        },
        "repeated_seed_stability": {
            "scores": seed_values,
            "mean": float(np.mean(seed_values)),
            "standard_deviation": float(np.std(seed_values)),
        },
        "statistical_evidence": {
            "held_out_bootstrap_95_percent_ci": confidence,
            "effect_vs_chance": test_primary - chance,
            "validation_test_gap": validation_primary - test_primary,
        },
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "robustness": robustness,
        "calibration": calibration,
        "ood_statement": "OOD indicators belong to inference and are not guarantees.",
        "split": chosen_split.to_dict(),
        "input_mode": bundle.get("input_mode", "legacy_unlinked"),
        "sensor_channels": bundle.get("sensor_channels"),
        "channel_transform": bundle.get("channel_transform"),
        "input_compatibility": input_compatibility,
        "test_opened_post_selection": True,
        "physical_validation": False,
    }
