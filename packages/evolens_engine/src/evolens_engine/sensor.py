"""Gaussian spectral responses and numerical virtual measurements."""

from __future__ import annotations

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
