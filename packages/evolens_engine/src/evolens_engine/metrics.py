"""Task-aware measured metric computation."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    log_loss,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    roc_auc_score,
)

from .tasks import TaskSpec


def regression_metrics(
    y_true: np.ndarray, y_pred: np.ndarray, *, training_target_scale: float
) -> dict[str, float]:
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    scale = max(float(training_target_scale), float(np.finfo(float).eps))
    return {
        "r2": float(r2_score(y_true, y_pred)),
        "rmse": rmse,
        "nrmse": rmse / scale,
        "mae": float(mean_absolute_error(y_true, y_pred)),
    }


def classification_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    *,
    probabilities: np.ndarray | None = None,
    classes: np.ndarray | None = None,
) -> dict[str, float]:
    result = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "f1_macro": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
    }
    if probabilities is not None and classes is not None:
        try:
            result["log_loss"] = float(log_loss(y_true, probabilities, labels=classes))
            if classes.size == 2:
                result["roc_auc"] = float(roc_auc_score(y_true, probabilities[:, 1]))
            else:
                result["roc_auc"] = float(
                    roc_auc_score(y_true, probabilities, labels=classes, multi_class="ovr")
                )
        except ValueError:
            # A held-out partition may lack a rare class; undefined metrics stay absent.
            pass
    return result


def measured_metrics(
    task: TaskSpec,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    *,
    training_target_scale: float = 1.0,
    probabilities: np.ndarray | None = None,
    classes: np.ndarray | None = None,
) -> dict[str, float]:
    if task.task_type == "regression":
        return regression_metrics(y_true, y_pred, training_target_scale=training_target_scale)
    return classification_metrics(y_true, y_pred, probabilities=probabilities, classes=classes)


def primary_score(task: TaskSpec, metrics: dict[str, float]) -> float:
    key = task.resolved_primary_metric
    if key == "neg_rmse":
        return -metrics["rmse"]
    if key == "neg_mae":
        return -metrics["mae"]
    if key not in metrics:
        raise ValueError(f"primary metric {key} is undefined on this partition")
    return metrics[key]


def degradation(original: float, perturbed: float) -> dict[str, float]:
    absolute = original - perturbed
    denominator = max(abs(original), float(np.finfo(float).eps))
    return {
        "original": float(original),
        "perturbed": float(perturbed),
        "absolute_degradation": float(absolute),
        "relative_degradation": float(absolute / denominator),
    }


def json_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    """Convert NumPy values and reject non-finite metrics before persistence."""

    result: dict[str, Any] = {}
    for key, value in metrics.items():
        if isinstance(value, dict):
            result[key] = json_metrics(value)
        elif isinstance(value, (np.floating, float)):
            numeric = float(value)
            if not np.isfinite(numeric):
                raise ValueError(f"metric {key} is not finite")
            result[key] = numeric
        elif isinstance(value, np.integer):
            result[key] = int(value)
        else:
            result[key] = value
    return result
