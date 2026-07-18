"""Physical-proxy constraints and deterministic candidate repair."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from .genome import Channel, Genome


@dataclass(frozen=True, slots=True)
class ConstraintConfig:
    wavelength_min: float
    wavelength_max: float
    fwhm_min: float = 8.0
    fwhm_max: float = 80.0
    min_separation: float = 8.0
    max_pairwise_overlap: float = 0.8
    max_channels: int = 8
    exposure_budget: float | None = None
    forbidden_regions: tuple[tuple[float, float], ...] = ()

    def __post_init__(self) -> None:
        if self.wavelength_min >= self.wavelength_max:
            raise ValueError("wavelength bounds must be increasing")
        if not 0 < self.fwhm_min <= self.fwhm_max:
            raise ValueError("FWHM bounds are invalid")
        if self.min_separation < 0:
            raise ValueError("minimum separation cannot be negative")
        if not 0 <= self.max_pairwise_overlap <= 1:
            raise ValueError("maximum pairwise overlap must be between 0 and 1")
        if self.max_channels < 1:
            raise ValueError("max_channels must be positive")
        if self.exposure_budget is not None and self.exposure_budget <= 0:
            raise ValueError("exposure_budget must be positive")
        for low, high in self.forbidden_regions:
            if low >= high:
                raise ValueError("forbidden region bounds must be increasing")

    def to_dict(self) -> dict[str, Any]:
        return {
            "wavelength_min": self.wavelength_min,
            "wavelength_max": self.wavelength_max,
            "fwhm_min": self.fwhm_min,
            "fwhm_max": self.fwhm_max,
            "min_separation": self.min_separation,
            "max_pairwise_overlap": self.max_pairwise_overlap,
            "max_channels": self.max_channels,
            "exposure_budget": self.exposure_budget,
            "forbidden_regions": [list(region) for region in self.forbidden_regions],
        }


def _in_forbidden(center: float, constraints: ConstraintConfig) -> bool:
    return any(low < center < high for low, high in constraints.forbidden_regions)


def violations(genome: Genome, constraints: ConstraintConfig) -> list[str]:
    canonical = genome.canonical()
    found: list[str] = []
    if canonical.channel_count > constraints.max_channels:
        found.append("channel_count")
    for index, channel in enumerate(canonical.channels):
        if not constraints.wavelength_min <= channel.center <= constraints.wavelength_max:
            found.append(f"center[{index}]")
        if not constraints.fwhm_min <= channel.fwhm <= constraints.fwhm_max:
            found.append(f"fwhm[{index}]")
        if _in_forbidden(channel.center, constraints):
            found.append(f"forbidden[{index}]")
    for index in range(canonical.channel_count - 1):
        left, right = canonical.channels[index : index + 2]
        if right.center - left.center + 1e-8 < constraints.min_separation:
            found.append(f"separation[{index},{index + 1}]")
        if constraints.max_pairwise_overlap < 1:
            sigma_sum = left.sigma**2 + right.sigma**2
            analytical = np.exp(-((right.center - left.center) ** 2) / (2 * sigma_sum))
            if analytical > constraints.max_pairwise_overlap + 1e-8:
                found.append(f"overlap[{index},{index + 1}]")
    if (
        constraints.exposure_budget is not None
        and sum(channel.exposure for channel in canonical.channels)
        > constraints.exposure_budget + 1e-8
    ):
        found.append("exposure_budget")
    return found


def _project_forbidden(center: float, constraints: ConstraintConfig) -> float:
    projected = center
    epsilon = 1e-7
    for low, high in constraints.forbidden_regions:
        if low < projected < high:
            projected = low if projected - low <= high - projected else high
            projected += -epsilon if projected == low else epsilon
    return float(np.clip(projected, constraints.wavelength_min, constraints.wavelength_max))


def repair_genome(genome: Genome, constraints: ConstraintConfig) -> Genome:
    """Clip and project a genome deterministically; raise if the feasible set is empty."""

    channels = list(genome.canonical().channels[: constraints.max_channels])
    repaired = [
        Channel(
            _project_forbidden(
                float(np.clip(item.center, constraints.wavelength_min, constraints.wavelength_max)),
                constraints,
            ),
            float(np.clip(item.fwhm, constraints.fwhm_min, constraints.fwhm_max)),
            item.exposure,
        )
        for item in channels
    ]
    repaired.sort(key=lambda item: item.center)

    # Reduce widths only as needed to make overlap constraints physically achievable.
    if constraints.max_pairwise_overlap == 0:
        required_factor = 8.0
    elif constraints.max_pairwise_overlap < 1:
        required_factor = float(np.sqrt(-2 * np.log(constraints.max_pairwise_overlap)))
    else:
        required_factor = 0.0
    for index in range(1, len(repaired)):
        left, current = repaired[index - 1], repaired[index]
        overlap_gap = required_factor * np.sqrt(left.sigma**2 + current.sigma**2)
        required_gap = max(constraints.min_separation, overlap_gap)
        center = max(current.center, left.center + required_gap)
        center = _project_forbidden(center, constraints)
        if center < left.center + required_gap:
            center = left.center + required_gap
        repaired[index] = replace(current, center=center)

    # If the right edge overflowed, shift the ordered chain left as a unit.
    if repaired and repaired[-1].center > constraints.wavelength_max:
        shift = repaired[-1].center - constraints.wavelength_max
        repaired = [replace(item, center=item.center - shift) for item in repaired]
    repaired = [
        replace(item, center=_project_forbidden(item.center, constraints)) for item in repaired
    ]

    if constraints.exposure_budget is not None:
        total = sum(item.exposure for item in repaired)
        if total > constraints.exposure_budget:
            scale = constraints.exposure_budget / total
            repaired = [replace(item, exposure=item.exposure * scale) for item in repaired]
    result = replace(
        genome,
        channels=tuple(repaired),
        wavelength_range=(constraints.wavelength_min, constraints.wavelength_max),
    ).canonical()
    remaining = violations(result, constraints)
    if remaining:
        raise ValueError(f"constraints are infeasible for this genome: {remaining}")
    return result


def manufacturability_penalty(genome: Genome, constraints: ConstraintConfig) -> float:
    """Visible simplified proxy; lower is easier within the configured envelope."""

    channels = genome.canonical().channels
    width_span = max(constraints.fwhm_max - constraints.fwhm_min, 1e-12)
    narrowness = np.mean(
        [(constraints.fwhm_max - channel.fwhm) / width_span for channel in channels]
    )
    edge_margin = max((constraints.wavelength_max - constraints.wavelength_min) * 0.05, 1e-12)
    edge_cost = np.mean(
        [
            max(
                0.0,
                edge_margin
                - min(
                    channel.center - constraints.wavelength_min,
                    constraints.wavelength_max - channel.center,
                ),
            )
            / edge_margin
            for channel in channels
        ]
    )
    return float(0.7 * narrowness + 0.3 * edge_cost)
