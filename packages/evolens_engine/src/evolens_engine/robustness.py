"""Deterministic post-selection robustness and channel-ablation laboratory."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import numpy as np

from .datasets import SpectralDataset
from .evaluation import EvaluationConfig, fit_and_measure
from .genome import Channel, Genome
from .metrics import degradation, measured_metrics, primary_score
from .sensor import integrate_spectra
from .splits import DataSplit
from .tasks import TaskSpec


def _fixed_model_score(
    model: Any,
    features: np.ndarray,
    target: np.ndarray,
    task: TaskSpec,
    training_target_scale: float,
) -> tuple[float, dict[str, float], np.ndarray]:
    predictions = np.asarray(model.predict(features))
    probabilities = None
    classes = None
    if task.task_type == "classification" and hasattr(model, "predict_proba"):
        probabilities = np.asarray(model.predict_proba(features))
        classes = np.asarray(model.classes_)
    metrics = measured_metrics(
        task,
        target,
        predictions,
        training_target_scale=training_target_scale,
        probabilities=probabilities,
        classes=classes,
    )
    return primary_score(task, metrics), metrics, predictions


def _distribution(original: float, values: list[float]) -> dict[str, Any]:
    array = np.asarray(values, dtype=float)
    mean = float(np.mean(array))
    if array.size > 1:
        half_width = 1.96 * float(np.std(array, ddof=1)) / np.sqrt(array.size)
    else:
        half_width = 0.0
    return {
        **degradation(original, mean),
        "values": array.tolist(),
        "mean": mean,
        "confidence_interval_95": [mean - half_width, mean + half_width],
        "trials": int(array.size),
    }


def robustness_report(
    dataset: SpectralDataset,
    split: DataSplit,
    task: TaskSpec,
    genome: Genome,
    evaluation: EvaluationConfig,
    *,
    noise_levels: tuple[float, ...] = (0.01, 0.03, 0.05),
    center_drift: float = 2.0,
    width_perturbation_fraction: float = 0.1,
    trials: int = 5,
    training_seeds: tuple[int, ...] = (11, 23, 47),
    quantization_bits: tuple[int, ...] = (8, 12),
) -> dict[str, Any]:
    """Stress-test a selected candidate on test only; this never drives search."""

    if trials < 1 or any(level < 0 for level in noise_levels):
        raise ValueError("robustness trial counts and noise levels must be valid")
    target = task.target(dataset)
    features = integrate_spectra(dataset.X, dataset.wavelengths, genome)
    development = np.concatenate([split.train, split.validation])
    fitted = fit_and_measure(
        features[development],
        target[development],
        features[split.test],
        target[split.test],
        task,
        evaluation,
    )
    original = fitted.primary_score
    scale = (
        float(np.std(target[development].astype(float))) if task.task_type == "regression" else 1.0
    )
    feature_scale = np.maximum(np.std(features[development], axis=0), np.finfo(float).eps)
    rng = np.random.default_rng(evaluation.seed + int(genome.stable_hash[:8], 16))

    noise: dict[str, Any] = {}
    for level in noise_levels:
        scores = []
        for _ in range(trials):
            perturbed = features[split.test] + rng.normal(
                0.0, level * feature_scale, size=features[split.test].shape
            )
            scores.append(
                _fixed_model_score(fitted.model, perturbed, target[split.test], task, scale)[0]
            )
        noise[str(level)] = _distribution(original, scores)

    def genome_trials(transform: Callable[[Channel], Channel]) -> list[float]:
        scores: list[float] = []
        for _ in range(trials):
            channels = tuple(transform(channel) for channel in genome.channels)
            perturbed_genome = replace(genome, channels=channels)
            perturbed_features = integrate_spectra(
                dataset.X[split.test], dataset.wavelengths, perturbed_genome
            )
            scores.append(
                _fixed_model_score(
                    fitted.model, perturbed_features, target[split.test], task, scale
                )[0]
            )
        return scores

    drift = _distribution(
        original,
        genome_trials(
            lambda channel: replace(
                channel, center=channel.center + float(rng.uniform(-center_drift, center_drift))
            )
        ),
    )
    widths = _distribution(
        original,
        genome_trials(
            lambda channel: replace(
                channel,
                fwhm=max(
                    float(np.finfo(float).eps),
                    channel.fwhm
                    * (
                        1
                        + float(
                            rng.uniform(-width_perturbation_fraction, width_perturbation_fraction)
                        )
                    ),
                ),
            )
        ),
    )

    ablation: list[dict[str, Any]] = []
    for index in range(genome.channel_count):
        dropped = features[split.test].copy()
        dropped[:, index] = 0.0
        score, metrics, _ = _fixed_model_score(
            fitted.model, dropped, target[split.test], task, scale
        )
        ablation.append(
            {
                "channel_index": index,
                "channel": genome.canonical().channels[index].to_dict(),
                "metrics": metrics,
                **degradation(original, score),
            }
        )
    dropout_values = [item["perturbed"] for item in ablation]

    seed_values: list[float] = []
    for seed in training_seeds:
        seeded = fit_and_measure(
            features[development],
            target[development],
            features[split.test],
            target[split.test],
            task,
            evaluation,
            seed=seed,
        )
        seed_values.append(seeded.primary_score)

    quantization: dict[str, Any] = {}
    minimum = np.min(features[development], axis=0)
    maximum = np.max(features[development], axis=0)
    span = np.maximum(maximum - minimum, np.finfo(float).eps)
    for bits in quantization_bits:
        if bits < 2 or bits > 24:
            raise ValueError("quantization bits must be between 2 and 24")
        levels = 2**bits - 1
        clipped = np.clip(features[split.test], minimum, maximum)
        quantized = np.round((clipped - minimum) / span * levels) / levels * span + minimum
        score, metrics, _ = _fixed_model_score(
            fitted.model, quantized, target[split.test], task, scale
        )
        quantization[str(bits)] = {"metrics": metrics, **degradation(original, score)}

    return {
        "scope": "post-selection held-out test robustness; never used for candidate selection",
        "primary_metric": task.resolved_primary_metric,
        "original_metrics": fitted.metrics,
        "original_primary_score": original,
        "additive_sensor_noise": noise,
        "center_calibration_drift": drift,
        "width_perturbation": widths,
        "random_channel_dropout": _distribution(original, dropout_values),
        "channel_ablation": ablation,
        "training_seed_distribution": _distribution(original, seed_values),
        "reduced_bit_quantization": quantization,
    }
