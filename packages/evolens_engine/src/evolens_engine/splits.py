"""Deterministic train/validation/test isolation."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from .datasets import SpectralDataset
from .tasks import TaskSpec

SplitStrategy = Literal[
    "auto",
    "random",
    "group",
    "group_stratified",
    "scene_held_out",
    "metadata_prescribed",
    "spatial_block",
]


@dataclass(frozen=True, slots=True)
class DataSplit:
    train: np.ndarray
    validation: np.ndarray
    test: np.ndarray
    seed: int
    group_aware: bool
    strategy: str = "auto"

    def validate(self, dataset: SpectralDataset) -> None:
        parts = (self.train, self.validation, self.test)
        if any(part.ndim != 1 or part.size == 0 for part in parts):
            raise ValueError("every split partition must be a non-empty index vector")
        joined = np.concatenate(parts)
        if np.unique(joined).size != joined.size:
            raise ValueError("split partitions overlap")
        if np.any(joined < 0) or np.any(joined >= dataset.n_samples):
            raise ValueError("split contains an out-of-range index")
        if joined.size != dataset.n_samples:
            raise ValueError("split does not assign every sample")
        if self.group_aware and self.strategy != "spatial_block":
            if dataset.groups is None:
                raise ValueError("group-aware split requires dataset groups")
            group_sets = [set(dataset.groups[part].tolist()) for part in parts]
            if any(
                group_sets[left] & group_sets[right] for left in range(3) for right in range(left)
            ):
                raise ValueError("group leakage detected across split partitions")

    def to_dict(self) -> dict[str, Any]:
        return {
            "train": self.train.tolist(),
            "validation": self.validation.tolist(),
            "test": self.test.tolist(),
            "seed": self.seed,
            "group_aware": self.group_aware,
            "strategy": self.strategy,
            "selection_context_id": self.selection_context_id,
        }

    @property
    def selection_context_id(self) -> str:
        """Cache identity deliberately omitting held-out test membership."""

        digest = hashlib.sha256()
        digest.update(np.ascontiguousarray(self.train).view(np.uint8).tobytes())
        digest.update(np.ascontiguousarray(self.validation).view(np.uint8).tobytes())
        digest.update(str(self.seed).encode())
        digest.update(self.strategy.encode())
        return digest.hexdigest()


def _partition_groups(
    groups: np.ndarray,
    *,
    rng: np.random.Generator,
    validation_fraction: float,
    test_fraction: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    unique_groups = np.unique(groups)
    if unique_groups.size < 5:
        raise ValueError("at least five groups are needed for a three-way group split")
    shuffled = unique_groups[rng.permutation(unique_groups.size)]
    n_test = max(1, int(round(unique_groups.size * test_fraction)))
    n_validation = max(1, int(round(unique_groups.size * validation_fraction)))
    if n_test + n_validation >= unique_groups.size:
        n_validation = max(1, unique_groups.size - n_test - 1)
    test_groups = shuffled[:n_test]
    validation_groups = shuffled[n_test : n_test + n_validation]
    train_groups = shuffled[n_test + n_validation :]
    return train_groups, validation_groups, test_groups


def _stratified_group_partition(
    groups: np.ndarray,
    target: np.ndarray,
    *,
    rng: np.random.Generator,
    validation_fraction: float,
    test_fraction: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Greedily balance class histograms while keeping groups intact."""

    unique_groups = np.unique(groups)
    classes, encoded = np.unique(target, return_inverse=True)
    if unique_groups.size < 5:
        raise ValueError("at least five groups are needed for group-stratified splitting")
    if classes.size < 2:
        raise ValueError("stratification requires at least two classes")
    histograms = np.zeros((unique_groups.size, classes.size), dtype=float)
    sizes = np.zeros(unique_groups.size, dtype=float)
    for index, group in enumerate(unique_groups):
        mask = groups == group
        histograms[index] = np.bincount(encoded[mask], minlength=classes.size)
        sizes[index] = np.sum(mask)
    proportions = np.asarray(
        [1 - validation_fraction - test_fraction, validation_fraction, test_fraction]
    )
    desired_hist = proportions[:, None] * histograms.sum(axis=0)
    desired_size = proportions * sizes.sum()
    assignment = np.full(unique_groups.size, -1, dtype=int)
    order_noise = rng.random(unique_groups.size) * 1e-9
    order = np.argsort(-(histograms.max(axis=1) / np.maximum(sizes, 1) + order_noise))
    current_hist = np.zeros_like(desired_hist)
    current_size = np.zeros(3)
    for group_index in order:
        scores = []
        for partition in range(3):
            next_hist = current_hist.copy()
            next_size = current_size.copy()
            next_hist[partition] += histograms[group_index]
            next_size[partition] += sizes[group_index]
            class_error = np.mean(((next_hist - desired_hist) / np.maximum(desired_hist, 1)) ** 2)
            size_error = np.mean(((next_size - desired_size) / np.maximum(desired_size, 1)) ** 2)
            scores.append(class_error + 0.35 * size_error)
        chosen = int(np.argmin(np.asarray(scores) + rng.random(3) * 1e-12))
        assignment[group_index] = chosen
        current_hist[chosen] += histograms[group_index]
        current_size[chosen] += sizes[group_index]
    if np.unique(assignment).size < 3:
        return _partition_groups(
            groups,
            rng=rng,
            validation_fraction=validation_fraction,
            test_fraction=test_fraction,
        )
    return (
        unique_groups[assignment == 0],
        unique_groups[assignment == 1],
        unique_groups[assignment == 2],
    )


