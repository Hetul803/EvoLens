from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest
from evolens_engine.channel_count import recommend_channel_count
from evolens_engine.inference import load_model_bundle, transform_model_input
from evolens_engine.modeling import ComputeBudget, train_model
from evolens_engine.result_status import POLICY_VERSION, assess_result
from evolens_engine.sensor import numeric_checksum, transform_with_channels
from evolens_engine.splits import make_split
from evolens_engine.tasks import TaskSpec
from fastapi.testclient import TestClient
from sqlmodel import Session

from apps.api.database import engine
from apps.api.main import app
from apps.api.models import DatasetRecord, ModelExperimentRecord


def _classification_arrays(seed: int = 5601) -> tuple[np.ndarray, ...]:
    rng = np.random.default_rng(seed)
    wavelengths = np.linspace(430.0, 780.0, 16)
    groups = np.repeat(np.arange(18), 6)
    y = np.tile(np.array([0, 0, 0, 1, 1, 1]), 18)
    X = rng.normal(0.0, 0.08, (y.size, wavelengths.size))
    X += np.exp(-0.5 * ((wavelengths[None, :] - 535.0) / 24.0) ** 2) * y[:, None]
    X += np.exp(-0.5 * ((wavelengths[None, :] - 690.0) / 30.0) ** 2) * (1 - y[:, None])
    return X.astype(np.float32), wavelengths, y, groups


def _write_dataset(path: Path) -> tuple[np.ndarray, ...]:
    X, wavelengths, y, groups = _classification_arrays()
    np.savez_compressed(
        path,
        X=X,
        wavelengths=wavelengths,
        y=y,
        groups=groups,
        metadata=json.dumps(
            {
                "dataset_id": "linkage-fixture",
                "wavelength_units": "nm",
                "wavelength_metadata_type": "verified_fixture",
                "group_column": "site",
            },
            sort_keys=True,
        ),
    )
    return X, wavelengths, y, groups


def test_design_training_and_inference_use_identical_compact_measurements(
    tmp_path: Path,
) -> None:
    dataset_path = tmp_path / "linkage.npz"
    X, wavelengths, y, groups = _write_dataset(dataset_path)
    channels = [
        {"center": 520.0, "fwhm": 24.0, "exposure": 1.0},
        {"center": 610.0, "fwhm": 36.0, "exposure": 0.85},
        {"center": 705.0, "fwhm": 28.0, "exposure": 1.15},
    ]
    design_values, _, _ = transform_with_channels(X, wavelengths, channels, seed=77)
    task = TaskSpec(
        task_type="classification",
        target_index=0,
        target_name="target",
        target_labels=("0", "1"),
        primary_metric="balanced_accuracy",
    )
    from evolens_engine.datasets import load_dataset

    split = make_split(load_dataset(dataset_path), seed=77, strategy="auto", task=task)
    model_path = tmp_path / "selected-eye.joblib"
    trained = train_model(
        dataset_path,
        "logistic_regression",
        "classification",
        seed=77,
        preprocessing=["scaling"],
        budget=ComputeBudget(maximum_trials=2),
        output_path=model_path,
        split=split,
        sensor_channels=channels,
        input_mode="selected_virtual_sensor",
    )
    bundle = load_model_bundle(model_path)
    inference_values, compatibility = transform_model_input(
        bundle,
        X,
        wavelengths,
        approve_interpolation=False,
    )

    assert design_values.shape == (X.shape[0], len(channels))
    np.testing.assert_allclose(inference_values, design_values, rtol=0, atol=1e-12)
    assert trained["source_bands"] == wavelengths.size
    assert trained["input_dimensionality"] == len(channels)
    assert trained["transformed_input_checksum"] == numeric_checksum(design_values)
    assert bundle["transformed_input_checksum"] == trained["transformed_input_checksum"]
    assert compatibility["input_mode"] == "selected_virtual_sensor"
    assert compatibility["sensor_transform_applied"] is True


