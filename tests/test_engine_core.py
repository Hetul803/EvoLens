from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
import pytest
from evolens_engine.baselines import evaluate_baselines
from evolens_engine.constraints import ConstraintConfig, repair_genome, violations
from evolens_engine.datasets import (
    DatasetValidationError,
    WavelengthMetadata,
    load_csv,
    load_npz,
    validate_dataset,
)
from evolens_engine.evaluation import (
    EvaluationCache,
    EvaluationConfig,
    evaluate_candidate,
    finalize_candidate,
)
from evolens_engine.evolution import (
    EvolutionConfig,
    crowding_distances,
    mutate,
    non_dominated_sort,
    run_search,
)
from evolens_engine.export import create_export, export_contents
from evolens_engine.genome import Channel, Genome
from evolens_engine.robustness import robustness_report
from evolens_engine.sensor import gaussian_response, integrate_spectra, response_matrix
from evolens_engine.splits import make_split
from evolens_engine.tasks import TaskSpec
from scipy.integrate import trapezoid


def tiny_regression_dataset(*, spatial: bool = False):
    rng = np.random.default_rng(123)
    groups = np.repeat(np.arange(12), 6)
    wavelengths = np.linspace(400.0, 900.0, 32)
    latent = rng.normal(size=groups.size) + groups * 0.015
    profiles = np.exp(-0.5 * ((wavelengths - 585.0) / 50.0) ** 2)
    X = 0.3 + latent[:, None] * profiles + rng.normal(0, 0.035, (groups.size, wavelengths.size))
    y = latent + rng.normal(0, 0.04, groups.size)
    kwargs = {}
    if spatial:
        kwargs["spatial_shape"] = (8, 9)
    return validate_dataset(
        X,
        wavelengths,
        y,
        groups=groups,
        wavelength_metadata=WavelengthMetadata("nm", "verified", "unit_test"),
        **kwargs,
    )


def tiny_classification_dataset():
    source = tiny_regression_dataset()
    labels = np.where(source.y > np.median(source.y), "high", "low")
    return validate_dataset(
        source.X,
        source.wavelengths,
        labels,
        groups=source.groups,
        wavelength_metadata=source.wavelength_metadata,
    )


def configs():
    constraints = ConstraintConfig(
        400,
        900,
        fwhm_min=20,
        fwhm_max=60,
        min_separation=35,
        max_pairwise_overlap=0.8,
        max_channels=5,
    )
    evaluation = EvaluationConfig(estimator="ridge", noise_level=0.02, seed=7)
    evolution = EvolutionConfig(
        population_size=6,
        generations=2,
        seed=9,
        min_channels=3,
        max_channels=3,
        center_mutation_scale=10,
        width_mutation_scale=4,
    )
    return constraints, evaluation, evolution


def test_npz_and_csv_validation_and_wavelength_status(tmp_path: Path) -> None:
    dataset = tiny_regression_dataset()
    npz = tmp_path / "valid.npz"
    np.savez_compressed(
        npz,
        X=dataset.X,
        wavelengths=dataset.wavelengths,
        y=dataset.y,
        groups=dataset.groups,
        metadata=np.asarray(json.dumps({"wavelength_unit": "nm", "wavelength_status": "verified"})),
    )
    loaded = load_npz(npz)
    assert loaded.wavelength_metadata.can_display_nm
    assert loaded.summary()["wavelength_min_nm"] == 400

    csv_path = tmp_path / "valid.csv"
    columns = ["target", "group_id", *[f"wl_{wave:.3f}" for wave in dataset.wavelengths]]
    rows = np.column_stack([dataset.y, dataset.groups, dataset.X])
    np.savetxt(csv_path, rows, delimiter=",", header=",".join(columns), comments="")
    csv_loaded = load_csv(csv_path, target_column="target", group_column="group_id")
    assert csv_loaded.n_samples == dataset.n_samples
    assert csv_loaded.wavelength_metadata.status == "declared"

    with pytest.raises(DatasetValidationError, match="strictly increasing"):
        validate_dataset(dataset.X, dataset.wavelengths[::-1], dataset.y)
    with pytest.raises(DatasetValidationError, match="non-finite"):
        validate_dataset(
            np.where(np.arange(dataset.X.size).reshape(dataset.X.shape) == 0, np.nan, dataset.X),
            dataset.wavelengths,
            dataset.y,
        )


