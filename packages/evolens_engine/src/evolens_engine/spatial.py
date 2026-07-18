"""Measured spatial outputs for a selected virtual sensor."""

from __future__ import annotations

from typing import Any

import numpy as np

from .datasets import SpectralDataset
from .evaluation import EvaluationConfig, fit_and_measure
from .genome import Genome
from .sensor import integrate_spectra
from .splits import DataSplit
from .tasks import TaskSpec


def _display_normalize(image: np.ndarray) -> np.ndarray:
    channels = []
    for index in range(image.shape[-1]):
        values = image[..., index]
        low, high = np.percentile(values, [2, 98])
        channels.append(np.clip((values - low) / max(high - low, np.finfo(float).eps), 0, 1))
    return np.stack(channels, axis=-1)


def spatial_outputs(
    dataset: SpectralDataset,
    split: DataSplit,
    task: TaskSpec,
    genome: Genome,
    evaluation: EvaluationConfig,
) -> dict[str, Any] | None:
    """Predict an optional cube; imagery is explicitly a false-color analytical view."""

    if dataset.cube is None or dataset.spatial_shape is None:
        return None
    target = task.target(dataset)
    features = integrate_spectra(dataset.X, dataset.wavelengths, genome)
    development = np.concatenate([split.train, split.validation])
    # The evaluation partition creates a fitted model; metrics remain measured test values.
    fitted = fit_and_measure(
        features[development],
        target[development],
        features[split.test],
        target[split.test],
        task,
        evaluation,
    )
    cube_features = integrate_spectra(dataset.cube, dataset.wavelengths, genome)
    flat = cube_features.reshape(-1, genome.channel_count)
    prediction = np.asarray(fitted.model.predict(flat)).reshape(dataset.spatial_shape)
    false_channels = cube_features
    if false_channels.shape[-1] < 3:
        false_channels = np.concatenate(
            [
                false_channels,
                np.repeat(false_channels[..., -1:], 3 - false_channels.shape[-1], axis=-1),
            ],
            axis=-1,
        )
    false_color = _display_normalize(false_channels[..., :3])

    if (
        dataset.wavelength_metadata.can_display_nm
        and dataset.wavelengths[0] <= 460
        and dataset.wavelengths[-1] >= 640
    ):
        indices = [int(np.argmin(abs(dataset.wavelengths - center))) for center in (640, 550, 460)]
        reference_label = "RGB-like rendering"
    else:
        indices = [int(round(value)) for value in np.linspace(0, dataset.n_bands - 1, 3)][::-1]
        reference_label = "three-band reference (wavelength units unverified)"
    reference = _display_normalize(dataset.cube[..., indices])
    result: dict[str, Any] = {
        "reference_rendering": reference.tolist(),
        "reference_label": reference_label,
        "evolens_false_color": false_color.tolist(),
        "false_color_notice": "Analytical channel composite; not literal human vision.",
        "prediction": prediction.tolist(),
        "shape": list(dataset.spatial_shape),
    }
    if dataset.spatial_target is not None:
        result["ground_truth"] = dataset.spatial_target.tolist()
        if task.task_type == "regression":
            result["absolute_error"] = np.abs(prediction - dataset.spatial_target).tolist()
        else:
            result["error_mask"] = (prediction != dataset.spatial_target).astype(int).tolist()
    ablations = []
    for index in range(genome.channel_count):
        dropped = flat.copy()
        dropped[:, index] = 0.0
        dropped_prediction = np.asarray(fitted.model.predict(dropped)).reshape(
            dataset.spatial_shape
        )
        item: dict[str, Any] = {
            "channel_index": index,
            "prediction": dropped_prediction.tolist(),
        }
        if dataset.spatial_target is not None:
            item["absolute_error"] = (
                np.abs(dropped_prediction - dataset.spatial_target).tolist()
                if task.task_type == "regression"
                else (dropped_prediction != dataset.spatial_target).astype(int).tolist()
            )
        ablations.append(item)
    result["channel_ablation"] = ablations
    return result