@pytest.mark.parametrize(
    ("expected", "validation", "test", "baselines", "verification"),
    [
        ("Not evaluated", None, None, [], {}),
        (
            "Failed verification",
            {"balanced_accuracy": 0.9},
            {"balanced_accuracy": 0.88},
            [],
            {"leakage_checks": {"status": "fail"}},
        ),
        (
            "Fragile",
            {"balanced_accuracy": 0.9344},
            {"balanced_accuracy": 0.7639},
            [
                {
                    "name": "evenly_spaced",
                    "test_metrics": {"balanced_accuracy": 0.8478},
                }
            ],
            {},
        ),
        (
            "Uncertain",
            {"balanced_accuracy": 0.84},
            {"balanced_accuracy": 0.82},
            [],
            {},
        ),
        (
            "Promising",
            {"balanced_accuracy": 0.88},
            {"balanced_accuracy": 0.81},
            [],
            {
                "repeated_seed_stability": {"standard_deviation": 0.06},
                "robustness": [{"degradation": 0.09}],
                "statistical_evidence": {
                    "held_out_bootstrap_95_percent_ci": {"lower": 0.72, "upper": 0.9}
                },
            },
        ),
        (
            "Strong evidence",
            {"balanced_accuracy": 0.9},
            {"balanced_accuracy": 0.88},
            [],
            {
                "repeated_seed_stability": {"standard_deviation": 0.01},
                "robustness": [{"degradation": 0.02}],
                "statistical_evidence": {
                    "held_out_bootstrap_95_percent_ci": {"lower": 0.82, "upper": 0.93}
                },
            },
        ),
    ],
)
def test_result_status_policy_is_deterministic(
    expected: str,
    validation: dict[str, float] | None,
    test: dict[str, float] | None,
    baselines: list[dict[str, object]],
    verification: dict[str, object],
) -> None:
    assessment = assess_result(
        task_type="classification",
        validation_metrics=validation,
        test_metrics=test,
        baselines=baselines,
        verification=verification,
    )
    assert assessment["policy_version"] == POLICY_VERSION
    assert assessment["status"] == expected
    assert (
        assess_result(
            task_type="classification",
            validation_metrics=validation,
            test_metrics=test,
            baselines=baselines,
            verification=verification,
        )
        == assessment
    )


def test_channel_count_policy_uses_smallest_noninferior_robust_design() -> None:
    evidence = [
        {
            "k": 2,
            "validation_scores": [0.82, 0.81, 0.83],
            "worst_robustness_degradation": 0.05,
            "spectral_redundancy": 0.10,
        },
        {
            "k": 3,
            "validation_scores": [0.90, 0.89, 0.91],
            "worst_robustness_degradation": 0.06,
            "spectral_redundancy": 0.20,
        },
        {
            "k": 4,
            "validation_scores": [0.905, 0.895, 0.915],
            "worst_robustness_degradation": 0.05,
            "spectral_redundancy": 0.30,
        },
        {
            "k": 5,
            "validation_scores": [0.93, 0.91, 0.92],
            "worst_robustness_degradation": 0.20,
            "spectral_redundancy": 0.55,
        },
    ]
    recommendation = recommend_channel_count(evidence, maximum_channels=4)
    assert recommendation["held_out_test_used"] is False
    assert recommendation["recommended_balance"] == 3
    assert recommendation["maximum_validated_performance"] == 4
    assert recommendation["smallest_acceptable_design"] == 3
    assert recommendation["k_results"][1]["statistically_noninferior"] is True
    assert recommendation == recommend_channel_count(evidence, maximum_channels=4)


