"""Portable, inspectable ``.evolens.zip`` candidate export."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .constraints import ConstraintConfig
from .datasets import SpectralDataset
from .evaluation import CandidateEvaluation, EvaluationConfig
from .evolution import EvolutionConfig
from .provenance import dataset_manifest, runtime_manifest, split_manifest
from .sensor import response_matrix
from .splits import DataSplit
from .tasks import TaskSpec

_REQUIRED_FILES = {
    "sensor_spec.json",
    "response_curves.csv",
    "metrics.json",
    "robustness_report.json",
    "run_manifest.json",
    "model_card.md",
    "limitations.md",
    "calibration_example.py",
    "inference_example.py",
    "experiment_lineage.json",
    "README.md",
}


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def _response_csv(dataset: SpectralDataset, candidate: CandidateEvaluation) -> str:
    output = io.StringIO()
    unit = dataset.wavelength_metadata.unit or "unverified_unit"
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            f"wavelength_{unit}",
            *[f"channel_{index}" for index in range(candidate.genome.channel_count)],
        ]
    )
    responses = response_matrix(dataset.wavelengths, candidate.genome)
    for band, wave in enumerate(dataset.wavelengths):
        writer.writerow(
            [
                f"{wave:.10g}",
                *[f"{responses[index, band]:.12g}" for index in range(responses.shape[0])],
            ]
        )
    return output.getvalue()


def create_export(
    dataset: SpectralDataset,
    candidate: CandidateEvaluation,
    task: TaskSpec,
    split: DataSplit,
    evaluation: EvaluationConfig,
    evolution: EvolutionConfig,
    constraints: ConstraintConfig,
    output_path: str | Path,
    *,
    robustness: Mapping[str, Any] | None = None,
    lineage: Mapping[str, Any] | None = None,
    run_id: str | None = None,
    code_version: str = "workspace",
) -> Path:
    destination = Path(output_path).expanduser().resolve()
    if not destination.name.endswith(".evolens.zip"):
        destination = destination.with_name(destination.name.removesuffix(".zip") + ".evolens.zip")
    destination.parent.mkdir(parents=True, exist_ok=True)
    sensor_spec = {
        "schema": "evolens.sensor/v1",
        "kind": "candidate_virtual_spectral_sensor",
        "physical_validation_status": "not_performed",
        "genome": candidate.genome.to_dict(),
        "genome_hash": candidate.genome.stable_hash,
        "wavelength_metadata": dataset.wavelength_metadata.to_dict(),
        "constraints": constraints.to_dict(),
    }
    metrics = {
        "validation": candidate.validation_metrics,
        "held_out_test": candidate.test_metrics,
        "primary_metric": task.resolved_primary_metric,
        "selection_primary_score": candidate.primary_score,
        "robustness_objective": candidate.robustness_score,
        "overlap_objective": candidate.overlap,
        "manufacturability_proxy": candidate.manufacturability_penalty,
    }
    manifest = {
        "schema": "evolens.run-manifest/v1",
        "run_id": run_id,
        "exported_at": datetime.now(UTC).isoformat(),
        "code_version": code_version,
        "dataset": dataset_manifest(dataset),
        "split": split_manifest(split, task),
        "evaluation_config": evaluation.to_dict(),
        "evolution_config": evolution.to_dict(),
        "constraints": constraints.to_dict(),
        "runtime": runtime_manifest(),
        "claims_boundary": "Measured metrics apply to this dataset and split only.",
    }
    limitations = """# Limitations

This package describes a **candidate virtual spectral sensor**. Gaussian response
curves, overlap, bandwidth bounds, and manufacturability scores are simplified
engineering proxies. No physical fabrication, calibration, environmental testing,
certification, or optical-engineering review has been performed.

Metrics apply only to the recorded dataset, task, and held-out split. Dataset shift,
sample dependence, label error, and unrecorded acquisition conditions may change results.
"""
    model_card = f"""# Model card

- Task: `{task.task_type}` ({task.target_name})
- Estimator family: `{evaluation.estimator}`
- Candidate genome: `{candidate.genome.stable_hash}`
- Validation primary score: `{candidate.primary_score:.6g}`
- Held-out test recorded: `{candidate.test_metrics is not None}`

The fitted scikit-learn object is intentionally not embedded. Loading arbitrary pickle
artifacts is unsafe and version-fragile. Refit from the manifest and trusted source data.
"""
    calibration = """\
\"\"\"Illustrative calibration check; replace limits with reviewed instrument tolerances.\"\"\"
import json
from pathlib import Path

spec = json.loads(Path("sensor_spec.json").read_text())
for channel in spec["genome"]["channels"]:
    assert channel["fwhm"] > 0
print("Candidate schema loaded; physical calibration remains required.")
"""
    inference = """\
\"\"\"Safe response integration example; this does not load an executable model.\"\"\"
import numpy as np

curves = np.genfromtxt("response_curves.csv", delimiter=",", names=True)
wavelengths = curves[curves.dtype.names[0]]
responses = np.column_stack([curves[name] for name in curves.dtype.names[1:]])

def virtual_measurement(spectrum):
    spectrum = np.asarray(spectrum, dtype=float)
    if spectrum.shape != wavelengths.shape:
        raise ValueError("spectrum must match the exported wavelength grid")
    return np.trapezoid(spectrum[:, None] * responses, wavelengths, axis=0)
"""
    readme = """# EvoLens candidate export

This inspectable archive contains a versioned candidate genome, sampled response curves,
measured metrics, robustness results, and full run provenance. Start with
`sensor_spec.json` and `run_manifest.json`. This is not a manufactured or certified sensor.
"""
    contents = {
        "sensor_spec.json": _json(sensor_spec),
        "response_curves.csv": _response_csv(dataset, candidate),
        "metrics.json": _json(metrics),
        "robustness_report.json": _json(dict(robustness or {})),
        "run_manifest.json": _json(manifest),
        "model_card.md": model_card,
        "limitations.md": limitations,
        "calibration_example.py": calibration,
        "inference_example.py": inference,
        "experiment_lineage.json": _json(dict(lineage or {})),
        "README.md": readme,
    }
    if set(contents) != _REQUIRED_FILES:
        raise RuntimeError("export content contract is incomplete")
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(contents):
            archive.writestr(name, contents[name])
    return destination


def export_contents(path: str | Path) -> set[str]:
    with zipfile.ZipFile(path) as archive:
        return set(archive.namelist())