def test_gaussian_response_and_constant_spectrum_integration() -> None:
    waves = np.linspace(400, 800, 801)
    channel = Channel(600, 40)
    response = gaussian_response(waves, channel)
    assert trapezoid(response, waves) == pytest.approx(1.0, abs=1e-12)
    genome = Genome((channel,), (400, 800))
    features = integrate_spectra(np.full((4, waves.size), 3.25), waves, genome)
    assert features == pytest.approx(np.full((4, 1), 3.25), abs=1e-10)
    assert response_matrix(waves, genome).shape == (1, waves.size)


def test_canonical_genome_hash_and_constraint_repair() -> None:
    first = Genome((Channel(720, 40), Channel(500, 30)), (400, 900), seed=2)
    second = Genome((Channel(500, 30), Channel(720, 40)), (400, 900), seed=2)
    assert first.canonical() == second.canonical()
    assert first.stable_hash == second.stable_hash
    constraints = ConstraintConfig(
        400,
        900,
        fwhm_min=15,
        fwhm_max=50,
        min_separation=40,
        max_pairwise_overlap=0.75,
        max_channels=3,
        exposure_budget=2.0,
        forbidden_regions=((600, 650),),
    )
    invalid = Genome(
        (Channel(390, 80, 2), Channel(620, 5, 2), Channel(630, 30, 2), Channel(850, 30)),
        (300, 1000),
    )
    repaired = repair_genome(invalid, constraints)
    assert repaired.channel_count == 3
    assert not violations(repaired, constraints)
    assert sum(item.exposure for item in repaired.channels) == pytest.approx(2.0)


def test_non_dominated_sort_and_crowding_distance() -> None:
    vectors = [(1.0, 4.0), (2.0, 2.0), (4.0, 1.0), (3.0, 4.0)]
    fronts = non_dominated_sort(vectors)
    assert set(fronts[0]) == {0, 1, 2}
    assert fronts[1] == [3]
    distance = crowding_distances(vectors, fronts[0])
    assert np.isinf(distance[0]) and np.isinf(distance[2])
    assert distance[1] > 0


def test_group_stratified_and_spatial_splits_are_isolated() -> None:
    classification = tiny_classification_dataset()
    split = make_split(
        classification,
        seed=11,
        strategy="group_stratified",
        task=TaskSpec("classification"),
    )
    group_sets = [
        set(classification.groups[index]) for index in (split.train, split.validation, split.test)
    ]
    assert not group_sets[0] & group_sets[1]
    assert not group_sets[0] & group_sets[2]
    assert not group_sets[1] & group_sets[2]

    spatial = tiny_regression_dataset(spatial=True)
    spatial_no_groups = validate_dataset(
        spatial.X,
        spatial.wavelengths,
        spatial.y,
        spatial_shape=spatial.spatial_shape,
    )
    block_split = make_split(
        spatial_no_groups, strategy="spatial_block", spatial_block_shape=(2, 3)
    )
    assert (
        len(np.concatenate([block_split.train, block_split.validation, block_split.test]))
        == spatial.n_samples
    )


def test_metadata_prescribed_scene_split_is_exact() -> None:
    dataset = tiny_regression_dataset()
    prescribed = {
        "0": "test",
        "1": "validation",
        **{str(index): "train" for index in range(2, 12)},
    }
    with_metadata = validate_dataset(
        dataset.X,
        dataset.wavelengths,
        dataset.y,
        groups=dataset.groups.astype("U"),
        metadata={"scene_splits": prescribed},
    )
    split = make_split(with_metadata, strategy="auto", seed=999)
    assert split.strategy == "metadata_prescribed"
    assert set(with_metadata.groups[split.test]) == {"0"}
    assert set(with_metadata.groups[split.validation]) == {"1"}
    assert set(with_metadata.groups[split.train]) == set(str(index) for index in range(2, 12))