def test_api_persists_one_exact_selected_eye_evidence_chain(tmp_path: Path) -> None:
    dataset_path = tmp_path / "api-linkage.npz"
    X, wavelengths, _, _ = _write_dataset(dataset_path)
    dataset_id = "api-linkage-fixture"

    with TestClient(app) as client:
        with Session(engine) as session:
            session.add(
                DatasetRecord(
                    id=dataset_id,
                    version="1",
                    display_name="Linkage fixture",
                    manifest_json=json.dumps(
                        {
                            "official_source": "local test fixture",
                            "license_name": "test-only",
                            "task_type": "classification",
                            "target_names": ["class 0", "class 1"],
                        }
                    ),
                    installed=True,
                    processed_path=str(dataset_path),
                )
            )
            session.commit()

        project_response = client.post(
            "/lab/projects",
            json={
                "name": "Immutable chain",
                "objective": "Classify a grouped spectral target.",
                "task_type": "classification",
                "dataset_id": dataset_id,
            },
        )
        assert project_response.status_code == 201
        project_id = project_response.json()["id"]

        simple_configuration = {
            "task_type": "classification",
            "maximum_hardware_channels": 5,
            "channel_count_strategy": "recommend",
            "priority": "robustness",
            "compute": "quick",
            "operating_variability": "high",
            "deployment_environment": "coastal field deployment",
            "spatial_information_allowed": False,
            "grouping_unit": "site",
            "manufacturing_preference": "minimal_overlap",
        }
        simple_plan = client.post(
            f"/lab/projects/{project_id}/simple-plan", json=simple_configuration
        )
        repeated_plan = client.post(
            f"/lab/projects/{project_id}/simple-plan", json=simple_configuration
        )
        assert simple_plan.status_code == 200
        assert repeated_plan.status_code == 200
        assert (
            simple_plan.json()["technical_plan_checksum"]
            == repeated_plan.json()["technical_plan_checksum"]
        )
        plan = simple_plan.json()["technical_plan"]
        assert plan["scientific_invariants"]["group_aware_split"] is True
        assert plan["scientific_invariants"]["held_out_test_sealed_until_freeze"] is True
        assert plan["channel_search"]["k_values"] == [2, 3, 4, 5]
        assert "wavelength_drift" in plan["robustness_tests"]
        assert simple_plan.json()["expert_reproducible"] is True

        design_response = client.post(
            "/lab/channels",
            json={
                "project_id": project_id,
                "dataset_id": dataset_id,
                "method": "sequential_forward",
                "task_type": "classification",
                "channels": 3,
                "seed": 91,
                "trials": 3,
                "budget": {
                    "epochs": 2,
                    "patience": 1,
                    "batch_size": 32,
                    "maximum_training_samples": 500,
                    "maximum_trials": 3,
                    "device": "cpu",
                },
            },
        )
        assert design_response.status_code == 201, design_response.text
        design = design_response.json()

        mismatch = client.post(
            "/lab/models/train",
            json={
                "project_id": project_id,
                "dataset_id": dataset_id,
                "model_name": "logistic_regression",
                "task_type": "regression",
                "input_mode": "selected_virtual_sensor",
                "sensor_design_id": design["id"],
            },
        )
        assert mismatch.status_code == 409

        comparison_response = client.post(
            "/lab/models/compare",
            json={
                "project_id": project_id,
                "dataset_id": dataset_id,
                "task_type": "classification",
                "input_mode": "selected_virtual_sensor",
                "sensor_design_id": design["id"],
                "include_full_spectrum_reference": True,
                "include_neural": False,
                "seed": 91,
                "budget": {
                    "epochs": 2,
                    "patience": 1,
                    "batch_size": 32,
                    "maximum_training_samples": 500,
                    "maximum_trials": 3,
                    "device": "cpu",
                },
            },
        )
        assert comparison_response.status_code == 201, comparison_response.text
        comparison = comparison_response.json()
        reference = comparison["full_spectrum_reference"]
        assert comparison["input_mode"] == "selected_virtual_sensor"
        assert comparison["sensor_design_id"] == design["id"]
        assert comparison["transformed_input_checksum"] == design["transformed_input_checksum"]
        assert comparison["input_dimensionality"] == 3
        assert comparison["source_bands"] == wavelengths.size
        assert reference["input_mode"] == "full_spectrum"
        assert reference["sensor_design_id"] is None
        assert comparison["split_version_id"] == reference["split_version_id"]

        verification_response = client.post(
            "/lab/verification",
            json={
                "project_id": project_id,
                "model_experiment_id": comparison["id"],
                "repeated_seeds": 2,
            },
        )
        assert verification_response.status_code == 201, verification_response.text
        verification = verification_response.json()
        assert verification["model_experiment_id"] == comparison["id"]
        assert verification["sensor_design_id"] == design["id"]
        assert verification["input_mode"] == "selected_virtual_sensor"

        inference_buffer = io.BytesIO()
        np.savez_compressed(inference_buffer, X=X[:12], wavelengths=wavelengths)
        inference_response = client.post(
            "/lab/inference",
            data={
                "project_id": project_id,
                "model_experiment_id": comparison["id"],
                "mapping_json": json.dumps(
                    {
                        "array_key": "inference.npz:X",
                        "axis_order": ["samples", "bands"],
                        "wavelength_array": "inference.npz:wavelengths",
                    }
                ),
                "approve_interpolation": "false",
            },
            files={
                "files": (
                    "inference.npz",
                    inference_buffer.getvalue(),
                    "application/octet-stream",
                )
            },
        )
        assert inference_response.status_code == 201, inference_response.text
        inference = inference_response.json()
        assert inference["sensor_design_id"] == design["id"]
        assert inference["compatibility"]["sensor_transform_applied"] is True
        assert inference["compatibility"]["selected_channels"] == 3

        export_response = client.post(
            "/lab/exports",
            json={
                "project_id": project_id,
                "model_experiment_id": comparison["id"],
                "verification_report_id": verification["id"],
                "inference_result_id": inference["id"],
            },
        )
        assert export_response.status_code == 201, export_response.text
        exported = export_response.json()
        download = client.get(exported["download_url"])
        assert download.status_code == 200
        with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
            names = set(archive.namelist())
            chain = json.loads(archive.read("evidence_chain.json"))
        assert {
            "evidence_chain.json",
            "sensor_design.json",
            "selected_eye_model.json",
            "full_spectrum_reference.json",
            "verification.json",
            "inference.json",
            "response_curves.csv",
            "limitations.md",
        }.issubset(names)
        assert chain["sensor_design_id"] == design["id"]
        assert chain["selected_eye_model_id"] == comparison["id"]
        assert chain["full_spectrum_reference_model_id"] == reference["id"]
        assert chain["verification_report_id"] == verification["id"]
        assert chain["inference_result_id"] == inference["id"]

        rehydrated = client.get(f"/lab/projects/{project_id}/aggregate")
        assert rehydrated.status_code == 200
        aggregate = rehydrated.json()
        assert aggregate["selected_sensor_design"]["id"] == design["id"]
        assert aggregate["selected_model"]["id"] == comparison["id"]
        assert aggregate["selected_verification"]["id"] == verification["id"]
        assert aggregate["latest_inference"]["id"] == inference["id"]
        assert aggregate["selected_export"]["id"] == exported["id"]
        assert aggregate["current_stage"] == "complete"

        forged_pointer = client.patch(
            f"/lab/projects/{project_id}",
            json={"settings": {"selected_model_id": "untrusted-pointer"}},
        )
        assert forged_pointer.status_code == 422

        with Session(engine) as session:
            legacy = ModelExperimentRecord(
                project_id=project_id,
                dataset_id=dataset_id,
                model_name="legacy",
                task_type="classification",
                status="completed",
                config_json="{}",
                code_version="legacy",
            )
            session.add(legacy)
            session.commit()
            legacy_id = legacy.id
        legacy_verification = client.post(
            "/lab/verification",
            json={
                "project_id": project_id,
                "model_experiment_id": legacy_id,
                "repeated_seeds": 2,
            },
        )
        assert legacy_verification.status_code == 409
        aggregate = client.get(f"/lab/projects/{project_id}").json()
        assert legacy_id in aggregate["legacy_unlinked"]["models"]
