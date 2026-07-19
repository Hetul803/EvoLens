"""Prespecified baseline comparisons on the identical persisted split."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from .constraints import ConstraintConfig, repair_genome
from .datasets import SpectralDataset
from .evaluation import EvaluationConfig, fit_and_measure
from .genome import Channel, Genome
from .sensor import integrate_spectra
from .splits import DataSplit
from .tasks import TaskSpec


@dataclass(frozen=True, slots=True)
class BaselineResult:
    name: str
    kind: str
    validation_metrics: dict[str, Any]
    test_metrics: dict[str, Any]
    genome: Genome | None = None
    repeated_validation_scores: tuple[float, ...] = ()
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "validation_metrics": self.validation_metrics,
            "test_metrics": self.test_metrics,
            "genome": self.genome.to_dict() if self.genome else None,
            "genome_hash": self.genome.stable_hash if self.genome else None,
            "repeated_validation_scores": list(self.repeated_validation_scores),
            "note": self.note,
        }


def _measure_feature_baseline(
    name: str,
    kind: str,
    features: np.ndarray,
    dataset: SpectralDataset,
    split: DataSplit,
    task: TaskSpec,
    evaluation: EvaluationConfig,
    *,
    genome: Genome | None = None,
    repeated_scores: tuple[float, ...] = (),
    note: str | None = None,
) -> BaselineResult:
    target = task.target(dataset)
    validation = fit_and_measure(
        features[split.train],
        target[split.train],
        features[split.validation],
        target[split.validation],
        task,
        evaluation,
    )
    development = np.concatenate([split.train, split.validation])
    final = fit_and_measure(
        features[development],
        target[development],
        features[split.test],
        target[split.test],
        task,
        evaluation,
    )
    return BaselineResult(
        name,
        kind,
        validation.metrics,
        final.metrics,
        genome,
        repeated_scores,
        note,
    )


def _even_genome(
    count: int, constraints: ConstraintConfig, evaluation: EvaluationConfig, *, seed: int
) -> Genome:
    span = constraints.wavelength_max - constraints.wavelength_min
    centers = np.linspace(
        constraints.wavelength_min + span / (2 * count),
        constraints.wavelength_max - span / (2 * count),
        count,
    )
    width = float(np.clip(span / (2 * count), constraints.fwhm_min, constraints.fwhm_max))
    genome = Genome(
        tuple(Channel(float(center), width) for center in centers),
        (constraints.wavelength_min, constraints.wavelength_max),
        estimator=evaluation.estimator,
        seed=seed,
    )
    return repair_genome(genome, constraints)


def _random_genome(
    count: int,
    constraints: ConstraintConfig,
    evaluation: EvaluationConfig,
    rng: np.random.Generator,
) -> Genome:
    centers = np.sort(rng.uniform(constraints.wavelength_min, constraints.wavelength_max, count))
    channels = tuple(Channel(float(center), constraints.fwhm_min) for center in centers)
    genome = Genome(
        channels,
        (constraints.wavelength_min, constraints.wavelength_max),
        estimator=evaluation.estimator,
        seed=int(rng.integers(0, 2**31 - 1)),
    )
    try:
        return repair_genome(genome, constraints)
    except ValueError:
        return _even_genome(count, constraints, evaluation, seed=genome.seed)


def evaluate_baselines(
    dataset: SpectralDataset,
    split: DataSplit,
    task: TaskSpec,
    constraints: ConstraintConfig,
    evaluation: EvaluationConfig,
    *,
    channel_count: int,
    evolved_genome: Genome | None = None,
    random_repeats: int = 5,
    user_genomes: Sequence[Genome] = (),
) -> list[BaselineResult]:
    """Compare prespecified designs; random candidate selection uses validation only."""

    if random_repeats < 1:
        raise ValueError("random_repeats must be positive")
    results = [
        _measure_feature_baseline(
            "Full spectrum",
            "full_spectrum",
            dataset.X,
            dataset,
            split,
            task,
            evaluation,
            note="All source bands; preprocessing fitted on training data only.",
        )
    ]
    even = _even_genome(channel_count, constraints, evaluation, seed=evaluation.seed)
    results.append(
        _measure_feature_baseline(
            "Evenly spaced",
            "evenly_spaced",
            integrate_spectra(dataset.X, dataset.wavelengths, even),
            dataset,
            split,
            task,
            evaluation,
            genome=even,
        )
    )

    if (
        dataset.wavelength_metadata.can_display_nm
        and dataset.wavelengths[0] <= 460
        and dataset.wavelengths[-1] >= 640
    ):
        rgb = repair_genome(
            Genome(
                tuple(Channel(center, 35.0) for center in (460.0, 550.0, 640.0)),
                (constraints.wavelength_min, constraints.wavelength_max),
                estimator=evaluation.estimator,
                seed=evaluation.seed,
            ),
            constraints,
        )
        results.append(
            _measure_feature_baseline(
                "RGB-like",
                "rgb_like",
                integrate_spectra(dataset.X, dataset.wavelengths, rgb),
                dataset,
                split,
                task,
                evaluation,
                genome=rgb,
                note=(
                    "Conventional broad visible proxy, available only for "
                    "verified/declared nm axes."
                ),
            )
        )

    rng = np.random.default_rng(evaluation.seed + 7919)
    target = task.target(dataset)
    random_candidates: list[tuple[float, Genome]] = []
    for _ in range(random_repeats):
        genome = _random_genome(channel_count, constraints, evaluation, rng)
        features = integrate_spectra(dataset.X, dataset.wavelengths, genome)
        validation = fit_and_measure(
            features[split.train],
            target[split.train],
            features[split.validation],
            target[split.validation],
            task,
            evaluation,
        )
        random_candidates.append((validation.primary_score, genome))
    random_scores = tuple(item[0] for item in random_candidates)
    _, selected_random_candidate = max(
        random_candidates, key=lambda item: (item[0], item[1].stable_hash)
    )
    results.append(
        _measure_feature_baseline(
            "Random channels",
            "random_repeated",
            integrate_spectra(dataset.X, dataset.wavelengths, selected_random_candidate),
            dataset,
            split,
            task,
            evaluation,
            genome=selected_random_candidate,
            repeated_scores=random_scores,
            note="The repeated random sensor selected on validation only, then opened on test.",
        )
    )
    if evolved_genome is not None:
        results.append(
            _measure_feature_baseline(
                "Evolved candidate",
                "evolved",
                integrate_spectra(dataset.X, dataset.wavelengths, evolved_genome),
                dataset,
                split,
                task,
                evaluation,
                genome=evolved_genome,
            )
        )
    for index, supplied in enumerate(user_genomes):
        genome = repair_genome(supplied, constraints)
        results.append(
            _measure_feature_baseline(
                f"User sensor {index + 1}",
                "user_supplied",
                integrate_spectra(dataset.X, dataset.wavelengths, genome),
                dataset,
                split,
                task,
                evaluation,
                genome=genome,
            )
        )
    return results