def test_group_stratified_regression_is_deterministic_isolated_and_nonempty() -> None:
    dataset = tiny_regression_dataset()
    task = TaskSpec("regression")
    first = make_split(dataset, seed=313, strategy="group_stratified", task=task)
    second = make_split(dataset, seed=313, strategy="group_stratified", task=task)

    assert np.array_equal(first.train, second.train)
    assert np.array_equal(first.validation, second.validation)
    assert np.array_equal(first.test, second.test)
    assert first.selection_context_id == second.selection_context_id
    assert all(partition.size > 0 for partition in (first.train, first.validation, first.test))

    group_sets = [
        set(dataset.groups[partition]) for partition in (first.train, first.validation, first.test)
    ]
    assert not group_sets[0] & group_sets[1]
    assert not group_sets[0] & group_sets[2]
    assert not group_sets[1] & group_sets[2]
    assert set.union(*group_sets) == set(dataset.groups)


def test_facade_accepts_group_stratified_regression(tmp_path: Path) -> None:
    dataset = tiny_regression_dataset()
    path = tmp_path / "grouped-regression.npz"
    np.savez_compressed(
        path,
        X=dataset.X,
        wavelengths=dataset.wavelengths,
        y=dataset.y,
        groups=dataset.groups,
        metadata=np.asarray(
            json.dumps(
                {
                    "task_type": "regression",
                    "target": "measured_target",
                    "wavelength_status": "unverified",
                }
            )
        ),
    )
    from evolens_engine import run_evolution

    result = run_evolution(
        path,
        {
            "split": {"strategy": "group_stratified", "seed": 313},
            "evolution": {"population_size": 4, "generations": 1},
            "channel_count": 3,
            "include_baselines": False,
            "include_robustness": False,
            "include_spatial": False,
        },
    )
    assert result["status"] == "completed"
    assert result["split"]["strategy"] == "group_stratified"
    assert result["task"]["task_type"] == "regression"


def test_selection_cache_ignores_held_out_test_values() -> None:
    dataset = tiny_regression_dataset()
    split = make_split(dataset, seed=3, strategy="group")
    constraints, evaluation, _ = configs()
    genome = repair_genome(
        Genome(
            (Channel(470, 30), Channel(585, 35), Channel(760, 30)),
            (400, 900),
            seed=4,
        ),
        constraints,
    )
    cache = EvaluationCache()
    first = evaluate_candidate(
        dataset, split, TaskSpec("regression"), genome, constraints, evaluation, cache=cache
    )
    second = evaluate_candidate(
        dataset, split, TaskSpec("regression"), genome, constraints, evaluation, cache=cache
    )
    assert second.cache_hit
    assert cache.hits == 1 and len(cache) == 1

    changed_y = dataset.y.copy()
    changed_y[split.test] += 1000
    changed = validate_dataset(
        dataset.X,
        dataset.wavelengths,
        changed_y,
        groups=dataset.groups,
        wavelength_metadata=dataset.wavelength_metadata,
    )
    third = evaluate_candidate(
        changed, split, TaskSpec("regression"), genome, constraints, evaluation, cache=cache
    )
    assert third.cache_hit
    assert third.cache_key == first.cache_key
    assert third.validation_metrics == first.validation_metrics


def test_mutation_bounds_and_deterministic_reproduction() -> None:
    dataset = tiny_regression_dataset()
    split = make_split(dataset, seed=5, strategy="group")
    constraints, evaluation, evolution = configs()
    base = Genome(
        (Channel(470, 30), Channel(600, 30), Channel(760, 30)),
        (400, 900),
    )
    mutated = mutate(base, np.random.default_rng(2), evolution, constraints)
    assert not violations(mutated, constraints)

    first = run_search(dataset, split, TaskSpec("regression"), constraints, evolution, evaluation)
    second = run_search(dataset, split, TaskSpec("regression"), constraints, evolution, evaluation)
    assert first.selected.genome.stable_hash == second.selected.genome.stable_hash
    assert first.selected.evaluation.primary_score == pytest.approx(
        second.selected.evaluation.primary_score
    )
    assert first.generations == second.generations


