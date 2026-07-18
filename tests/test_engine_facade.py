from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
from evolens_engine import export_candidate, initialize_demo, load_demo_artifact, run_evolution


def _write_tiny_real_format(path: Path) -> None:
    rng = np.random.default_rng(88)
    groups = np.repeat(np.arange(10), 5)
    wavelengths = np.linspace(1.0, 2.0, 24)
    latent = rng.normal(size=groups.size)
    X = latent[:, None] * np.exp(-(((wavelengths - 1.45) / 0.12) ** 2)) + rng.normal(
        0, 0.05, (groups.size, wavelengths.size)
    )
    np.savez_compressed(
        path,
        X=X,
        wavelengths=wavelengths,
        y=latent,
        groups=groups,
        metadata=np.asarray(
            json.dumps(
                {
                    "source": "unit-test fixture",
                    "license": "test-only",
                    "wavelength_status": "unverified",
                }
            )
        ),
    )


def test_serializable_facade_and_export(tmp_path: Path) -> None:
    dataset_path = tmp_path / "tiny.npz"
    _write_tiny_real_format(dataset_path)
    events = []
    result = run_evolution(
        dataset_path,
        {
            "profile": "quick",
            "channel_count": 3,
            "seed": 14,
            "evolution": {"population_size": 4, "generations": 1},
            "include_baselines": False,
            "include_robustness": False,
            "include_spatial": False,
        },
        progress_callback=events.append,
    )
    assert result["status"] == "completed"
    assert result["claims"]["wavelength_display_verified"] is False
    assert "wavelength_min_nm" not in result["dataset"]["summary"]
    assert result["post_selection"]["selected"]["test_metrics"]
    profile = result["post_selection"]["deployment_profile"]
    assert profile["channel_count"] == 3
    assert profile["serialized_model_size_bytes"] > 0
    assert profile["median_inference_latency"] > 0
    assert profile["p95_inference_latency"] >= profile["median_inference_latency"]
    assert profile["peak_memory_if_measurable"] is None
    assert "not a guarantee" in profile["benchmark_notice"]
    json.dumps(result, allow_nan=False)
    assert events[-1]["type"] == "completed"

    exported = export_candidate(result, tmp_path / "facade")
    assert exported.name.endswith(".evolens.zip")
    with zipfile.ZipFile(exported) as archive:
        assert "sensor_spec.json" in archive.namelist()
        assert len(archive.namelist()) == 20


def test_showcase_discovery_never_generates_data(tmp_path: Path) -> None:
    absent = initialize_demo(tmp_path)
    assert absent["status"] == "dataset_required"
    assert absent["generated"] is False
    artifact_path = tmp_path / "public-showcase.json"
    artifact_path.write_text(json.dumps({"schema": "evolens.showcase/v1", "measured": True}))
    loaded = load_demo_artifact(artifact_path)
    assert loaded["measured"] is True
    available = initialize_demo(tmp_path)
    assert available["status"] == "available"
    assert available["generated"] is False