def _regression_quantile_strata(target: np.ndarray, group_count: int) -> np.ndarray:
    """Create deterministic outcome strata used only to construct a data split.

    These global, training-independent bins do not use predictions, fitted models,
    candidate features, or optimization outcomes. Duplicate quantile boundaries are
    collapsed so discrete or tied regression targets remain valid.
    """

    numeric = np.asarray(target, dtype=np.float64)
    if numeric.ndim != 1 or not np.all(np.isfinite(numeric)):
        raise ValueError("regression stratification requires one finite target vector")
    bin_count = min(10, max(2, int(round(np.sqrt(group_count)))))
    boundaries = np.unique(np.quantile(numeric, np.linspace(0.0, 1.0, bin_count + 1))[1:-1])
    if boundaries.size == 0:
        raise ValueError("regression target has insufficient variation for quantile strata")
    return np.searchsorted(boundaries, numeric, side="right")


def make_split(
    dataset: SpectralDataset,
    *,
    seed: int = 42,
    validation_fraction: float = 0.2,
    test_fraction: float = 0.2,
    strategy: SplitStrategy = "auto",
    task: TaskSpec | None = None,
    held_out_test_groups: Sequence[Any] | None = None,
    spatial_block_shape: tuple[int, int] = (8, 8),
) -> DataSplit:
    """Create one persisted split; test indices are never consumed by evolution."""

    if not 0.05 <= validation_fraction <= 0.4 or not 0.05 <= test_fraction <= 0.4:
        raise ValueError("validation and test fractions must each be between 0.05 and 0.4")
    if validation_fraction + test_fraction > 0.6:
        raise ValueError("at least 40% of samples must remain for training")
    rng = np.random.default_rng(seed)
    resolved = strategy
    if resolved == "auto":
        if dataset.groups is not None and dataset.metadata.get("scene_splits"):
            resolved = "metadata_prescribed"
        else:
            resolved = "group" if dataset.groups is not None else "random"
    split_groups = dataset.groups
    if resolved == "spatial_block":
        if dataset.spatial_shape is None or np.prod(dataset.spatial_shape) != dataset.n_samples:
            raise ValueError("spatial_block requires samples laid out by spatial_shape")
        block_h, block_w = spatial_block_shape
        if block_h <= 0 or block_w <= 0:
            raise ValueError("spatial block dimensions must be positive")
        rows, columns = np.indices(dataset.spatial_shape)
        split_groups = (
            (rows // block_h) * (int(np.ceil(dataset.spatial_shape[1] / block_w)))
            + columns // block_w
        ).ravel()
    if resolved == "metadata_prescribed":
        if dataset.groups is None:
            raise ValueError("metadata_prescribed requires dataset groups")
        prescribed = dataset.metadata.get("scene_splits")
        if not isinstance(prescribed, dict) or not prescribed:
            raise ValueError("dataset metadata has no scene_splits mapping")
        allowed_partitions = {"train", "validation", "test"}
        if set(prescribed.values()) != allowed_partitions:
            raise ValueError("scene_splits must contain train, validation, and test assignments")
        group_strings = dataset.groups.astype("U")
        mapping_keys = set(str(key) for key in prescribed)
        observed = set(group_strings.tolist())
        if observed != mapping_keys:
            raise ValueError("scene_splits must assign every observed group exactly once")
        prescribed_train = [str(key) for key, value in prescribed.items() if value == "train"]
        prescribed_validation = [
            str(key) for key, value in prescribed.items() if value == "validation"
        ]
        prescribed_test = [str(key) for key, value in prescribed.items() if value == "test"]
        train = np.flatnonzero(np.isin(group_strings, prescribed_train))
        validation = np.flatnonzero(np.isin(group_strings, prescribed_validation))
        test = np.flatnonzero(np.isin(group_strings, prescribed_test))
        group_aware = True
    elif resolved == "scene_held_out":
        if dataset.groups is None or not held_out_test_groups:
            raise ValueError("scene_held_out requires groups and explicit held_out_test_groups")
        test_group_values = np.asarray(list(held_out_test_groups))
        if not np.all(np.isin(test_group_values, np.unique(dataset.groups))):
            raise ValueError("an explicitly held-out scene is absent from the dataset")
        remaining_mask = ~np.isin(dataset.groups, test_group_values)
        remaining_groups = dataset.groups[remaining_mask]
        unique_remaining = np.unique(remaining_groups)
        if unique_remaining.size < 2:
            raise ValueError("at least two non-test scenes are needed")
        n_validation = max(
            1, int(round(unique_remaining.size * validation_fraction / (1 - test_fraction)))
        )
        validation_groups = unique_remaining[rng.permutation(unique_remaining.size)[:n_validation]]
        test = np.flatnonzero(~remaining_mask)
        validation = np.flatnonzero(remaining_mask & np.isin(dataset.groups, validation_groups))
        train = np.flatnonzero(remaining_mask & ~np.isin(dataset.groups, validation_groups))
        group_aware = True
    elif resolved in {"group", "group_stratified", "spatial_block"}:
        if split_groups is None:
            raise ValueError(f"{resolved} strategy requires group information")
        if resolved == "group_stratified":
            if task is None:
                raise ValueError("group_stratified requires a TaskSpec")
            stratification_target = task.target(dataset)
            if task.task_type == "regression":
                stratification_target = _regression_quantile_strata(
                    stratification_target, np.unique(split_groups).size
                )
            group_partitions = _stratified_group_partition(
                split_groups,
                stratification_target,
                rng=rng,
                validation_fraction=validation_fraction,
                test_fraction=test_fraction,
            )
        else:
            group_partitions = _partition_groups(
                split_groups,
                rng=rng,
                validation_fraction=validation_fraction,
                test_fraction=test_fraction,
            )
        train_groups, validation_groups, test_groups = group_partitions
        train = np.flatnonzero(np.isin(split_groups, train_groups))
        validation = np.flatnonzero(np.isin(split_groups, validation_groups))
        test = np.flatnonzero(np.isin(split_groups, test_groups))
        group_aware = True
    else:
        if resolved != "random":
            raise ValueError(f"unknown split strategy: {resolved}")
        order = rng.permutation(dataset.n_samples)
        n_test = max(1, int(round(dataset.n_samples * test_fraction)))
        n_validation = max(1, int(round(dataset.n_samples * validation_fraction)))
        test = np.sort(order[:n_test])
        validation = np.sort(order[n_test : n_test + n_validation])
        train = np.sort(order[n_test + n_validation :])
        group_aware = False
    split = DataSplit(
        train=np.sort(train),
        validation=np.sort(validation),
        test=np.sort(test),
        seed=seed,
        group_aware=group_aware,
        strategy=resolved,
    )
    if resolved == "spatial_block":
        # Generated block labels are not stored, but sample indices remain disjoint.
        if (
            np.unique(np.concatenate([split.train, split.validation, split.test])).size
            != dataset.n_samples
        ):
            raise ValueError("spatial block split is incomplete")
    else:
        split.validate(dataset)
    return split
