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
    baselines: list[Mapping[str, Any]] | None = None,
    deployment_profile: Mapping[str, Any] | None = None,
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
    validation_metrics = {
        "partition": "validation",
        "selection_role": "candidate ranking and Pareto selection",
        "metrics": candidate.validation_metrics,
        "primary_metric": task.resolved_primary_metric,
        "selection_primary_score": candidate.primary_score,
        "robustness_objective": candidate.robustness_score,
        "overlap_objective": candidate.overlap,
        "manufacturability_proxy": candidate.manufacturability_penalty,
    }
    test_metrics = {
        "partition": "held_out_test",
        "selection_role": "opened only after candidate selection was frozen",
        "metrics": candidate.test_metrics,
    }
    dataset_record = dataset_manifest(dataset)
    split_record = split_manifest(split, task)
    preprocessing = dict(dataset.metadata)
    data_provenance = {
        "source": dataset_record["declared_source"],
        "citation": dataset_record["declared_citation"],
        "license": dataset_record["declared_license"],
        "prepared_derivative": {
            "filename": dataset_record["source_filename"],
            "sha256": dataset_record["source_file_sha256"],
        },
        "raw_source_files": preprocessing.get("raw_files", {}),
        "source_dataset_embedded": False,
        "private_data_embedded": False,
    }
    manifest = {
        "schema": "evolens.run-manifest/v1",
        "run_id": run_id,
        "exported_at": datetime.now(UTC).isoformat(),
        "code_version": code_version,
        "dataset": dataset_record,
        "task": task.to_dict(),
        "split": split_record,
        "evaluation_config": evaluation.to_dict(),
        "evolution_config": evolution.to_dict(),
        "constraints": constraints.to_dict(),
        "runtime": runtime_manifest(),
        "artifact_files": sorted(_REQUIRED_FILES),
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
    model_size = (deployment_profile or {}).get("serialized_model_size_bytes", "not measured")
    model_card = f"""# Model card

- Task: `{task.task_type}` ({task.target_name})
- Estimator family: `{evaluation.estimator}`
- Candidate genome: `{candidate.genome.stable_hash}`
- Validation primary score: `{candidate.primary_score:.6g}`
- Held-out test recorded: `{candidate.test_metrics is not None}`
- Local model size: `{model_size}` bytes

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
separate validation/test metrics, baselines, robustness results, local deployment
measurements, and full run provenance. Start with `sensor_spec.json`,
`dataset_manifest.json`, and `run_manifest.json`. This is not a manufactured or certified
sensor. No source dataset or executable fitted model is embedded.
"""
    contents = {
        "sensor_spec.json": _json(sensor_spec),
        "task_spec.json": _json(task.to_dict()),
        "dataset_manifest.json": _json(dataset_record),
        "dataset_citation.txt": str(dataset_record.get("declared_citation") or "Not declared")
        + "\n",
        "data_provenance.json": _json(data_provenance),
        "response_curves.csv": _response_csv(dataset, candidate),
        "metrics_validation.json": _json(validation_metrics),
        "metrics_test.json": _json(test_metrics),
        "baseline_comparison.json": _json({"baselines": list(baselines or [])}),
        "robustness_report.json": _json(dict(robustness or {})),
        "split_manifest.json": _json(split_record),
        "preprocessing_manifest.json": _json(preprocessing),
        "deployment_profile.json": _json(dict(deployment_profile or {})),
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
