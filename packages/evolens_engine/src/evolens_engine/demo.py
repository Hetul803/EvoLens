"""Small JSON-serializable integration facade for API and command-line callers."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from threading import Event
from typing import Any

import numpy as np

from .baselines import evaluate_baselines
from .constraints import ConstraintConfig
from .datasets import load_dataset
from .deployment import measure_deployment_profile
from .evaluation import CandidateEvaluation, EvaluationConfig, finalize_candidate
from .evolution import EvolutionConfig, run_search
from .export import create_export
from .genome import Genome
from .profiles import deployment_profile
from .provenance import dataset_manifest, runtime_manifest
from .robustness import robustness_report
from .spatial import spatial_outputs
from .splits import DataSplit, make_split
from .tasks import TaskSpec, infer_task

Serializable = dict[str, Any]


def _subset(config: Mapping[str, Any], keys: set[str]) -> dict[str, Any]:
    return {key: config[key] for key in keys if key in config}


def _load_config(config: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "target_column": str(config.get("target_column", "target")),
        "group_column": config.get("group_column", "group_id"),
        "sample_id_column": config.get("sample_id_column"),
        "max_bytes": int(config.get("max_bytes", 100 * 1024 * 1024)),
    }


def run_evolution(
    dataset_path: str | Path,
    config_dict: Mapping[str, Any] | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: Event | Callable[[], bool] | None = None,
) -> Serializable:
    """Run validation-only evolution, then post-selection test/robustness reporting."""

    config = dict(config_dict or {})
    load_config = _load_config(config)
    dataset = load_dataset(dataset_path, **load_config)
    task_config = dict(config.get("task", {}))
    if task_config:
        task = TaskSpec(**task_config)
    elif dataset.metadata.get("task_type") in {"regression", "classification"}:
        task = TaskSpec(
            dataset.metadata["task_type"],
            target_index=int(config.get("target_index", 0)),
            target_name=str(dataset.metadata.get("target", "target")),
            target_labels=tuple(dataset.metadata.get("target_labels", ())),
        )
    else:
        task = infer_task(dataset, target_index=int(config.get("target_index", 0)))
    split_config = dict(config.get("split", {}))
    split = make_split(
        dataset,
        seed=int(split_config.get("seed", config.get("seed", 42))),
        validation_fraction=float(split_config.get("validation_fraction", 0.2)),
        test_fraction=float(split_config.get("test_fraction", 0.2)),
        strategy=split_config.get("strategy", "auto"),
        task=task,
        held_out_test_groups=split_config.get("held_out_test_groups"),
        spatial_block_shape=tuple(split_config.get("spatial_block_shape", (8, 8))),
    )
    profile = deployment_profile(config.get("profile", "quick"))
    span = float(dataset.wavelengths[-1] - dataset.wavelengths[0])
    physical = dict(config.get("constraints", {}))
    constraint_config = ConstraintConfig(
        wavelength_min=float(physical.get("wavelength_min", dataset.wavelengths[0])),
        wavelength_max=float(physical.get("wavelength_max", dataset.wavelengths[-1])),
        fwhm_min=float(physical.get("fwhm_min", span * 0.015)),
        fwhm_max=float(physical.get("fwhm_max", span * 0.12)),
        min_separation=float(physical.get("min_separation", span * 0.02)),
        max_pairwise_overlap=float(physical.get("max_pairwise_overlap", 0.8)),
        max_channels=int(physical.get("max_channels", config.get("max_channels", 8))),
        exposure_budget=physical.get("exposure_budget"),
        forbidden_regions=tuple(tuple(item) for item in physical.get("forbidden_regions", ())),
    )
    evaluator_values = dict(config.get("evaluation", {}))
    evaluator_values.setdefault("seed", int(config.get("seed", 42)))
    evaluator_values.setdefault("extra_trees_estimators", profile["extra_trees_estimators"])
    evaluation_config = EvaluationConfig(
        **_subset(
            evaluator_values,
            {"estimator", "noise_level", "seed", "extra_trees_estimators", "ridge_alpha"},
        )
    )
    evolution_values = dict(config.get("evolution", {}))
    channel_count_value = config.get("channel_count", evolution_values.get("max_channels", 4))
    channel_count = int(channel_count_value if channel_count_value is not None else 4)
    evolution_values.setdefault("population_size", profile["population_size"])
    evolution_values.setdefault("generations", profile["generations"])
    evolution_values.setdefault("seed", int(config.get("seed", 42)))
    evolution_values.setdefault("center_mutation_scale", span * 0.035)
    evolution_values.setdefault("width_mutation_scale", span * 0.015)
    evolution_values.setdefault("min_channels", int(config.get("min_channels", channel_count)))
    evolution_values.setdefault("max_channels", int(config.get("max_channels", channel_count)))
    evolution_values.setdefault("variable_channels", bool(config.get("variable_channels", False)))
    evolution_config = EvolutionConfig(
        **_subset(
            evolution_values,
            {
                "population_size",
                "generations",
                "seed",
                "min_channels",
                "max_channels",
                "crossover_rate",
                "mutation_rate",
                "center_mutation_scale",
                "width_mutation_scale",
                "exposure_mutation_scale",
                "variable_channels",
                "objective_priorities",
            },
        )
    )
    search = run_search(
        dataset,
        split,
        task,
        constraint_config,
        evolution_config,
        evaluation_config,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
    )
    result: Serializable = {
        "schema": "evolens.run-result/v1",
        "status": "cancelled" if search.cancelled else "completed",
        "dataset_path": str(Path(dataset_path).expanduser().resolve()),
        "dataset_load_config": load_config,
        "dataset": dataset_manifest(dataset),
        "task": task.to_dict(),
        "split": split.to_dict(),
        "constraints": constraint_config.to_dict(),
        "evaluation_config": evaluation_config.to_dict(),
        "evolution_config": evolution_config.to_dict(),
        "search": search.to_dict(),
        "runtime": runtime_manifest(),
        "claims": {
            "design_kind": "candidate virtual spectral sensor",
            "physical_validation": "out of scope and not performed",
            "wavelength_display_verified": dataset.wavelength_metadata.can_display_nm,
        },
    }
    if search.cancelled:
        result["post_selection"] = None
        return result

    if search.selected.evaluation is None:
        raise RuntimeError("search returned an unevaluated selected candidate")
    finalized, fitted = finalize_candidate(
        dataset,
        split,
        task,
        search.selected.evaluation,
        evaluation_config,
    )
    post_selection: Serializable = {"selected": finalized.to_dict()}
    post_selection["deployment_profile"] = measure_deployment_profile(
        dataset,
        task,
        finalized.genome,
        fitted.model,
        split.test,
    ).to_dict()
    if bool(config.get("include_baselines", True)):
        post_selection["baselines"] = [
            item.to_dict()
            for item in evaluate_baselines(
                dataset,
                split,
                task,
                constraint_config,
                evaluation_config,
                channel_count=finalized.genome.channel_count,
                evolved_genome=finalized.genome,
                random_repeats=int(config.get("random_baseline_repeats", 3)),
            )
        ]
    if bool(config.get("include_robustness", True)):
        post_selection["robustness"] = robustness_report(
            dataset,
            split,
            task,
            finalized.genome,
            evaluation_config,
            trials=int(config.get("robustness_trials", profile["robustness_trials"])),
        )
    if bool(config.get("include_spatial", True)):
        post_selection["spatial"] = spatial_outputs(
            dataset, split, task, finalized.genome, evaluation_config
        )
    result["post_selection"] = post_selection
    return result


def load_demo_artifact(path: str | Path) -> Serializable:
    """Load a trusted JSON showcase artifact; never deserialize executable objects."""

    artifact = Path(path).expanduser().resolve()
    if artifact.suffix.lower() != ".json" or not artifact.is_file():
        raise ValueError("reference-result artifact must be an existing JSON file")
    if artifact.stat().st_size > 25 * 1024 * 1024:
        raise ValueError("reference-result artifact exceeds the 25 MB limit")
    try:
        value = json.loads(artifact.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError("reference-result artifact contains invalid JSON") from error
    if not isinstance(value, dict) or not str(value.get("schema", "")).startswith("evolens."):
        raise ValueError("reference-result artifact does not have an EvoLens schema")
    return value


def initialize_demo(output_dir: str | Path) -> Serializable:
    """Discover a real/public precomputed reference without generating substitute data."""

    directory = Path(output_dir).expanduser().resolve()
    candidates = sorted(directory.glob("*.json")) if directory.is_dir() else []
    for candidate in candidates:
        try:
            artifact = load_demo_artifact(candidate)
        except ValueError:
            continue
        return {
            "status": "available",
            "artifact_path": str(candidate),
            "artifact": artifact,
            "generated": False,
        }
    return {
        "status": "dataset_required",
        "artifact_path": None,
        "generated": False,
        "message": (
            "No real/public reference-result artifact is installed; "
            "EvoLens will not generate substitute data."
        ),
    }


def _candidate_from_result(result: Mapping[str, Any]) -> CandidateEvaluation:
    selected = (
        result.get("post_selection", {}).get("selected") if result.get("post_selection") else None
    )
    if not isinstance(selected, Mapping):
        raise ValueError("result has no completed post-selection candidate")
    return CandidateEvaluation(
        genome=Genome.from_dict(dict(selected["genome"])),
        validation_metrics=dict(selected["validation_metrics"]),
        primary_score=float(selected["primary_score"]),
        robustness_score=float(selected["robustness_score"]),
        overlap=float(selected["overlap"]),
        manufacturability_penalty=float(selected["manufacturability_penalty"]),
        cache_key=str(selected["cache_key"]),
        cache_hit=bool(selected.get("cache_hit", False)),
        test_metrics=dict(selected["test_metrics"]) if selected.get("test_metrics") else None,
    )


def export_candidate(
    result: Mapping[str, Any],
    out_path: str | Path,
    *,
    run_id: str | None = None,
    code_version: str = "workspace",
) -> Path:
    """Export a completed facade result as an inspectable candidate archive."""

    dataset = load_dataset(result["dataset_path"], **dict(result.get("dataset_load_config", {})))
    split_value = result["split"]
    split = DataSplit(
        train=np.asarray(split_value["train"], dtype=int),
        validation=np.asarray(split_value["validation"], dtype=int),
        test=np.asarray(split_value["test"], dtype=int),
        seed=int(split_value["seed"]),
        group_aware=bool(split_value["group_aware"]),
        strategy=str(split_value.get("strategy", "auto")),
    )
    task_value = dict(result["task"])
    task_value.pop("primary_metric", None)
    task = TaskSpec(
        **task_value,
        primary_metric=result["task"].get("primary_metric"),
    )
    evaluation = EvaluationConfig(**dict(result["evaluation_config"]))
    evolution_value = dict(result["evolution_config"])
    evolution_value["objective_priorities"] = tuple(evolution_value["objective_priorities"])
    evolution = EvolutionConfig(**evolution_value)
    constraint_value = dict(result["constraints"])
    constraint_value["forbidden_regions"] = tuple(
        tuple(item) for item in constraint_value["forbidden_regions"]
    )
    constraints = ConstraintConfig(**constraint_value)
    post_selection = result.get("post_selection") or {}
    return create_export(
        dataset,
        _candidate_from_result(result),
        task,
        split,
        evaluation,
        evolution,
        constraints,
        out_path,
        robustness=post_selection.get("robustness"),
        baselines=post_selection.get("baselines"),
        deployment_profile=post_selection.get("deployment_profile"),
        lineage={
            "generations": result.get("search", {}).get("generations", []),
            "selected": result.get("search", {}).get("selected"),
        },
        run_id=run_id,
        code_version=code_version,
    )
