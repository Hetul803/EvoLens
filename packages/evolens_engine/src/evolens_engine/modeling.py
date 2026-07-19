"""Auditable classical and neural model registry for spectral learning."""

from __future__ import annotations

import io
import json
import random
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal, cast

import joblib
import numpy as np
import psutil
import torch
from scipy.signal import savgol_filter
from sklearn.base import BaseEstimator
from sklearn.calibration import CalibratedClassifierCV
from sklearn.cross_decomposition import PLSRegression
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (
    ExtraTreesClassifier,
    ExtraTreesRegressor,
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.linear_model import ElasticNet, LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, LabelEncoder, StandardScaler
from sklearn.svm import SVC, SVR, LinearSVC

from .datasets import SpectralDataset, load_dataset
from .sensor import channel_transform_manifest, numeric_checksum, transform_with_channels
from .splits import DataSplit, make_split
from .tasks import TaskSpec

TaskType = Literal["classification", "regression"]
NeuralName = Literal["mlp", "cnn1d", "cnn2d_patch", "cnn3d_cube"]

MODEL_REGISTRY: dict[str, dict[str, Any]] = {
    "majority": {"task": "classification", "family": "baseline", "calibrated": False},
    "mean": {"task": "regression", "family": "baseline", "calibrated": False},
    "median": {"task": "regression", "family": "baseline", "calibrated": False},
    "ridge": {"task": "regression", "family": "linear", "calibrated": False},
    "elastic_net": {"task": "regression", "family": "linear", "calibrated": False},
    "pls": {"task": "regression", "family": "latent-variable", "calibrated": False},
    "svr": {"task": "regression", "family": "kernel", "calibrated": False},
    "random_forest_regressor": {"task": "regression", "family": "tree", "calibrated": False},
    "extra_trees_regressor": {"task": "regression", "family": "tree", "calibrated": False},
    "hist_gradient_boosting_regressor": {
        "task": "regression",
        "family": "tree",
        "calibrated": False,
    },
    "logistic_regression": {"task": "classification", "family": "linear", "calibrated": True},
    "linear_svm": {"task": "classification", "family": "linear", "calibrated": False},
    "kernel_svm": {"task": "classification", "family": "kernel", "calibrated": True},
    "random_forest_classifier": {"task": "classification", "family": "tree", "calibrated": False},
    "extra_trees_classifier": {"task": "classification", "family": "tree", "calibrated": False},
    "hist_gradient_boosting_classifier": {
        "task": "classification",
        "family": "tree",
        "calibrated": False,
    },
    "calibrated_linear_svm": {"task": "classification", "family": "calibrated", "calibrated": True},
    "mlp": {"task": "both", "family": "neural", "structure": "spectra"},
    "cnn1d": {"task": "both", "family": "neural", "structure": "spectra"},
    "cnn2d_patch": {"task": "both", "family": "neural", "structure": "spatial cube"},
    "cnn3d_cube": {"task": "both", "family": "neural", "structure": "spatio-spectral cube"},
}


@dataclass(frozen=True, slots=True)
class ComputeBudget:
    epochs: int = 20
    patience: int = 4
    batch_size: int = 64
    maximum_training_samples: int = 8_000
    maximum_trials: int = 12
    device: str = "cpu"

    def __post_init__(self) -> None:
        if not 1 <= self.epochs <= 200:
            raise ValueError("epochs must be within [1, 200]")
        if not 1 <= self.patience <= self.epochs:
            raise ValueError("patience must be positive and no greater than epochs")
        if not 8 <= self.batch_size <= 1_024:
            raise ValueError("batch size must be within [8, 1024]")
        if not 32 <= self.maximum_training_samples <= 100_000:
            raise ValueError("maximum training samples must be within [32, 100000]")
        if not 1 <= self.maximum_trials <= 50:
            raise ValueError("maximum trials must be within [1, 50]")
        if self.device not in {"cpu", "mps", "cuda", "auto"}:
            raise ValueError("device must be cpu, mps, cuda, or auto")


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.use_deterministic_algorithms(True, warn_only=True)


def resolve_device(requested: str) -> torch.device:
    if requested == "auto":
        if torch.cuda.is_available():
            return torch.device("cuda")
        if torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")
    if requested == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA was requested but is unavailable")
    if requested == "mps" and not torch.backends.mps.is_available():
        raise ValueError("MPS was requested but is unavailable")
    return torch.device(requested)


def _snv(X: np.ndarray) -> np.ndarray:
    values = np.asarray(X, dtype=float)
    mean = values.mean(axis=1, keepdims=True)
    scale = values.std(axis=1, keepdims=True)
    return (values - mean) / np.maximum(scale, np.finfo(float).eps)


def _smooth(X: np.ndarray) -> np.ndarray:
    values = np.asarray(X, dtype=float)
    window = min(11, values.shape[1] if values.shape[1] % 2 else values.shape[1] - 1)
    return values if window < 5 else savgol_filter(values, window, 2, axis=1)


def _derivative(X: np.ndarray) -> np.ndarray:
    return np.gradient(np.asarray(X, dtype=float), axis=1)


def _pipeline_steps(preprocessing: list[str]) -> list[tuple[str, Any]]:
    allowed = {"snv", "smoothing", "derivative", "scaling"}
    unknown = set(preprocessing) - allowed
    if unknown:
        raise ValueError(f"unsupported preprocessing: {', '.join(sorted(unknown))}")
    steps: list[tuple[str, Any]] = []
    if "smoothing" in preprocessing:
        steps.append(("smooth", FunctionTransformer(_smooth, validate=False)))
    if "derivative" in preprocessing:
        steps.append(("derivative", FunctionTransformer(_derivative, validate=False)))
    if "snv" in preprocessing:
        steps.append(("snv", FunctionTransformer(_snv, validate=False)))
    if "scaling" in preprocessing:
        steps.append(("scale", StandardScaler()))
    return steps


def build_classical_model(
    name: str,
    task_type: TaskType,
    *,
    seed: int = 42,
    n_features: int = 32,
    preprocessing: list[str] | None = None,
) -> BaseEstimator:
    info = MODEL_REGISTRY.get(name)
    if info is None or info["family"] == "neural":
        raise ValueError(f"unknown classical model: {name}")
    if info["task"] != task_type:
        raise ValueError(f"{name} does not support {task_type}")
    if name == "majority":
        estimator: BaseEstimator = DummyClassifier(strategy="most_frequent")
    elif name == "mean":
        estimator = DummyRegressor(strategy="mean")
    elif name == "median":
        estimator = DummyRegressor(strategy="median")
    elif name == "ridge":
        estimator = Ridge(alpha=1.0)
    elif name == "elastic_net":
        estimator = ElasticNet(alpha=0.01, l1_ratio=0.35, random_state=seed, max_iter=3_000)
    elif name == "pls":
        estimator = PLSRegression(n_components=max(1, min(12, n_features - 1)), scale=True)
    elif name == "svr":
        estimator = SVR(C=5.0, epsilon=0.05, gamma="scale")
    elif name == "random_forest_regressor":
        estimator = RandomForestRegressor(
            n_estimators=160, min_samples_leaf=2, n_jobs=1, random_state=seed
        )
    elif name == "extra_trees_regressor":
        estimator = ExtraTreesRegressor(
            n_estimators=160, min_samples_leaf=2, n_jobs=1, random_state=seed
        )
    elif name == "hist_gradient_boosting_regressor":
        estimator = HistGradientBoostingRegressor(max_iter=160, random_state=seed)
    elif name == "logistic_regression":
        estimator = LogisticRegression(max_iter=2_000, class_weight="balanced", random_state=seed)
    elif name == "linear_svm":
        estimator = LinearSVC(class_weight="balanced", random_state=seed)
    elif name == "kernel_svm":
        estimator = SVC(C=3.0, class_weight="balanced", probability=True, random_state=seed)
    elif name == "random_forest_classifier":
        estimator = RandomForestClassifier(
            n_estimators=160,
            min_samples_leaf=2,
            class_weight="balanced",
            n_jobs=1,
            random_state=seed,
        )
    elif name == "extra_trees_classifier":
        estimator = ExtraTreesClassifier(
            n_estimators=160,
            min_samples_leaf=2,
            class_weight="balanced",
            n_jobs=1,
            random_state=seed,
        )
    elif name == "hist_gradient_boosting_classifier":
        estimator = HistGradientBoostingClassifier(max_iter=160, random_state=seed)
    elif name == "calibrated_linear_svm":
        estimator = CalibratedClassifierCV(
            LinearSVC(class_weight="balanced", random_state=seed), method="sigmoid", cv=3
        )
    else:
        raise ValueError(f"classical model is not implemented: {name}")
    return Pipeline([*_pipeline_steps(preprocessing or []), ("estimator", estimator)])


class SpectralMLP(torch.nn.Module):
    def __init__(self, bands: int, outputs: int) -> None:
        super().__init__()
        hidden = max(16, min(128, bands // 2))
        self.network = torch.nn.Sequential(
            torch.nn.Linear(bands, hidden),
            torch.nn.GELU(),
            torch.nn.Dropout(0.1),
            torch.nn.Linear(hidden, max(8, hidden // 2)),
            torch.nn.GELU(),
            torch.nn.Linear(max(8, hidden // 2), outputs),
        )

    def forward(self, value: torch.Tensor) -> torch.Tensor:
        return self.network(value)


class SpectralCNN1D(torch.nn.Module):
    def __init__(self, outputs: int) -> None:
        super().__init__()
        self.features = torch.nn.Sequential(
            torch.nn.Conv1d(1, 16, kernel_size=7, padding=3),
            torch.nn.GELU(),
            torch.nn.Conv1d(16, 24, kernel_size=5, padding=2),
            torch.nn.GELU(),
            torch.nn.AdaptiveAvgPool1d(8),
        )
        self.head = torch.nn.Linear(24 * 8, outputs)

    def forward(self, value: torch.Tensor) -> torch.Tensor:
        if value.ndim == 2:
            value = value[:, None, :]
        return self.head(self.features(value).flatten(1))


class SpectralPatchCNN2D(torch.nn.Module):
    def __init__(self, bands: int, outputs: int) -> None:
        super().__init__()
        self.network = torch.nn.Sequential(
            torch.nn.Conv2d(bands, 32, kernel_size=3, padding=1),
            torch.nn.GELU(),
            torch.nn.Conv2d(32, 32, kernel_size=3, padding=1),
            torch.nn.GELU(),
            torch.nn.AdaptiveAvgPool2d(1),
        )
        self.head = torch.nn.Linear(32, outputs)

    def forward(self, value: torch.Tensor) -> torch.Tensor:
        return self.head(self.network(value).flatten(1))


class SpectralCubeCNN3D(torch.nn.Module):
    def __init__(self, outputs: int) -> None:
        super().__init__()
        self.network = torch.nn.Sequential(
            torch.nn.Conv3d(1, 12, kernel_size=3, padding=1),
            torch.nn.GELU(),
            torch.nn.Conv3d(12, 20, kernel_size=3, padding=1),
            torch.nn.GELU(),
            torch.nn.AdaptiveAvgPool3d((2, 1, 1)),
        )
        self.head = torch.nn.Linear(40, outputs)

    def forward(self, value: torch.Tensor) -> torch.Tensor:
        return self.head(self.network(value).flatten(1))


class GaussianChannelLayer(torch.nn.Module):
    """Trainable, ordered Gaussian virtual channels with physical proxy constraints."""

    def __init__(
        self,
        wavelengths: np.ndarray,
        channels: int,
        *,
        fwhm_min: float,
        fwhm_max: float,
        minimum_separation: float,
        forbidden_regions: list[tuple[float, float]] | None = None,
    ) -> None:
        super().__init__()
        waves = np.asarray(wavelengths, dtype=np.float32)
        if waves.ndim != 1 or waves.size < 3 or np.any(np.diff(waves) <= 0):
            raise ValueError("wavelengths must be a strictly increasing vector")
        span = float(waves[-1] - waves[0])
        if channels < 1 or minimum_separation * max(0, channels - 1) >= span:
            raise ValueError("channel separation leaves no feasible wavelength interval")
        if not 0 < fwhm_min <= fwhm_max <= span:
            raise ValueError("bandwidth bounds are invalid")
        self.register_buffer("_wavelengths", torch.as_tensor(waves))
        self.channels = channels
        self.low = float(waves[0])
        self.high = float(waves[-1])
        self.fwhm_min = float(fwhm_min)
        self.fwhm_max = float(fwhm_max)
        self.minimum_separation = float(minimum_separation)
        self.forbidden_regions = list(forbidden_regions or [])
        self.raw_gaps = torch.nn.Parameter(torch.zeros(channels + 1))
        self.raw_widths = torch.nn.Parameter(torch.zeros(channels))
        self.raw_exposures = torch.nn.Parameter(torch.zeros(channels))

    @property
    def wavelengths(self) -> torch.Tensor:
        return cast(torch.Tensor, self._wavelengths)

    def physical_parameters(self) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        available = self.high - self.low - self.minimum_separation * max(0, self.channels - 1)
        gaps = torch.softmax(self.raw_gaps, dim=0) * available
        centers = self.low + torch.cumsum(gaps, dim=0)[: self.channels]
        centers = (
            centers + torch.arange(self.channels, device=centers.device) * self.minimum_separation
        )
        widths = self.fwhm_min + torch.sigmoid(self.raw_widths) * (self.fwhm_max - self.fwhm_min)
        exposures = torch.nn.functional.softplus(self.raw_exposures)
        exposures = exposures / torch.clamp(exposures.mean(), min=1e-6)
        return centers, widths, exposures

    def responses(self) -> torch.Tensor:
        centers, widths, exposures = self.physical_parameters()
        sigma = widths / 2.354820045
        response = torch.exp(
            -0.5 * ((self.wavelengths[None, :] - centers[:, None]) / sigma[:, None]) ** 2
        )
        return response * exposures[:, None]

    def forward(self, value: torch.Tensor) -> torch.Tensor:
        response = self.responses()
        numerator = torch.trapezoid(value[:, None, :] * response[None, :, :], self.wavelengths)
        denominator = torch.trapezoid(response, self.wavelengths).clamp_min(1e-8)
        return numerator / denominator[None, :]

    def constraint_penalty(self) -> torch.Tensor:
        centers, _, _ = self.physical_parameters()
        responses = self.responses()
        normalized = responses / torch.linalg.vector_norm(responses, dim=1, keepdim=True).clamp_min(
            1e-8
        )
        overlap = normalized @ normalized.T
        mask = ~torch.eye(self.channels, dtype=torch.bool, device=overlap.device)
        overlap_penalty = overlap[mask].mean() if self.channels > 1 else overlap.sum() * 0
        forbidden = centers.sum() * 0
        for low, high in self.forbidden_regions:
            inside = torch.relu(centers - low) * torch.relu(high - centers)
            forbidden = forbidden + inside.mean() / max((high - low) ** 2, 1e-6)
        return overlap_penalty + forbidden

    def manifest(self) -> list[dict[str, float]]:
        centers, widths, exposures = self.physical_parameters()
        return [
            {
                "center": float(center),
                "fwhm": float(width),
                "exposure": float(exposure),
            }
            for center, width, exposure in zip(
                centers.detach().cpu(), widths.detach().cpu(), exposures.detach().cpu(), strict=True
            )
        ]


class DifferentiableSensorNet(torch.nn.Module):
    def __init__(self, layer: GaussianChannelLayer, outputs: int) -> None:
        super().__init__()
        self.sensor = layer
        self.head = torch.nn.Sequential(
            torch.nn.Linear(layer.channels, max(8, layer.channels * 3)),
            torch.nn.GELU(),
            torch.nn.Linear(max(8, layer.channels * 3), outputs),
        )

    def forward(self, value: torch.Tensor) -> torch.Tensor:
        return self.head(self.sensor(value))


def build_neural_model(name: NeuralName, bands: int, outputs: int) -> torch.nn.Module:
    if name == "mlp":
        return SpectralMLP(bands, outputs)
    if name == "cnn1d":
        return SpectralCNN1D(outputs)
    if name == "cnn2d_patch":
        return SpectralPatchCNN2D(bands, outputs)
    if name == "cnn3d_cube":
        return SpectralCubeCNN3D(outputs)
    raise ValueError(f"unsupported neural model: {name}")


def _metrics(
    task_type: TaskType,
    truth: np.ndarray,
    prediction: np.ndarray,
    probabilities: np.ndarray | None = None,
) -> dict[str, float]:
    if task_type == "classification":
        result = {
            "balanced_accuracy": float(balanced_accuracy_score(truth, prediction)),
            "macro_f1": float(f1_score(truth, prediction, average="macro", zero_division=0)),
            "accuracy": float(accuracy_score(truth, prediction)),
        }
        if probabilities is not None and probabilities.shape[1] == 2:
            positive = (truth == np.unique(truth)[1]).astype(int)
            result["brier_score"] = float(brier_score_loss(positive, probabilities[:, 1]))
        return result
    return {
        "r2": float(r2_score(truth, prediction)),
        "rmse": float(mean_squared_error(truth, prediction) ** 0.5),
        "mae": float(mean_absolute_error(truth, prediction)),
    }


def _primary(task_type: TaskType, metrics: dict[str, float]) -> float:
    return metrics["balanced_accuracy"] if task_type == "classification" else metrics["r2"]


def _predict_classical(
    model: BaseEstimator, X: np.ndarray, task_type: TaskType
) -> tuple[np.ndarray, np.ndarray | None]:
    prediction = np.asarray(model.predict(X)).reshape(-1)
    probabilities = None
    if task_type == "classification" and hasattr(model, "predict_proba"):
        probabilities = np.asarray(model.predict_proba(X))
    return prediction, probabilities


def _spatial_inputs(dataset: SpectralDataset, indices: np.ndarray, name: NeuralName) -> np.ndarray:
    if dataset.cube is None or dataset.spatial_shape is None:
        raise ValueError(f"{name} requires a mapped hyperspectral cube")
    rows, columns = dataset.spatial_shape
    padded = np.pad(dataset.cube, ((2, 2), (2, 2), (0, 0)), mode="reflect")
    samples = []
    for index in indices:
        row, column = divmod(int(index), columns)
        patch = padded[row : row + 5, column : column + 5]
        samples.append(
            patch.transpose(2, 0, 1)
            if name == "cnn2d_patch"
            else patch.transpose(2, 0, 1)[None, ...]
        )
    return np.asarray(samples, dtype=np.float32)


def _train_neural(
    name: NeuralName,
    dataset: SpectralDataset,
    split: DataSplit,
    task_type: TaskType,
    *,
    seed: int,
    budget: ComputeBudget,
    differentiable_channels: int | None = None,
    open_test: bool = True,
) -> dict[str, Any]:
    seed_everything(seed)
    device = resolve_device(budget.device)
    target = np.asarray(dataset.y).reshape(-1)
    encoder: LabelEncoder | None = None
    if task_type == "classification":
        encoder = LabelEncoder().fit(target)
        encoded = encoder.transform(target).astype(np.int64)
        outputs = len(encoder.classes_)
    else:
        encoded = target.astype(np.float32)
        outputs = 1
    rng = np.random.default_rng(seed)
    train_index = split.train
    if train_index.size > budget.maximum_training_samples:
        train_index = np.sort(
            rng.choice(train_index, budget.maximum_training_samples, replace=False)
        )
    mean = dataset.X[train_index].mean(axis=0)
    scale = np.maximum(dataset.X[train_index].std(axis=0), np.finfo(float).eps)

    def inputs(indices: np.ndarray) -> np.ndarray:
        if name in {"cnn2d_patch", "cnn3d_cube"}:
            return _spatial_inputs(dataset, indices, name)
        return np.asarray((dataset.X[indices] - mean) / scale, dtype=np.float32)

    train_X = torch.as_tensor(inputs(train_index))
    validation_X = torch.as_tensor(inputs(split.validation))
    train_y = torch.as_tensor(encoded[train_index])
    validation_y = torch.as_tensor(encoded[split.validation])
    sensor_layer: GaussianChannelLayer | None = None
    if differentiable_channels is not None:
        sensor_layer = GaussianChannelLayer(
            dataset.wavelengths,
            differentiable_channels,
            fwhm_min=max(1.0, float(np.ptp(dataset.wavelengths)) * 0.01),
            fwhm_max=max(2.0, float(np.ptp(dataset.wavelengths)) * 0.15),
            minimum_separation=max(0.5, float(np.ptp(dataset.wavelengths)) * 0.01),
        )
        model: torch.nn.Module = DifferentiableSensorNet(sensor_layer, outputs)
    else:
        model = build_neural_model(name, dataset.n_bands, outputs)
    model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="min", patience=2)
    if task_type == "classification":
        counts = np.bincount(encoded[train_index], minlength=outputs)
        weights = counts.sum() / np.maximum(counts * outputs, 1)
        loss_fn: Any = torch.nn.CrossEntropyLoss(
            weight=torch.as_tensor(weights, dtype=torch.float32, device=device)
        )
    else:
        loss_fn = torch.nn.MSELoss()
    dataset_loader = torch.utils.data.DataLoader(
        torch.utils.data.TensorDataset(train_X, train_y),
        batch_size=min(budget.batch_size, train_X.shape[0]),
        shuffle=True,
        generator=torch.Generator().manual_seed(seed),
    )
    best_state: dict[str, torch.Tensor] | None = None
    best_loss = float("inf")
    stale = 0
    history = []
    for epoch in range(budget.epochs):
        model.train()
        running = 0.0
        for batch_X, batch_y in dataset_loader:
            optimizer.zero_grad(set_to_none=True)
            output = model(batch_X.to(device))
            if task_type == "classification":
                loss = loss_fn(output, batch_y.to(device).long())
            else:
                loss = loss_fn(output.reshape(-1), batch_y.to(device).float())
            if sensor_layer is not None:
                loss = loss + 0.02 * sensor_layer.constraint_penalty()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
            optimizer.step()
            running += float(loss.detach().cpu()) * batch_X.shape[0]
        model.eval()
        with torch.no_grad():
            validation_output = model(validation_X.to(device))
            validation_loss = (
                loss_fn(validation_output, validation_y.to(device).long())
                if task_type == "classification"
                else loss_fn(validation_output.reshape(-1), validation_y.to(device).float())
            )
        loss_value = float(validation_loss.detach().cpu())
        scheduler.step(loss_value)
        history.append(
            {
                "epoch": epoch + 1,
                "training_loss": running / train_X.shape[0],
                "validation_loss": loss_value,
                "learning_rate": float(optimizer.param_groups[0]["lr"]),
            }
        )
        if loss_value < best_loss - 1e-6:
            best_loss = loss_value
            stale = 0
            best_state = {
                key: value.detach().cpu().clone() for key, value in model.state_dict().items()
            }
        else:
            stale += 1
            if stale >= budget.patience:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()

    def predict(indices: np.ndarray) -> tuple[np.ndarray, np.ndarray | None]:
        with torch.no_grad():
            output = model(torch.as_tensor(inputs(indices)).to(device)).cpu().numpy()
        if task_type == "classification":
            shifted = output - output.max(axis=1, keepdims=True)
            probability = np.exp(shifted) / np.exp(shifted).sum(axis=1, keepdims=True)
            assert encoder is not None
            return encoder.inverse_transform(np.argmax(probability, axis=1)), probability
        return output.reshape(-1), None

    validation_prediction, validation_probability = predict(split.validation)
    test_prediction: np.ndarray | None = None
    test_probability: np.ndarray | None = None
    if open_test:
        test_prediction, test_probability = predict(split.test)
    buffer = io.BytesIO()
    torch.save(best_state or model.state_dict(), buffer)
    result: dict[str, Any] = {
        "model": model,
        "validation_metrics": _metrics(
            task_type, target[split.validation], validation_prediction, validation_probability
        ),
        "test_metrics": (
            _metrics(task_type, target[split.test], test_prediction, test_probability)
            if test_prediction is not None
            else None
        ),
        "validation_predictions": validation_prediction,
        "test_predictions": test_prediction,
        "validation_probabilities": validation_probability,
        "test_probabilities": test_probability,
        "history": history,
        "device": str(device),
        "epochs_completed": len(history),
        "early_stopped": len(history) < budget.epochs,
        "model_size_bytes": len(buffer.getvalue()),
        "normalization_mean": mean,
        "normalization_scale": scale,
        "label_classes": encoder.classes_.tolist() if encoder is not None else None,
    }
    if sensor_layer is not None:
        result["sensor_channels"] = sensor_layer.manifest()
    return result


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


def train_model(
    dataset_path: str | Path,
    model_name: str,
    task_type: TaskType,
    *,
    seed: int = 42,
    preprocessing: list[str] | None = None,
    budget: ComputeBudget | None = None,
    output_path: str | Path | None = None,
    split: DataSplit | None = None,
    differentiable_channels: int | None = None,
    sensor_channels: list[dict[str, Any]] | None = None,
    input_mode: Literal["full_spectrum", "selected_virtual_sensor"] = "full_spectrum",
    open_test: bool = True,
) -> dict[str, Any]:
    """Train one fixed model; selection is not performed on the held-out test split."""

    source_dataset = load_dataset(dataset_path)
    if input_mode == "selected_virtual_sensor" and not sensor_channels:
        raise ValueError("selected virtual-sensor training requires an explicit channel design")
    if input_mode == "full_spectrum" and sensor_channels:
        raise ValueError("full-spectrum training cannot include a selected channel design")
    fixed_sensor_manifest: dict[str, Any] | None = None
    fixed_responses: np.ndarray | None = None
    transformed_checksum: str | None = None
    dataset = source_dataset
    if sensor_channels:
        transformed, genome, fixed_responses = transform_with_channels(
            source_dataset.X,
            source_dataset.wavelengths,
            sensor_channels,
            seed=seed,
        )
        transformed_cube = (
            transform_with_channels(
                source_dataset.cube,
                source_dataset.wavelengths,
                sensor_channels,
                seed=seed,
            )[0]
            if source_dataset.cube is not None
            else None
        )
        feature_wavelengths = np.asarray(
            [channel.center for channel in genome.channels], dtype=np.float64
        )
        dataset = replace(
            source_dataset,
            X=transformed,
            wavelengths=feature_wavelengths,
            cube=transformed_cube,
            metadata={
                **source_dataset.metadata,
                "input_mode": input_mode,
                "source_bands": source_dataset.n_bands,
                "sensor_genome_hash": genome.stable_hash,
            },
        )
        transformed_checksum = numeric_checksum(transformed)
        fixed_sensor_manifest = channel_transform_manifest(
            source_dataset.wavelengths, genome, fixed_responses
        )
    task = _task(dataset, task_type)
    chosen_split = split or make_split(dataset, seed=seed, strategy="auto", task=task)
    chosen_split.validate(dataset)
    process = psutil.Process()
    memory_before = process.memory_info().rss
    started = time.perf_counter()
    if model_name in {"mlp", "cnn1d", "cnn2d_patch", "cnn3d_cube"} or differentiable_channels:
        neural_name: NeuralName = "mlp" if differentiable_channels else model_name  # type: ignore[assignment]
        trained = _train_neural(
            neural_name,
            dataset,
            chosen_split,
            task_type,
            seed=seed,
            budget=budget or ComputeBudget(),
            differentiable_channels=differentiable_channels,
            open_test=open_test,
        )
        bundle: dict[str, Any] = {
            "format": "evolens-neural-v1",
            "model_name": model_name,
            "task_type": task_type,
            "model": trained["model"].cpu(),
            "state_dict": {
                key: value.cpu() for key, value in trained["model"].state_dict().items()
            },
            "normalization_mean": trained["normalization_mean"],
            "normalization_scale": trained["normalization_scale"],
            "wavelengths": source_dataset.wavelengths,
            "feature_wavelengths": dataset.wavelengths,
            "label_classes": trained["label_classes"],
            "sensor_channels": trained.get("sensor_channels"),
        }
        validation_metrics = trained["validation_metrics"]
        test_metrics = trained["test_metrics"]
        model_size = trained["model_size_bytes"]
        history = trained["history"]
        device = trained["device"]
        epochs_completed = trained["epochs_completed"]
        early_stopped = trained["early_stopped"]
    else:
        model = build_classical_model(
            model_name,
            task_type,
            seed=seed,
            n_features=dataset.n_bands,
            preprocessing=preprocessing,
        )
        model.fit(
            dataset.X[chosen_split.train], np.asarray(dataset.y)[chosen_split.train].reshape(-1)
        )
        validation_prediction, validation_probability = _predict_classical(
            model, dataset.X[chosen_split.validation], task_type
        )
        validation_metrics = _metrics(
            task_type,
            np.asarray(dataset.y)[chosen_split.validation].reshape(-1),
            validation_prediction,
            validation_probability,
        )
        test_metrics = None
        if open_test:
            test_prediction, test_probability = _predict_classical(
                model, dataset.X[chosen_split.test], task_type
            )
            test_metrics = _metrics(
                task_type,
                np.asarray(dataset.y)[chosen_split.test].reshape(-1),
                test_prediction,
                test_probability,
            )
        buffer = io.BytesIO()
        joblib.dump(model, buffer, compress=3)
        model_size = len(buffer.getvalue())
        bundle = {
            "format": "evolens-classical-v1",
            "model_name": model_name,
            "task_type": task_type,
            "model": model,
            "wavelengths": source_dataset.wavelengths,
            "feature_wavelengths": dataset.wavelengths,
            "preprocessing": preprocessing or [],
            "training_feature_mean": dataset.X[chosen_split.train].mean(axis=0),
            "training_feature_scale": np.maximum(dataset.X[chosen_split.train].std(axis=0), 1e-12),
            "label_classes": (
                list(getattr(model, "classes_", [])) if task_type == "classification" else None
            ),
        }
        history = []
        device = "cpu"
        epochs_completed = 0
        early_stopped = False
    bundle.update(
        {
            "input_mode": input_mode,
            "source_wavelengths": source_dataset.wavelengths,
            "source_band_count": source_dataset.n_bands,
            "input_dimensionality": dataset.n_bands,
            "channel_transform": fixed_sensor_manifest,
            "sensor_response_matrix": fixed_responses,
            "transformed_input_checksum": transformed_checksum,
        }
    )
    if fixed_sensor_manifest is not None:
        bundle["sensor_channels"] = fixed_sensor_manifest["genome"]["channels"]
    elapsed = time.perf_counter() - started
    peak_memory = max(0, process.memory_info().rss - memory_before)
    destination = Path(output_path) if output_path is not None else None
    if destination is not None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(bundle, destination, compress=3)
    return {
        "model_name": model_name,
        "task_type": task_type,
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "validation_primary": _primary(task_type, validation_metrics),
        "test_primary": _primary(task_type, test_metrics) if test_metrics is not None else None,
        "split": chosen_split.to_dict(),
        "selection_statement": (
            "The model was fixed before the test split was opened."
            if open_test
            else "Held-out test data was not evaluated for this selection trial."
        ),
        "model_size_bytes": int(model_size),
        "training_seconds": elapsed,
        "peak_memory_bytes": int(peak_memory),
        "device": device,
        "history": history,
        "epochs_completed": epochs_completed,
        "early_stopped": early_stopped,
        "artifact_path": str(destination) if destination else None,
        "sensor_channels": bundle.get("sensor_channels"),
        "input_mode": input_mode,
        "source_bands": source_dataset.n_bands,
        "input_dimensionality": dataset.n_bands,
        "channel_transform": fixed_sensor_manifest,
        "transformed_input_checksum": transformed_checksum,
        "seed": seed,
    }


def automatic_model_comparison(
    dataset_path: str | Path,
    task_type: TaskType,
    *,
    seed: int = 42,
    thorough: bool = False,
    include_neural: bool = True,
    budget: ComputeBudget | None = None,
    output_path: str | Path | None = None,
    split: DataSplit | None = None,
    sensor_channels: list[dict[str, Any]] | None = None,
    input_mode: Literal["full_spectrum", "selected_virtual_sensor"] = "full_spectrum",
) -> dict[str, Any]:
    """Compare on validation only, freeze the selected model, then open test once."""

    dataset = load_dataset(dataset_path)
    task = _task(dataset, task_type)
    chosen_split = split or make_split(dataset, seed=seed, strategy="auto", task=task)
    chosen_split.validate(dataset)
    if task_type == "classification":
        names = [
            "majority",
            "logistic_regression",
            "extra_trees_classifier",
            "hist_gradient_boosting_classifier",
        ]
        if thorough:
            names += [
                "linear_svm",
                "kernel_svm",
                "random_forest_classifier",
                "calibrated_linear_svm",
            ]
    else:
        names = [
            "mean",
            "ridge",
            "pls",
            "extra_trees_regressor",
            "hist_gradient_boosting_regressor",
        ]
        if thorough:
            names += ["median", "elastic_net", "svr", "random_forest_regressor"]
    if include_neural:
        names += ["mlp", "cnn1d"]
        if dataset.cube is not None:
            names += ["cnn2d_patch", "cnn3d_cube"]
    maximum = (budget or ComputeBudget()).maximum_trials
    trials: list[dict[str, Any]] = []
    best_name = ""
    best_score = -float("inf")
    for name in names[:maximum]:
        result = train_model(
            dataset_path,
            name,
            task_type,
            seed=seed,
            preprocessing=["scaling"]
            if MODEL_REGISTRY[name]["family"] in {"linear", "kernel"}
            else [],
            budget=budget,
            split=chosen_split,
            sensor_channels=sensor_channels,
            input_mode=input_mode,
            open_test=False,
        )
        # Candidate trials never evaluate the held-out test.  A fixed model is retrained
        # and the test is opened only after the model name is frozen below.
        trial = {
            key: result[key]
            for key in (
                "model_name",
                "validation_metrics",
                "validation_primary",
                "model_size_bytes",
                "training_seconds",
                "peak_memory_bytes",
                "device",
            )
        }
        trials.append(trial)
        if float(result["validation_primary"]) > best_score:
            best_score = float(result["validation_primary"])
            best_name = name
    final = train_model(
        dataset_path,
        best_name,
        task_type,
        seed=seed,
        preprocessing=["scaling"]
        if MODEL_REGISTRY[best_name]["family"] in {"linear", "kernel"}
        else [],
        budget=budget,
        output_path=output_path,
        split=chosen_split,
        sensor_channels=sensor_channels,
        input_mode=input_mode,
    )
    return {
        "selected_model": best_name,
        "selection_metric": "balanced_accuracy" if task_type == "classification" else "r2",
        "selection_split": "validation",
        "trials": trials,
        "final": final,
        "test_opened_after_selection": True,
        "test_selection_prohibited": True,
        "input_mode": input_mode,
        "sensor_channels": final.get("sensor_channels"),
        "transformed_input_checksum": final.get("transformed_input_checksum"),
        "source_bands": final.get("source_bands"),
        "input_dimensionality": final.get("input_dimensionality"),
    }


def model_registry_manifest() -> list[dict[str, Any]]:
    return [{"id": name, **details} for name, details in MODEL_REGISTRY.items()]


def recommendation(dataset: SpectralDataset, task_type: TaskType) -> dict[str, Any]:
    sample_count, bands = dataset.n_samples, dataset.n_bands
    if sample_count < 500:
        suggested = "logistic_regression" if task_type == "classification" else "pls"
        warning = "Small sample count: prefer regularized classical models and grouped validation."
    elif dataset.cube is not None and sample_count >= 2_000:
        suggested = "cnn2d_patch"
        warning = "Spatial CNNs can exploit context but require spatially isolated evaluation."
    elif sample_count >= 2_000 and bands >= 64:
        suggested = "cnn1d"
        warning = (
            "Compare the neural model with tree and linear baselines; overfitting remains possible."
        )
    else:
        suggested = (
            "extra_trees_classifier" if task_type == "classification" else "extra_trees_regressor"
        )
        warning = "Use grouped validation and inspect domain shift before accepting the model."
    return {
        "suggested_model": suggested,
        "reason": {"samples": sample_count, "bands": bands, "has_cube": dataset.cube is not None},
        "warning": warning,
        "neural_not_automatic": True,
    }


def bundle_manifest(path: str | Path) -> dict[str, Any]:
    """Read only an internally generated model artifact."""

    bundle = joblib.load(path)
    if not isinstance(bundle, dict) or not str(bundle.get("format", "")).startswith("evolens-"):
        raise ValueError("model artifact is not an EvoLens-generated bundle")
    return {
        "format": bundle["format"],
        "model_name": bundle["model_name"],
        "task_type": bundle["task_type"],
        "bands": int(bundle.get("input_dimensionality", np.asarray(bundle["wavelengths"]).size)),
        "source_bands": int(
            bundle.get("source_band_count", np.asarray(bundle["wavelengths"]).size)
        ),
        "wavelength_min": float(np.asarray(bundle["wavelengths"])[0]),
        "wavelength_max": float(np.asarray(bundle["wavelengths"])[-1]),
        "sensor_channels": bundle.get("sensor_channels"),
        "input_mode": bundle.get("input_mode", "legacy_unlinked"),
        "channel_transform": bundle.get("channel_transform"),
        "transformed_input_checksum": bundle.get("transformed_input_checksum"),
    }


def serialize_metrics(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, allow_nan=False)
