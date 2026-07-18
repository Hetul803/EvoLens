"""Leakage-safe estimator fitting, candidate evaluation, and cache contexts."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from threading import Lock
from typing import Any

import numpy as np
from sklearn.base import BaseEstimator
from sklearn.ensemble import ExtraTreesClassifier, ExtraTreesRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .constraints import ConstraintConfig, manufacturability_penalty
from .datasets import SpectralDataset
from .genome import Genome
from .metrics import measured_metrics, primary_score
from .sensor import integrate_spectra, mean_pairwise_overlap
from .splits import DataSplit
from .tasks import TaskSpec


@dataclass(frozen=True, slots=True)
class EvaluationConfig:
    estimator: str = "ridge"
    noise_level: float = 0.02
    seed: int = 42
    extra_trees_estimators: int = 160
    ridge_alpha: float = 1.0

    def __post_init__(self) -> None:
        if self.estimator not in {"ridge", "extra_trees"}:
            raise ValueError("estimator must be ridge or extra_trees")
        if self.noise_level < 0:
            raise ValueError("noise_level cannot be negative")
        if self.extra_trees_estimators < 10:
            raise ValueError("extra_trees_estimators must be at least 10")
        if self.ridge_alpha <= 0:
            raise ValueError("ridge_alpha must be positive")

    def to_dict(self) -> dict[str, Any]:
        return {
            "estimator": self.estimator,
            "noise_level": self.noise_level,
            "seed": self.seed,
            "extra_trees_estimators": self.extra_trees_estimators,
            "ridge_alpha": self.ridge_alpha,
        }


@dataclass(slots=True)
class FittedEvaluation:
    model: BaseEstimator
    metrics: dict[str, float]
    predictions: np.ndarray
    probabilities: np.ndarray | None
    primary_score: float


@dataclass(frozen=True, slots=True)
class CandidateEvaluation:
    genome: Genome
    validation_metrics: dict[str, float]
    primary_score: float
    robustness_score: float
    overlap: float
    manufacturability_penalty: float
    cache_key: str
    cache_hit: bool = False
    test_metrics: dict[str, float] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "genome": self.genome.to_dict(),
            "genome_hash": self.genome.stable_hash,
            "validation_metrics": self.validation_metrics,
            "primary_score": self.primary_score,
            "robustness_score": self.robustness_score,
            "overlap": self.overlap,
            "manufacturability_penalty": self.manufacturability_penalty,
            "cache_key": self.cache_key,
            "cache_hit": self.cache_hit,
            "test_metrics": self.test_metrics,
        }


class EvaluationCache:
    """Thread-safe in-memory cache containing selection results only."""

    def __init__(self) -> None:
        self._values: dict[str, CandidateEvaluation] = {}
        self._lock = Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> CandidateEvaluation | None:
        with self._lock:
            value = self._values.get(key)
            if value is not None:
                self.hits += 1
            return value

    def put(self, key: str, value: CandidateEvaluation) -> None:
        if value.test_metrics is not None:
            raise ValueError("held-out test results must never enter the selection cache")
        with self._lock:
            self._values[key] = value
            self.misses += 1

    def __len__(self) -> int:
        return len(self._values)


def build_estimator(
    task: TaskSpec, config: EvaluationConfig, *, seed: int | None = None
) -> BaseEstimator:
    resolved_seed = config.seed if seed is None else seed
    if config.estimator == "ridge":
        if task.task_type == "regression":
            estimator: BaseEstimator = Ridge(alpha=config.ridge_alpha)
        else:
            estimator = LogisticRegression(
                C=1.0 / config.ridge_alpha,
                max_iter=1000,
                random_state=resolved_seed,
            )
        return Pipeline([("scale", StandardScaler()), ("estimator", estimator)])
    if task.task_type == "regression":
        return ExtraTreesRegressor(
            n_estimators=config.extra_trees_estimators,
            random_state=resolved_seed,
            n_jobs=1,
            min_samples_leaf=2,
        )
    return ExtraTreesClassifier(
        n_estimators=config.extra_trees_estimators,
        random_state=resolved_seed,
        n_jobs=1,
        min_samples_leaf=2,
        class_weight="balanced",
    )


def fit_and_measure(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_evaluate: np.ndarray,
    y_evaluate: np.ndarray,
    task: TaskSpec,
    config: EvaluationConfig,
    *,
    seed: int | None = None,
) -> FittedEvaluation:
    """Fit all preprocessing on training data only, then measure one partition."""

    model = build_estimator(task, config, seed=seed)
    model.fit(X_train, y_train)
    predictions = np.asarray(model.predict(X_evaluate))
    probabilities: np.ndarray | None = None
    classes: np.ndarray | None = None
    if task.task_type == "classification" and hasattr(model, "predict_proba"):
        probabilities = np.asarray(model.predict_proba(X_evaluate))
        classes = np.asarray(model.classes_)
    target_scale = float(np.std(y_train.astype(float))) if task.task_type == "regression" else 1.0
    metrics = measured_metrics(
        task,
        y_evaluate,
        predictions,
        training_target_scale=target_scale,
        probabilities=probabilities,
        classes=classes,
    )
    return FittedEvaluation(
        model=model,
        metrics=metrics,
        predictions=predictions,
        probabilities=probabilities,
        primary_score=primary_score(task, metrics),
    )


def selection_cache_key(
    dataset: SpectralDataset,
    split: DataSplit,
    task: TaskSpec,
    genome: Genome,
    config: EvaluationConfig,
) -> str:
    """Stable context excludes test indices and test-derived statistics."""

    selection_digest = hashlib.sha256()
    selection_indices = np.concatenate([split.train, split.validation])
    target = task.target(dataset)
    for array in (
        dataset.X[selection_indices],
        dataset.wavelengths,
        target[selection_indices],
    ):
        contiguous = np.ascontiguousarray(array)
        selection_digest.update(str(contiguous.shape).encode())
        selection_digest.update(str(contiguous.dtype).encode())
        selection_digest.update(contiguous.view(np.uint8).tobytes())
    payload = {
        "selection_data_id": selection_digest.hexdigest(),
        "selection_split": split.selection_context_id,
        "task": task.to_dict(),
        "genome_hash": genome.stable_hash,
        "evaluation": config.to_dict(),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def evaluate_candidate(
    dataset: SpectralDataset,
    split: DataSplit,
    task: TaskSpec,
    genome: Genome,
    constraints: ConstraintConfig,
    config: EvaluationConfig,
    *,
    cache: EvaluationCache | None = None,
) -> CandidateEvaluation:
    """Evaluate train→validation only. This function has no test-evaluation option."""

    key = selection_cache_key(dataset, split, task, genome, config)
    if cache is not None:
        cached = cache.get(key)
        if cached is not None:
            return replace(cached, cache_hit=True)
    target = task.target(dataset)
    features = integrate_spectra(dataset.X, dataset.wavelengths, genome)
    measured = fit_and_measure(
        features[split.train],
        target[split.train],
        features[split.validation],
        target[split.validation],
        task,
        config,
    )
    rng_seed = int(genome.stable_hash[:8], 16) ^ config.seed
    rng = np.random.default_rng(rng_seed)
    feature_scale = np.std(features[split.train], axis=0)
    noisy_validation = features[split.validation] + rng.normal(
        0.0,
        config.noise_level * np.maximum(feature_scale, np.finfo(float).eps),
        size=features[split.validation].shape,
    )
    noisy_predictions = np.asarray(measured.model.predict(noisy_validation))
    noisy_probabilities = None
    classes = None
    if task.task_type == "classification" and hasattr(measured.model, "predict_proba"):
        noisy_probabilities = np.asarray(measured.model.predict_proba(noisy_validation))
        classes = np.asarray(measured.model.classes_)
    noisy_metrics = measured_metrics(
        task,
        target[split.validation],
        noisy_predictions,
        training_target_scale=float(np.std(target[split.train].astype(float)))
        if task.task_type == "regression"
        else 1.0,
        probabilities=noisy_probabilities,
        classes=classes,
    )
    result = CandidateEvaluation(
        genome=genome.canonical(),
        validation_metrics=measured.metrics,
        primary_score=measured.primary_score,
        robustness_score=primary_score(task, noisy_metrics),
        overlap=mean_pairwise_overlap(dataset.wavelengths, genome),
        manufacturability_penalty=manufacturability_penalty(genome, constraints),
        cache_key=key,
    )
    if cache is not None:
        cache.put(key, result)
    return result


def finalize_candidate(
    dataset: SpectralDataset,
    split: DataSplit,
    task: TaskSpec,
    candidate: CandidateEvaluation,
    config: EvaluationConfig,
) -> tuple[CandidateEvaluation, FittedEvaluation]:
    """After selection, fit train+validation and open the held-out test partition once."""

    target = task.target(dataset)
    features = integrate_spectra(dataset.X, dataset.wavelengths, candidate.genome)
    development = np.concatenate([split.train, split.validation])
    measured = fit_and_measure(
        features[development],
        target[development],
        features[split.test],
        target[split.test],
        task,
        config,
    )
    finalized = CandidateEvaluation(
        genome=candidate.genome,
        validation_metrics=candidate.validation_metrics,
        primary_score=candidate.primary_score,
        robustness_score=candidate.robustness_score,
        overlap=candidate.overlap,
        manufacturability_penalty=candidate.manufacturability_penalty,
        cache_key=candidate.cache_key,
        cache_hit=candidate.cache_hit,
        test_metrics=measured.metrics,
    )
    return finalized, measured
