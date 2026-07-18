"""Prediction-task contracts shared by evaluation and split logic."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from .datasets import SpectralDataset

TaskType = Literal["regression", "classification"]


@dataclass(frozen=True, slots=True)
class TaskSpec:
    task_type: TaskType
    target_index: int = 0
    target_name: str = "target"
    target_labels: tuple[str, ...] = ()
    primary_metric: str | None = None
    positive_label: str | int | float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_labels", tuple(str(item) for item in self.target_labels))
        if self.task_type not in {"regression", "classification"}:
            raise ValueError("task_type must be regression or classification")
        if self.target_index < 0:
            raise ValueError("target_index cannot be negative")
        allowed = (
            {"r2", "neg_rmse", "neg_mae"}
            if self.task_type == "regression"
            else {"balanced_accuracy", "f1_macro", "accuracy", "roc_auc"}
        )
        if self.primary_metric is not None and self.primary_metric not in allowed:
            raise ValueError(f"primary_metric must be one of {sorted(allowed)}")

    @property
    def resolved_primary_metric(self) -> str:
        return self.primary_metric or (
            "r2" if self.task_type == "regression" else "balanced_accuracy"
        )

    def target(self, dataset: SpectralDataset) -> np.ndarray:
        if dataset.y.ndim == 1:
            if self.target_index != 0:
                raise ValueError("target_index is out of range")
            target = dataset.y
        else:
            if self.target_index >= dataset.y.shape[1]:
                raise ValueError("target_index is out of range")
            target = dataset.y[:, self.target_index]
        if self.task_type == "regression":
            try:
                result = target.astype(np.float64)
            except (TypeError, ValueError) as error:
                raise ValueError("regression target must be numeric") from error
            if np.unique(result).size < 2:
                raise ValueError("regression target must vary")
            return result
        result = np.asarray(target)
        if np.unique(result).size < 2:
            raise ValueError("classification target requires at least two classes")
        return result

    def validate(self, dataset: SpectralDataset) -> None:
        self.target(dataset)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_type": self.task_type,
            "target_index": self.target_index,
            "target_name": self.target_name,
            "target_labels": list(self.target_labels),
            "primary_metric": self.resolved_primary_metric,
            "positive_label": self.positive_label,
        }


def infer_task(dataset: SpectralDataset, *, target_index: int = 0) -> TaskSpec:
    """Conservative inference; callers should persist the returned explicit spec."""

    target = dataset.y if dataset.y.ndim == 1 else dataset.y[:, target_index]
    if not np.issubdtype(target.dtype, np.number):
        return TaskSpec("classification", target_index=target_index)
    unique = np.unique(target)
    integer_like = np.allclose(target.astype(float), np.round(target.astype(float)))
    if integer_like and unique.size <= max(20, int(np.sqrt(target.size))):
        return TaskSpec("classification", target_index=target_index)
    return TaskSpec("regression", target_index=target_index)
