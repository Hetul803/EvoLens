"""Self-contained deterministic NSGA-II-inspired spectral sensor search."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from threading import Event
from typing import Any

import numpy as np

from .constraints import ConstraintConfig, repair_genome
from .datasets import SpectralDataset
from .evaluation import (
    CandidateEvaluation,
    EvaluationCache,
    EvaluationConfig,
    evaluate_candidate,
)
from .genome import Channel, Genome
from .splits import DataSplit
from .tasks import TaskSpec

ProgressCallback = Callable[[dict[str, Any]], None]


@dataclass(frozen=True, slots=True)
class EvolutionConfig:
    population_size: int = 16
    generations: int = 6
    seed: int = 42
    min_channels: int = 4
    max_channels: int = 4
    crossover_rate: float = 0.85
    mutation_rate: float = 0.35
    center_mutation_scale: float = 18.0
    width_mutation_scale: float = 6.0
    exposure_mutation_scale: float = 0.08
    variable_channels: bool = False
    objective_priorities: tuple[str, ...] = (
        "performance",
        "robustness",
        "overlap",
        "manufacturability",
    )

    def __post_init__(self) -> None:
        if self.population_size < 4:
            raise ValueError("population_size must be at least 4")
        if self.generations < 1:
            raise ValueError("generations must be positive")
        if not 1 <= self.min_channels <= self.max_channels:
            raise ValueError("channel-count bounds are invalid")
        if not all(0 <= value <= 1 for value in (self.crossover_rate, self.mutation_rate)):
            raise ValueError("crossover and mutation rates must be between zero and one")
        allowed = {"performance", "robustness", "channel_count", "overlap", "manufacturability"}
        if not self.objective_priorities or not set(self.objective_priorities).issubset(allowed):
            raise ValueError("objective_priorities contains an unknown objective")

    def to_dict(self) -> dict[str, Any]:
        return {
            "population_size": self.population_size,
            "generations": self.generations,
            "seed": self.seed,
            "min_channels": self.min_channels,
            "max_channels": self.max_channels,
            "variable_channels": self.variable_channels,
            "crossover_rate": self.crossover_rate,
            "mutation_rate": self.mutation_rate,
            "center_mutation_scale": self.center_mutation_scale,
            "width_mutation_scale": self.width_mutation_scale,
            "exposure_mutation_scale": self.exposure_mutation_scale,
            "objective_priorities": list(self.objective_priorities),
        }


@dataclass(slots=True)
class Individual:
    genome: Genome
    evaluation: CandidateEvaluation | None = None
    rank: int = 0
    crowding_distance: float = 0.0
    parents: tuple[str, ...] = ()
    operation: str = "initialized"

    def objective_vector(self, config: EvolutionConfig) -> tuple[float, ...]:
        if self.evaluation is None:
            raise ValueError("individual has not been evaluated")
        values = {
            "performance": -self.evaluation.primary_score,
            "robustness": -self.evaluation.robustness_score,
            "channel_count": float(self.genome.channel_count),
            "overlap": self.evaluation.overlap,
            "manufacturability": self.evaluation.manufacturability_penalty,
        }
        objectives = list(config.objective_priorities)
        if config.variable_channels and "channel_count" not in objectives:
            objectives.append("channel_count")
        return tuple(values[name] for name in objectives)

    def to_dict(self) -> dict[str, Any]:
        return {
            "genome": self.genome.to_dict(),
            "genome_hash": self.genome.stable_hash,
            "evaluation": self.evaluation.to_dict() if self.evaluation else None,
            "rank": self.rank,
            "crowding_distance": (
                self.crowding_distance if np.isfinite(self.crowding_distance) else None
            ),
            "parents": list(self.parents),
            "operation": self.operation,
        }


@dataclass(frozen=True, slots=True)
class EvolutionResult:
    population: tuple[Individual, ...]
    pareto_front: tuple[Individual, ...]
    selected: Individual
    generations: tuple[dict[str, Any], ...]
    evaluated_candidates: int
    cache_hits: int
    cancelled: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "population": [item.to_dict() for item in self.population],
            "pareto_front": [item.to_dict() for item in self.pareto_front],
            "selected": self.selected.to_dict(),
            "generations": list(self.generations),
            "evaluated_candidates": self.evaluated_candidates,
            "cache_hits": self.cache_hits,
            "cancelled": self.cancelled,
        }


def dominates(left: Sequence[float], right: Sequence[float]) -> bool:
    """All objectives are expressed as minimization values."""

    return all(a <= b for a, b in zip(left, right, strict=True)) and any(
        a < b for a, b in zip(left, right, strict=True)
    )


def non_dominated_sort(vectors: Sequence[Sequence[float]]) -> list[list[int]]:
    """Return fronts of indices for arbitrary objective vectors."""

    count = len(vectors)
    dominated_by_count = [0] * count
    dominates_sets: list[list[int]] = [[] for _ in range(count)]
    first: list[int] = []
    for left in range(count):
        for right in range(count):
            if left == right:
                continue
            if dominates(vectors[left], vectors[right]):
                dominates_sets[left].append(right)
            elif dominates(vectors[right], vectors[left]):
                dominated_by_count[left] += 1
        if dominated_by_count[left] == 0:
            first.append(left)
    fronts: list[list[int]] = [first] if first else []
    while fronts and fronts[-1]:
        following: list[int] = []
        for left in fronts[-1]:
            for right in dominates_sets[left]:
                dominated_by_count[right] -= 1
                if dominated_by_count[right] == 0:
                    following.append(right)
        if following:
            fronts.append(following)
        else:
            break
    return fronts


def crowding_distances(
    vectors: Sequence[Sequence[float]], front: Sequence[int]
) -> dict[int, float]:
    if not front:
        return {}
    distances = {index: 0.0 for index in front}
    if len(front) <= 2:
        return {index: float("inf") for index in front}
    objectives = len(vectors[0])
    for objective in range(objectives):
        ordered = sorted(front, key=lambda index: vectors[index][objective])
        distances[ordered[0]] = distances[ordered[-1]] = float("inf")
        low = vectors[ordered[0]][objective]
        high = vectors[ordered[-1]][objective]
        if high == low:
            continue
        for position in range(1, len(ordered) - 1):
            if np.isinf(distances[ordered[position]]):
                continue
            previous = vectors[ordered[position - 1]][objective]
            following = vectors[ordered[position + 1]][objective]
            distances[ordered[position]] += (following - previous) / (high - low)
    return distances


def _rank_population(population: list[Individual], config: EvolutionConfig) -> list[list[int]]:
    vectors = [item.objective_vector(config) for item in population]
    fronts = non_dominated_sort(vectors)
    for rank, front in enumerate(fronts):
        crowding = crowding_distances(vectors, front)
        for index in front:
            population[index].rank = rank
            population[index].crowding_distance = crowding[index]
    return fronts


def _random_genome(
    rng: np.random.Generator,
    evolution: EvolutionConfig,
    constraints: ConstraintConfig,
    evaluation: EvaluationConfig,
) -> Genome:
    count = (
        int(rng.integers(evolution.min_channels, evolution.max_channels + 1))
        if evolution.variable_channels
        else evolution.max_channels
    )
    usable_span = constraints.wavelength_max - constraints.wavelength_min
    base = np.linspace(
        constraints.wavelength_min + usable_span / (2 * count),
        constraints.wavelength_max - usable_span / (2 * count),
        count,
    )
    jitter = rng.normal(0.0, min(evolution.center_mutation_scale, usable_span / (6 * count)), count)
    widths = rng.uniform(constraints.fwhm_min, constraints.fwhm_max, count)
    channels = tuple(
        Channel(float(center + delta), float(width))
        for center, delta, width in zip(base, jitter, widths, strict=True)
    )
    genome = Genome(
        channels=channels,
        wavelength_range=(constraints.wavelength_min, constraints.wavelength_max),
        estimator=evaluation.estimator,
        seed=int(rng.integers(0, 2**31 - 1)),
    )
    try:
        return repair_genome(genome, constraints)
    except ValueError:
        narrow = replace(
            genome, channels=tuple(replace(item, fwhm=constraints.fwhm_min) for item in channels)
        )
        return repair_genome(narrow, constraints)


def crossover(
    left: Genome,
    right: Genome,
    rng: np.random.Generator,
    config: EvolutionConfig,
    constraints: ConstraintConfig,
) -> Genome:
    left_channels = list(left.canonical().channels)
    right_channels = list(right.canonical().channels)
    count = (
        int(rng.integers(config.min_channels, config.max_channels + 1))
        if config.variable_channels
        else config.max_channels
    )
    pool = left_channels + right_channels
    chosen = [pool[int(rng.integers(0, len(pool)))] for _ in range(count)]
    child = replace(left, channels=tuple(chosen), seed=int(rng.integers(0, 2**31 - 1)))
    try:
        return repair_genome(child, constraints)
    except ValueError:
        fallback = replace(
            child, channels=tuple(replace(item, fwhm=constraints.fwhm_min) for item in chosen)
        )
        return repair_genome(fallback, constraints)


def mutate(
    genome: Genome,
    rng: np.random.Generator,
    config: EvolutionConfig,
    constraints: ConstraintConfig,
) -> Genome:
    channels = list(genome.channels)
    mutated: list[Channel] = []
    for channel in channels:
        if rng.random() < config.mutation_rate:
            channel = replace(
                channel,
                center=channel.center + float(rng.normal(0.0, config.center_mutation_scale)),
            )
        if rng.random() < config.mutation_rate:
            channel = replace(
                channel,
                fwhm=max(0.01, channel.fwhm + float(rng.normal(0.0, config.width_mutation_scale))),
            )
        if rng.random() < config.mutation_rate:
            channel = replace(
                channel,
                exposure=max(
                    0.01,
                    channel.exposure + float(rng.normal(0.0, config.exposure_mutation_scale)),
                ),
            )
        mutated.append(channel)
    if config.variable_channels and rng.random() < config.mutation_rate * 0.4:
        if len(mutated) < config.max_channels and (
            len(mutated) <= config.min_channels or rng.random() < 0.5
        ):
            mutated.append(
                Channel(
                    float(rng.uniform(constraints.wavelength_min, constraints.wavelength_max)),
                    float(rng.uniform(constraints.fwhm_min, constraints.fwhm_max)),
                )
            )
        elif len(mutated) > config.min_channels:
            mutated.pop(int(rng.integers(0, len(mutated))))
    candidate = replace(genome, channels=tuple(mutated), seed=int(rng.integers(0, 2**31 - 1)))
    try:
        return repair_genome(candidate, constraints)
    except ValueError:
        fallback = replace(
            candidate, channels=tuple(replace(item, fwhm=constraints.fwhm_min) for item in mutated)
        )
        return repair_genome(fallback, constraints)


def _tournament(population: list[Individual], rng: np.random.Generator) -> Individual:
    indices = rng.choice(len(population), size=2, replace=False)
    left, right = population[int(indices[0])], population[int(indices[1])]
    if left.rank != right.rank:
        return left if left.rank < right.rank else right
    if left.crowding_distance != right.crowding_distance:
        return left if left.crowding_distance > right.crowding_distance else right
    return left if left.genome.stable_hash < right.genome.stable_hash else right


def _cancelled(cancel_event: Event | Callable[[], bool] | None) -> bool:
    if cancel_event is None:
        return False
    if callable(cancel_event):
        return bool(cancel_event())
    return cancel_event.is_set()


def _evaluate_population(
    population: Iterable[Individual],
    dataset: SpectralDataset,
    split: DataSplit,
    task: TaskSpec,
    constraints: ConstraintConfig,
    evaluation: EvaluationConfig,
    cache: EvaluationCache,
) -> int:
    evaluated = 0
    for individual in population:
        if individual.evaluation is None:
            individual.evaluation = evaluate_candidate(
                dataset,
                split,
                task,
                individual.genome,
                constraints,
                evaluation,
                cache=cache,
            )
            evaluated += 1
    return evaluated


def run_search(
    dataset: SpectralDataset,
    split: DataSplit,
    task: TaskSpec,
    constraints: ConstraintConfig,
    evolution: EvolutionConfig,
    evaluation: EvaluationConfig,
    *,
    seeded_candidates: Sequence[Genome] = (),
    progress_callback: ProgressCallback | None = None,
    cancel_event: Event | Callable[[], bool] | None = None,
    cache: EvaluationCache | None = None,
) -> EvolutionResult:
    """Run reproducible Pareto search without consuming ``split.test``."""

    task.validate(dataset)
    split.validate(dataset)
    if evolution.max_channels > constraints.max_channels:
        raise ValueError("evolution max_channels exceeds physical constraints")
    rng = np.random.default_rng(evolution.seed)
    selection_cache = cache or EvaluationCache()
    population: list[Individual] = []
    for candidate in seeded_candidates[: evolution.population_size]:
        population.append(Individual(repair_genome(candidate, constraints), operation="seeded"))
    while len(population) < evolution.population_size:
        population.append(Individual(_random_genome(rng, evolution, constraints, evaluation)))
    evaluated = _evaluate_population(
        population, dataset, split, task, constraints, evaluation, selection_cache
    )
    fronts = _rank_population(population, evolution)
    history: list[dict[str, Any]] = []
    cancelled = False
    for generation in range(evolution.generations):
        if _cancelled(cancel_event):
            cancelled = True
            break
        front = [population[index] for index in fronts[0]]
        snapshot = {
            "generation": generation,
            "evaluated_candidates": evaluated,
            "best_validation_score": max(
                item.evaluation.primary_score for item in population if item.evaluation
            ),
            "best_robustness_score": max(
                item.evaluation.robustness_score for item in population if item.evaluation
            ),
            "pareto_size": len(front),
            "population_diversity": len({item.genome.stable_hash for item in population})
            / len(population),
            "pareto_genome_hashes": [item.genome.stable_hash for item in front],
        }
        history.append(snapshot)
        if progress_callback is not None:
            progress_callback({"type": "generation", **snapshot})
        children: list[Individual] = []
        while len(children) < evolution.population_size:
            parent_left = _tournament(population, rng)
            parent_right = _tournament(population, rng)
            if rng.random() < evolution.crossover_rate:
                genome = crossover(
                    parent_left.genome,
                    parent_right.genome,
                    rng,
                    evolution,
                    constraints,
                )
                operation = "crossover+mutation"
            else:
                genome = parent_left.genome
                operation = "mutation"
            genome = mutate(genome, rng, evolution, constraints)
            children.append(
                Individual(
                    genome,
                    parents=(parent_left.genome.stable_hash, parent_right.genome.stable_hash),
                    operation=operation,
                )
            )
        evaluated += _evaluate_population(
            children, dataset, split, task, constraints, evaluation, selection_cache
        )
        combined = population + children
        combined_fronts = _rank_population(combined, evolution)
        next_population: list[Individual] = []
        for candidate_front in combined_fronts:
            candidates = [combined[index] for index in candidate_front]
            if len(next_population) + len(candidates) <= evolution.population_size:
                next_population.extend(candidates)
            else:
                candidates.sort(key=lambda item: (-item.crowding_distance, item.genome.stable_hash))
                next_population.extend(
                    candidates[: evolution.population_size - len(next_population)]
                )
                break
        population = next_population
        fronts = _rank_population(population, evolution)
    pareto = tuple(population[index] for index in fronts[0])
    # A transparent validation-only policy picks the strongest score, then robustness,
    # fewer channels, overlap, and stable hash. The held-out test is still unopened.
    selected = max(
        pareto,
        key=lambda item: (
            item.evaluation.primary_score if item.evaluation else -np.inf,
            item.evaluation.robustness_score if item.evaluation else -np.inf,
            -item.genome.channel_count,
            -(item.evaluation.overlap if item.evaluation else np.inf),
            item.genome.stable_hash,
        ),
    )
    if progress_callback is not None:
        progress_callback(
            {
                "type": "completed" if not cancelled else "cancelled",
                "generations_completed": len(history),
                "selected_genome_hash": selected.genome.stable_hash,
            }
        )
    return EvolutionResult(
        population=tuple(population),
        pareto_front=pareto,
        selected=selected,
        generations=tuple(history),
        evaluated_candidates=evaluated,
        cache_hits=selection_cache.hits,
        cancelled=cancelled,
    )
