"""Compatibility-gated inference for internally generated EvoLens models."""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import torch

from .datasets import DatasetValidationError
from .sensor import apply_sampled_responses


def load_model_bundle(path: str | Path) -> dict[str, Any]:
    bundle = joblib.load(path)
    if not isinstance(bundle, dict) or bundle.get("format") not in {
        "evolens-classical-v1",
        "evolens-neural-v1",
    }:
        raise DatasetValidationError("only internally generated EvoLens model bundles are accepted")
    return bundle


def transform_model_input(
    bundle: dict[str, Any],
    X: np.ndarray,
    wavelengths: np.ndarray,
    *,
    approve_interpolation: bool,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Apply the exact persisted input contract before model prediction."""

    expected = np.asarray(bundle.get("source_wavelengths", bundle["wavelengths"]), dtype=float)
    aligned, compatibility = align_wavelengths(
        X,
        wavelengths,
        expected,
        approve_interpolation=approve_interpolation,
    )
    input_mode = str(bundle.get("input_mode", "legacy_unlinked"))
    if input_mode in {"legacy_unlinked", "full_spectrum"}:
        if input_mode == "legacy_unlinked":
            compatibility["relationship_warning"] = (
                "This inherited model has no explicit sensor relationship and cannot be "
                "presented as selected-eye evidence."
            )
        compatibility["input_mode"] = input_mode
        return aligned, compatibility
    if input_mode != "selected_virtual_sensor":
        raise DatasetValidationError(f"unsupported model input mode: {input_mode}")
    responses = bundle.get("sensor_response_matrix")
    transform = bundle.get("channel_transform")
    if responses is None or not isinstance(transform, dict):
        raise DatasetValidationError(
            "selected-eye model bundle is missing its immutable channel transform"
        )
    compact = apply_sampled_responses(aligned, expected, np.asarray(responses, dtype=float))
    compatibility.update(
        {
            "input_mode": input_mode,
            "sensor_transform_applied": True,
            "sensor_genome_hash": transform.get("genome_hash"),
            "source_bands": int(expected.size),
            "selected_channels": int(compact.shape[-1]),
        }
    )
    return compact, compatibility


def align_wavelengths(
    X: np.ndarray,
    source_wavelengths: np.ndarray,
    expected_wavelengths: np.ndarray,
    *,
    approve_interpolation: bool,
) -> tuple[np.ndarray, dict[str, Any]]:
    source = np.asarray(source_wavelengths, dtype=float).ravel()
    expected = np.asarray(expected_wavelengths, dtype=float).ravel()
    values = np.asarray(X, dtype=float)
    if source.size != values.shape[1]:
        raise DatasetValidationError("input wavelength length does not match its band dimension")
    if source.size == expected.size and np.allclose(source, expected, rtol=0, atol=1e-8):
        return values, {"status": "exact", "interpolated": False, "maximum_shift": 0.0}
    if not approve_interpolation:
        raise DatasetValidationError(
            "wavelength grids differ; explicit interpolation approval is required"
        )
    if source[0] > expected[0] or source[-1] < expected[-1]:
        raise DatasetValidationError(
            "input wavelength coverage does not span the trained model; extrapolation is prohibited"
        )
    if np.any(np.diff(source) <= 0):
        raise DatasetValidationError("input wavelengths must be strictly increasing")
    aligned = np.asarray([np.interp(expected, source, row) for row in values])
    nearest = np.min(np.abs(source[:, None] - expected[None, :]), axis=0)
    return aligned, {
        "status": "interpolated_with_approval",
        "interpolated": True,
        "maximum_shift": float(np.max(nearest)),
        "warning": (
            "Spectral interpolation can introduce resampling mismatch and is recorded "
            "in the inference manifest."
        ),
    }


def _pipeline_estimator(model: Any) -> Any:
    if hasattr(model, "named_steps"):
        return model.named_steps.get("estimator", model)
    return model


def _class_uncertainty(probabilities: np.ndarray) -> np.ndarray:
    clipped = np.clip(probabilities, 1e-12, 1.0)
    entropy = -np.sum(clipped * np.log(clipped), axis=1)
    return entropy / max(math.log(probabilities.shape[1]), 1e-12)


def _regression_spread(model: Any, X: np.ndarray) -> np.ndarray | None:
    estimator = _pipeline_estimator(model)
    trees = getattr(estimator, "estimators_", None)
    if trees is None:
        return None
    transformed = X
    if hasattr(model, "__getitem__") and hasattr(model, "named_steps"):
        steps = list(model.named_steps)
        if steps and steps[-1] == "estimator" and len(steps) > 1:
            transformed = model[:-1].transform(X)
    predictions = np.asarray([tree.predict(transformed) for tree in trees])
    return predictions.std(axis=0)


def predict_bundle(
    model_path: str | Path,
    X: np.ndarray,
    wavelengths: np.ndarray,
    *,
    approve_interpolation: bool = False,
    spatial_shape: tuple[int, int] | None = None,
) -> dict[str, Any]:
    bundle = load_model_bundle(model_path)
    aligned, compatibility = transform_model_input(
        bundle,
        X,
        wavelengths,
        approve_interpolation=approve_interpolation,
    )
    task_type = str(bundle["task_type"])
    model = bundle["model"]
    probabilities: np.ndarray | None = None
    if bundle["format"] == "evolens-classical-v1":
        prediction = np.asarray(model.predict(aligned)).reshape(-1)
        if task_type == "classification" and hasattr(model, "predict_proba"):
            probabilities = np.asarray(model.predict_proba(aligned))
    else:
        name = str(bundle["model_name"])
        if name in {"cnn2d_patch", "cnn3d_cube"}:
            raise DatasetValidationError(
                "spatial neural inference requires patch reconstruction; use a classical "
                "or spectral neural bundle for this prototype path"
            )
        mean = np.asarray(bundle["normalization_mean"], dtype=float)
        scale = np.asarray(bundle["normalization_scale"], dtype=float)
        model.eval()
        with torch.no_grad():
            output = (
                model(
                    torch.as_tensor(
                        (aligned - mean) / np.maximum(scale, 1e-12), dtype=torch.float32
                    )
                )
                .cpu()
                .numpy()
            )
        if task_type == "classification":
            shifted = output - output.max(axis=1, keepdims=True)
            probabilities = np.exp(shifted) / np.exp(shifted).sum(axis=1, keepdims=True)
            classes = np.asarray(bundle["label_classes"])
            prediction = classes[np.argmax(probabilities, axis=1)]
        else:
            prediction = output.reshape(-1)
    mean = np.asarray(
        bundle.get("training_feature_mean", bundle.get("normalization_mean", aligned.mean(axis=0))),
        dtype=float,
    )
    scale = np.asarray(
        bundle.get(
            "training_feature_scale", bundle.get("normalization_scale", aligned.std(axis=0))
        ),
        dtype=float,
    )
    standardized = (aligned - mean) / np.maximum(scale, 1e-12)
    spectral_distance = np.sqrt(np.mean(np.square(standardized), axis=1))
    threshold = 3.0
    ood = spectral_distance > threshold
    rows: list[dict[str, Any]] = []
    if task_type == "classification":
        uncertainty = (
            _class_uncertainty(probabilities)
            if probabilities is not None
            else np.full(prediction.size, np.nan)
        )
        for index, value in enumerate(prediction):
            row: dict[str, Any] = {
                "sample_index": index,
                "predicted_class": str(value),
                "uncertainty_indicator": float(uncertainty[index]),
                "spectral_distance": float(spectral_distance[index]),
                "ood_indicator": bool(ood[index]),
            }
            if probabilities is not None:
                classes = np.asarray(getattr(model, "classes_", bundle.get("label_classes", [])))
                for class_name, probability in zip(classes, probabilities[index], strict=True):
                    row[f"probability_{class_name}"] = float(probability)
            rows.append(row)
    else:
        spread = (
            _regression_spread(model, aligned)
            if bundle["format"] == "evolens-classical-v1"
            else None
        )
        for index, value in enumerate(prediction):
            rows.append(
                {
                    "sample_index": index,
                    "predicted_value": float(value),
                    "ensemble_spread_indicator": (
                        float(spread[index]) if spread is not None else None
                    ),
                    "spectral_distance": float(spectral_distance[index]),
                    "ood_indicator": bool(ood[index]),
                }
            )
    result: dict[str, Any] = {
        "task_type": task_type,
        "model_name": bundle["model_name"],
        "input_mode": bundle.get("input_mode", "legacy_unlinked"),
        "sensor_channels": bundle.get("sensor_channels"),
        "channel_transform": bundle.get("channel_transform"),
        "samples": len(rows),
        "compatibility": compatibility,
        "rows": rows,
        "ood": {
            "method": "standardized spectral-distance indicator",
            "threshold": threshold,
            "flagged": int(np.sum(ood)),
            "statement": "This is a practical indicator, not guaranteed OOD detection.",
        },
        "warnings": [
            "Predictions are software measurements from the saved model, not physical "
            "sensor validation."
        ],
    }
    if spatial_shape is not None:
        if int(np.prod(spatial_shape)) != prediction.size:
            raise DatasetValidationError("spatial shape does not match the prediction count")
        result["spatial_shape"] = list(spatial_shape)
        result["prediction_map"] = prediction.reshape(spatial_shape).tolist()
        result["ood_map"] = ood.reshape(spatial_shape).tolist()
    return result


def write_prediction_csv(result: dict[str, Any], path: str | Path) -> Path:
    rows = list(result.get("rows", []))
    if not rows:
        raise DatasetValidationError("inference result has no prediction rows")
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row})
    with destination.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return destination
