"""Independent, validation-safe compact spectral channel discovery methods."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import numpy as np
from sklearn.cross_decomposition import PLSRegression
from sklearn.ensemble import ExtraTreesClassifier, ExtraTreesRegressor
from sklearn.feature_selection import RFE, mutual_info_classif, mutual_info_regression
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import Matern, WhiteKernel
from sklearn.inspection import permutation_importance
from sklearn.linear_model import ElasticNet, LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler

from .datasets import SpectralDataset, load_dataset
from .modeling import ComputeBudget, TaskType, train_model
from .sensor import transform_with_channels
from .splits import DataSplit, make_split
from .tasks import TaskSpec

ChannelMethod = Literal[
    "sequential_forward",
    "sequential_backward",
    "mutual_information",
    "sparse_linear",
    "pls_vip",
    "permutation_importance",
    "recursive_feature_elimination",
    "random_search",
    "bayesian_gaussian",
    "differentiable_gaussian",
]

CHANNEL_METHODS: dict[str, dict[str, Any]] = {
    "nsga2_gaussian": {"family": "evolutionary", "implementation": "evolens_engine.evolution"},
    "sequential_forward": {"family": "greedy", "implementation": "validation-safe"},
    "sequential_backward": {"family": "greedy", "implementation": "validation-safe"},
    "mutual_information": {"family": "filter", "implementation": "training-only rank"},
    "sparse_linear": {"family": "embedded", "implementation": "training-only rank"},
    "pls_vip": {"family": "latent-variable", "implementation": "training-only rank"},
    "permutation_importance": {"family": "importance", "implementation": "validation rank"},
    "recursive_feature_elimination": {"family": "wrapper", "implementation": "training-only rank"},
    "random_search": {"family": "stochastic baseline", "implementation": "seeded validation"},
    "bayesian_gaussian": {
        "family": "surrogate optimization",
        "implementation": "seeded validation",
    },
    "differentiable_gaussian": {
        "family": "gradient",
        "implementation": "PyTorch constrained layer",
    },
}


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


def _model(task_type: TaskType, seed: int) -> Any:
    if task_type == "classification":
        return Pipeline(
            [
                ("scale", StandardScaler()),
                (
                    "model",
                    LogisticRegression(max_iter=1_500, class_weight="balanced", random_state=seed),
                ),
            ]
        )
    from sklearn.linear_model import Ridge

    return Pipeline([("scale", StandardScaler()), ("model", Ridge(alpha=1.0))])


def _score(
    dataset: SpectralDataset,
    split: DataSplit,
    indices: np.ndarray,
    task_type: TaskType,
    seed: int,
) -> float:
    from sklearn.metrics import balanced_accuracy_score, r2_score

    selected = np.unique(np.asarray(indices, dtype=int))
    estimator = _model(task_type, seed)
    target = np.asarray(dataset.y).reshape(-1)
    estimator.fit(dataset.X[split.train][:, selected], target[split.train])
    prediction = estimator.predict(dataset.X[split.validation][:, selected])
    return float(
        balanced_accuracy_score(target[split.validation], prediction)
        if task_type == "classification"
        else r2_score(target[split.validation], prediction)
    )


def _exact_response_score(
    dataset: SpectralDataset,
    split: DataSplit,
    channels: list[dict[str, float]],
    task_type: TaskType,
    seed: int,
) -> float:
    compact, _, _ = transform_with_channels(dataset.X, dataset.wavelengths, channels, seed=seed)
    compact_dataset = replace(
        dataset,
        X=compact,
        wavelengths=np.asarray([item["center"] for item in channels], dtype=float),
        cube=None,
    )
    return _score(
        compact_dataset,
        split,
        np.arange(compact.shape[1], dtype=int),
        task_type,
        seed,
    )


def _top_unique(scores: np.ndarray, k: int) -> np.ndarray:
    return np.sort(np.argsort(-np.asarray(scores, dtype=float))[:k])


def _sequential_forward(
    dataset: SpectralDataset, split: DataSplit, task_type: TaskType, k: int, seed: int
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    available = set(range(dataset.n_bands))
    selected: list[int] = []
    trace = []
    for step in range(k):
        candidates = []
        for index in sorted(available):
            score = _score(dataset, split, np.asarray([*selected, index]), task_type, seed)
            candidates.append((score, index))
        score, chosen = max(candidates, key=lambda item: (item[0], -item[1]))
        selected.append(chosen)
        available.remove(chosen)
        trace.append({"step": step + 1, "band": chosen, "validation_score": score})
    return np.sort(selected), trace


def _sequential_backward(
    dataset: SpectralDataset, split: DataSplit, task_type: TaskType, k: int, seed: int
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    # Bound compute for very dense spectra with a training-only mutual-information prescreen.
    target = np.asarray(dataset.y).reshape(-1)
    initial_count = min(dataset.n_bands, max(k + 8, 24))
    rank = (
        mutual_info_classif(dataset.X[split.train], target[split.train], random_state=seed)
        if task_type == "classification"
        else mutual_info_regression(dataset.X[split.train], target[split.train], random_state=seed)
    )
    selected = list(_top_unique(rank, initial_count))
    trace = []
    while len(selected) > k:
        candidates = []
        for removed in selected:
            proposed = np.asarray([item for item in selected if item != removed])
            candidates.append((_score(dataset, split, proposed, task_type, seed), removed))
        score, removed = max(candidates, key=lambda item: (item[0], item[1]))
        selected.remove(removed)
        trace.append(
            {"remaining": len(selected), "removed_band": removed, "validation_score": score}
        )
    return np.sort(selected), trace


def _pls_vip(X: np.ndarray, y: np.ndarray, components: int) -> np.ndarray:
    model = PLSRegression(n_components=max(1, min(components, X.shape[1] - 1)))
    model.fit(X, y)
    scores = model.x_scores_
    weights = model.x_weights_
    loadings = model.y_loadings_
    explained = np.sum(scores**2, axis=0) * np.sum(loadings**2, axis=0)
    total = max(float(np.sum(explained)), np.finfo(float).eps)
    return np.sqrt(X.shape[1] * np.sum((weights**2) * explained[None, :], axis=1) / total)


def _ranked(
    method: str,
    dataset: SpectralDataset,
    split: DataSplit,
    task_type: TaskType,
    k: int,
    seed: int,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    X = dataset.X[split.train]
    y = np.asarray(dataset.y).reshape(-1)[split.train]
    if method == "mutual_information":
        scores = (
            mutual_info_classif(X, y, random_state=seed)
            if task_type == "classification"
            else mutual_info_regression(X, y, random_state=seed)
        )
    elif method == "sparse_linear":
        if task_type == "classification":
            model: Any = LogisticRegression(
                l1_ratio=1.0, solver="saga", C=0.2, max_iter=3_000, random_state=seed
            )
            model.fit(StandardScaler().fit_transform(X), y)
            scores = np.max(np.abs(model.coef_), axis=0)
        else:
            model = ElasticNet(alpha=0.01, l1_ratio=0.8, max_iter=3_000, random_state=seed)
            model.fit(StandardScaler().fit_transform(X), y)
            scores = np.abs(model.coef_)
    elif method == "pls_vip":
        target = LabelEncoder().fit_transform(y) if task_type == "classification" else y
        scores = _pls_vip(X, np.asarray(target), components=min(10, k + 2))
    elif method == "permutation_importance":
        estimator = (
            ExtraTreesClassifier(n_estimators=100, random_state=seed, n_jobs=1)
            if task_type == "classification"
            else ExtraTreesRegressor(n_estimators=100, random_state=seed, n_jobs=1)
        )
        estimator.fit(X, y)
        target_validation = np.asarray(dataset.y).reshape(-1)[split.validation]
        measured = permutation_importance(
            estimator,
            dataset.X[split.validation],
            target_validation,
            n_repeats=3,
            random_state=seed,
            n_jobs=1,
        )
        scores = measured.importances_mean
    elif method == "recursive_feature_elimination":
        estimator = (
            LogisticRegression(max_iter=1_500, random_state=seed)
            if task_type == "classification"
            else __import__("sklearn.linear_model", fromlist=["Ridge"]).Ridge(alpha=1.0)
        )
        selector = RFE(estimator, n_features_to_select=k, step=max(1, dataset.n_bands // 20))
        selector.fit(StandardScaler().fit_transform(X), y)
        scores = -selector.ranking_.astype(float)
    else:
        raise ValueError(f"unsupported rank method: {method}")
    selected = _top_unique(scores, k)
    trace = [
        {"band": int(index), "importance": float(scores[index])}
        for index in np.argsort(-scores)[: min(20, scores.size)]
    ]
    return selected, trace


def _random_search(
    dataset: SpectralDataset,
    split: DataSplit,
    task_type: TaskType,
    k: int,
    seed: int,
    trials: int,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    rng = np.random.default_rng(seed)
    trace = []
    best: tuple[float, np.ndarray] | None = None
    for trial in range(trials):
        indices = np.sort(rng.choice(dataset.n_bands, k, replace=False))
        score = _score(dataset, split, indices, task_type, seed)
        trace.append({"trial": trial + 1, "bands": indices.tolist(), "validation_score": score})
        if best is None or score > best[0]:
            best = (score, indices)
    assert best is not None
    return best[1], trace


def _bayesian_search(
    dataset: SpectralDataset,
    split: DataSplit,
    task_type: TaskType,
    k: int,
    seed: int,
    trials: int,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    rng = np.random.default_rng(seed)
    pool = np.asarray(
        [np.sort(rng.choice(dataset.n_bands, k, replace=False)) for _ in range(max(64, trials * 8))]
    )
    pool = np.unique(pool, axis=0)
    initial = min(5, trials, pool.shape[0])
    observed_X = [
        pool[index].astype(float) / max(dataset.n_bands - 1, 1) for index in range(initial)
    ]
    observed_y = [_score(dataset, split, pool[index], task_type, seed) for index in range(initial)]
    used = set(range(initial))
    trace = [
        {"trial": index + 1, "bands": pool[index].tolist(), "validation_score": observed_y[index]}
        for index in range(initial)
    ]
    while len(trace) < trials and len(used) < pool.shape[0]:
        process = GaussianProcessRegressor(
            kernel=Matern(nu=1.5) + WhiteKernel(noise_level=1e-4),
            normalize_y=True,
            random_state=seed,
        )
        process.fit(np.asarray(observed_X), np.asarray(observed_y))
        candidates = [index for index in range(pool.shape[0]) if index not in used]
        mean, deviation = process.predict(
            pool[candidates].astype(float) / max(dataset.n_bands - 1, 1), return_std=True
        )
        chosen = candidates[int(np.argmax(mean + 1.25 * deviation))]
        used.add(chosen)
        score = _score(dataset, split, pool[chosen], task_type, seed)
        observed_X.append(pool[chosen].astype(float) / max(dataset.n_bands - 1, 1))
        observed_y.append(score)
        trace.append(
            {"trial": len(trace) + 1, "bands": pool[chosen].tolist(), "validation_score": score}
        )
    best = int(np.argmax(observed_y))
    return np.asarray(
        np.rint(np.asarray(observed_X[best]) * max(dataset.n_bands - 1, 1)), dtype=int
    ), trace


def _channels(dataset: SpectralDataset, indices: np.ndarray) -> list[dict[str, float]]:
    wavelengths = dataset.wavelengths
    median_spacing = float(np.median(np.diff(wavelengths)))
    return [
        {
            "center": float(wavelengths[index]),
            "fwhm": max(median_spacing * 2.0, 1e-6),
            "exposure": 1.0,
            "source_band_index": int(index),
        }
        for index in np.sort(indices)
    ]


def run_channel_discovery(
    dataset_path: str | Path,
    method: ChannelMethod,
    task_type: TaskType,
    *,
    channels: int = 4,
    seed: int = 42,
    trials: int = 12,
    budget: ComputeBudget | None = None,
) -> dict[str, Any]:
    dataset = load_dataset(dataset_path)
    if not 1 <= channels < dataset.n_bands:
        raise ValueError("channel count must be positive and smaller than the source band count")
    task = _task(dataset, task_type)
    split = make_split(dataset, seed=seed, strategy="auto", task=task)
    if method == "differentiable_gaussian":
        trained = train_model(
            dataset_path,
            "differentiable_gaussian",
            task_type,
            seed=seed,
            budget=budget or ComputeBudget(epochs=12, patience=3),
            split=split,
            differentiable_channels=channels,
            open_test=False,
        )
        response_channels = trained["sensor_channels"]
        exact_validation = _exact_response_score(dataset, split, response_channels, task_type, seed)
        return {
            "method": method,
            "channels": response_channels,
            "validation_score": exact_validation,
            "search_proxy_validation_score": trained["validation_primary"],
            "validation_metrics": trained["validation_metrics"],
            "test_metrics": None,
            "selection_split": "validation",
            "split": split.to_dict(),
            "training_history": trained["history"],
            "seed": seed,
        }
    if method == "sequential_forward":
        selected, trace = _sequential_forward(dataset, split, task_type, channels, seed)
    elif method == "sequential_backward":
        selected, trace = _sequential_backward(dataset, split, task_type, channels, seed)
    elif method in {
        "mutual_information",
        "sparse_linear",
        "pls_vip",
        "permutation_importance",
        "recursive_feature_elimination",
    }:
        selected, trace = _ranked(method, dataset, split, task_type, channels, seed)
    elif method == "random_search":
        selected, trace = _random_search(dataset, split, task_type, channels, seed, trials)
    elif method == "bayesian_gaussian":
        selected, trace = _bayesian_search(dataset, split, task_type, channels, seed, trials)
    else:
        raise ValueError(f"unsupported channel discovery method: {method}")
    search_proxy_validation = _score(dataset, split, selected, task_type, seed)
    response_channels = _channels(dataset, selected)
    validation = _exact_response_score(dataset, split, response_channels, task_type, seed)
    return {
        "method": method,
        "selected_band_indices": selected.tolist(),
        "channels": response_channels,
        "validation_score": validation,
        "search_proxy_validation_score": search_proxy_validation,
        "test_metrics": None,
        "selection_split": "validation",
        "split": split.to_dict(),
        "trace": trace,
        "seed": seed,
    }


def channel_method_manifest() -> list[dict[str, Any]]:
    return [{"id": name, **details} for name, details in CHANNEL_METHODS.items()]