def test_classification_search_and_cancellation() -> None:
    dataset = tiny_classification_dataset()
    split = make_split(
        dataset, seed=7, strategy="group_stratified", task=TaskSpec("classification")
    )
    constraints, evaluation, evolution = configs()
    events = []
    result = run_search(
        dataset,
        split,
        TaskSpec("classification"),
        constraints,
        evolution,
        evaluation,
        progress_callback=events.append,
        cancel_event=lambda: len(events) >= 1,
    )
    assert result.cancelled
    assert events[-1]["type"] == "cancelled"
    assert "balanced_accuracy" in result.selected.evaluation.validation_metrics
    class_count = int(np.unique(dataset.y).size)
    assert len(result.selected.evaluation.validation_metrics["per_class"]) == class_count
    assert np.asarray(result.selected.evaluation.validation_metrics["confusion_matrix"]).shape == (
        class_count,
        class_count,
    )

    baselines = evaluate_baselines(
        dataset,
        split,
        TaskSpec("classification"),
        constraints,
        evaluation,
        channel_count=4,
        random_repeats=1,
    )
    assert "rgb_like" in {item.kind for item in baselines}


def test_baseline_robustness_and_export_contract(tmp_path: Path) -> None:
    dataset = tiny_regression_dataset()
    split = make_split(dataset, seed=5, strategy="group")
    constraints, evaluation, evolution = configs()
    search = run_search(dataset, split, TaskSpec("regression"), constraints, evolution, evaluation)
    assert search.selected.evaluation is not None
    selected, _ = finalize_candidate(
        dataset, split, TaskSpec("regression"), search.selected.evaluation, evaluation
    )
    baselines = evaluate_baselines(
        dataset,
        split,
        TaskSpec("regression"),
        constraints,
        evaluation,
        channel_count=3,
        evolved_genome=selected.genome,
        random_repeats=2,
    )
    assert {item.kind for item in baselines} >= {
        "full_spectrum",
        "evenly_spaced",
        "random_repeated",
        "evolved",
    }
    evolved = next(item for item in baselines if item.kind == "evolved")
    assert evolved.test_metrics == selected.test_metrics

    first_report = robustness_report(
        dataset,
        split,
        TaskSpec("regression"),
        selected.genome,
        evaluation,
        trials=2,
        training_seeds=(3, 4),
    )
    second_report = robustness_report(
        dataset,
        split,
        TaskSpec("regression"),
        selected.genome,
        evaluation,
        trials=2,
        training_seeds=(3, 4),
    )
    assert first_report == second_report
    assert len(first_report["channel_ablation"]) == 3

    destination = create_export(
        dataset,
        selected,
        TaskSpec("regression"),
        split,
        evaluation,
        evolution,
        constraints,
        tmp_path / "candidate.zip",
        robustness=first_report,
        lineage={"parents": []},
    )
    expected = {
        "sensor_spec.json",
        "task_spec.json",
        "dataset_manifest.json",
        "dataset_citation.txt",
        "data_provenance.json",
        "response_curves.csv",
        "metrics_validation.json",
        "metrics_test.json",
        "baseline_comparison.json",
        "robustness_report.json",
        "split_manifest.json",
        "preprocessing_manifest.json",
        "deployment_profile.json",
        "run_manifest.json",
        "model_card.md",
        "limitations.md",
        "calibration_example.py",
        "inference_example.py",
        "experiment_lineage.json",
        "README.md",
    }
    assert export_contents(destination) == expected
    with zipfile.ZipFile(destination) as archive:
        manifest = json.loads(archive.read("run_manifest.json"))
    assert manifest["split"]["selection_policy"].startswith("train fitting")
    assert manifest["dataset"]["private_data_included"] is False
