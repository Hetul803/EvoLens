"""Gaussian spectral responses and numerical virtual measurements."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from scipy.integrate import trapezoid

from .genome import Channel, Genome


def gaussian_response(wavelengths: np.ndarray, channel: Channel) -> np.ndarray:
    """Return a unit-area Gaussian sampled on a strictly increasing grid."""

    waves = np.asarray(wavelengths, dtype=np.float64)
    if waves.ndim != 1 or waves.size < 3 or np.any(np.diff(waves) <= 0):
        raise ValueError("wavelengths must be a strictly increasing vector")
    response = np.exp(-0.5 * ((waves - channel.center) / channel.sigma) ** 2)
    area = float(trapezoid(response, waves))
    if not np.isfinite(area) or area <= np.finfo(float).tiny:
        raise ValueError("channel response has no support on the wavelength grid")
    return response / area


def response_matrix(wavelengths: np.ndarray, genome: Genome) -> np.ndarray:
    """Shape ``[channels, source_bands]`` response matrix."""

    return np.stack(
        [gaussian_response(wavelengths, channel) for channel in genome.canonical().channels]
    )


def integrate_spectra(X: np.ndarray, wavelengths: np.ndarray, genome: Genome) -> np.ndarray:
    """Integrate source spectra into channel features using the trapezoid rule."""

    features = np.asarray(X, dtype=np.float64)
    waves = np.asarray(wavelengths, dtype=np.float64)
    if features.ndim < 2 or features.shape[-1] != waves.size:
        raise ValueError("X last dimension must match wavelengths")
    responses = response_matrix(waves, genome)
    expanded = features[..., None, :] * responses
    measurements = trapezoid(expanded, waves, axis=-1)
    exposures = np.asarray([channel.exposure for channel in genome.canonical().channels])
    return measurements * exposures


def genome_from_channels(
    wavelengths: np.ndarray,
    channels: Sequence[Mapping[str, Any]],
    *,
    seed: int = 0,
    estimator: str = "selected_virtual_sensor",
) -> Genome:
    """Create a canonical genome from a persisted channel-response specification."""

    waves = np.asarray(wavelengths, dtype=np.float64).ravel()
    if waves.size < 3 or np.any(np.diff(waves) <= 0):
        raise ValueError("wavelengths must be a strictly increasing vector")
    parsed = tuple(
        Channel(
            center=float(item["center"]),
            fwhm=float(item["fwhm"]),
            exposure=float(item.get("exposure", 1.0)),
        )
        for item in channels
    )
    if not parsed:
        raise ValueError("at least one selected channel is required")
    if any(channel.center < waves[0] or channel.center > waves[-1] for channel in parsed):
        raise ValueError("selected channel center lies outside the dataset wavelength grid")
    return Genome(
        channels=parsed,
        wavelength_range=(float(waves[0]), float(waves[-1])),
        estimator=estimator,
        seed=seed,
    ).canonical()


def effective_response_matrix(wavelengths: np.ndarray, genome: Genome) -> np.ndarray:
    """Return sampled, unit-area responses with exposure applied exactly once."""

    responses = response_matrix(wavelengths, genome)
    exposures = np.asarray(
        [channel.exposure for channel in genome.canonical().channels], dtype=np.float64
    )
    return responses * exposures[:, None]


def apply_sampled_responses(
    X: np.ndarray, wavelengths: np.ndarray, responses: np.ndarray
) -> np.ndarray:
    """Apply a persisted sampled response matrix to spectra or a spectral cube."""

    features = np.asarray(X, dtype=np.float64)
    waves = np.asarray(wavelengths, dtype=np.float64).ravel()
    sampled = np.asarray(responses, dtype=np.float64)
    if features.ndim < 2 or features.shape[-1] != waves.size:
        raise ValueError("X last dimension must match wavelengths")
    if sampled.ndim != 2 or sampled.shape[1] != waves.size:
        raise ValueError("response matrix must have shape [channels, source bands]")
    if not np.all(np.isfinite(sampled)) or np.any(sampled < 0):
        raise ValueError("response matrix must be finite and non-negative")
    return np.asarray(trapezoid(features[..., None, :] * sampled, waves, axis=-1), dtype=np.float64)


def transform_with_channels(
    X: np.ndarray,
    wavelengths: np.ndarray,
    channels: Sequence[Mapping[str, Any]],
    *,
    seed: int = 0,
) -> tuple[np.ndarray, Genome, np.ndarray]:
    """Apply canonical Gaussian responses and return compact measurements and curves."""

    genome = genome_from_channels(wavelengths, channels, seed=seed)
    responses = effective_response_matrix(wavelengths, genome)
    transformed = apply_sampled_responses(X, wavelengths, responses)
    return transformed, genome, responses


def numeric_checksum(value: np.ndarray) -> str:
    """Stable checksum for an exact numeric artifact, including shape and dtype."""

    array = np.ascontiguousarray(np.asarray(value, dtype="<f8"))
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode())
    digest.update(str(array.dtype).encode())
    digest.update(array.view(np.uint8).tobytes())
    return digest.hexdigest()


def channel_transform_manifest(
    wavelengths: np.ndarray,
    genome: Genome,
    responses: np.ndarray,
) -> dict[str, Any]:
    """Versioned, inspectable contract shared by design, training, inference, and export."""

    waves = np.asarray(wavelengths, dtype=np.float64)
    return {
        "schema": "evolens.channel-transform/v1",
        "integration": "trapezoid",
        "response": "unit-area Gaussian multiplied by exposure",
        "source_wavelength_count": int(waves.size),
        "source_wavelength_checksum": numeric_checksum(waves),
        "response_matrix_checksum": numeric_checksum(responses),
        "genome": genome.to_dict(),
        "genome_hash": genome.stable_hash,
        "physical_validation": False,
    }


def overlap_matrix(wavelengths: np.ndarray, genome: Genome) -> np.ndarray:
    """Cosine overlap of sampled responses (zero diagonal for objective use)."""

    waves = np.asarray(wavelengths, dtype=np.float64)
    responses = response_matrix(waves, genome)
    count = responses.shape[0]
    result = np.zeros((count, count), dtype=np.float64)
    norms = np.sqrt(trapezoid(responses**2, waves, axis=1))
    for left in range(count):
        for right in range(left + 1, count):
            value = trapezoid(responses[left] * responses[right], waves)
            result[left, right] = result[right, left] = value / (norms[left] * norms[right])
    return result


def mean_pairwise_overlap(wavelengths: np.ndarray, genome: Genome) -> float:
    if genome.channel_count < 2:
        return 0.0
    matrix = overlap_matrix(wavelengths, genome)
    values = matrix[np.triu_indices(genome.channel_count, 1)]
    return float(np.mean(values))
