"""EvoLens local laboratory API.

The API keeps run configuration and measured evidence in SQLite while the
numerical engine remains a deterministic, filesystem-independent package.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import zipfile
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Any
from uuid import uuid4

import numpy as np
from evolens_engine.datasets import DatasetValidationError, load_dataset
from evolens_engine.demo import export_candidate, load_demo_artifact, run_evolution
from evolens_engine.evaluation import EvaluationConfig, fit_and_measure
from evolens_engine.genome import Genome
from evolens_engine.registry import load_dataset_manifest
from evolens_engine.result_status import assess_result
from evolens_engine.sensor import integrate_spectra
from evolens_engine.splits import DataSplit
from evolens_engine.tasks import TaskSpec, infer_task
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session, col, select

from apps.api.database import engine as database_engine
from apps.api.database import initialize_database, session_dependency
from apps.api.lab import router as lab_router
from apps.api.models import (
    AuditEventRecord,
    DatasetRecord,
    ExportedPackageRecord,
    GenerationRecord,
    ProjectRecord,
    RunRecord,
    ScientistProposalRecord,
    now,
)
from apps.api.schemas import ProjectCreateRequest, ScientistEvidenceRequest
from apps.api.scientist import (
    ProposalEnvelope,
    ScientificProposal,
    create_proposal,
    interpret_result,
)

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_DIR = ROOT / "datasets" / "manifests"
SHOWCASE_DIR = ROOT / "data" / "showcases"
UPLOAD_DIR = ROOT / ".evolens" / "uploads"
EXPORT_DIR = ROOT / "exports"
MAX_UPLOAD_BYTES = int(os.getenv("EVOLENS_MAX_UPLOAD_BYTES", str(100 * 1024 * 1024)))
PRODUCT_VERSION = "0.1.0"

DATASET_ALIASES = {
    "hypso1": "hypso1-sea-land-cloud",
    "ossl": "ossl-icraf-isric-visnir",
}
SHOWCASE_PATHS = {
    "hypso1-sea-land-cloud": SHOWCASE_DIR / "hypso1-sea-land-cloud-v1.npz",
    "ossl-icraf-isric-visnir": SHOWCASE_DIR / "ossl-icraf-isric-visnir-v1.npz",
    "indian-pines": ROOT / "data" / "processed" / "indian-pines-v1.npz",
}
ARTIFACT_PATHS = {
    "hypso1-sea-land-cloud": SHOWCASE_DIR / "hypso1-sea-land-cloud-showcase.json",
    "ossl-icraf-isric-visnir": SHOWCASE_DIR / "ossl-icraf-isric-visnir-showcase.json",
}

_cancel_events: dict[str, Event] = {}
_worker_lock = Lock()


class ReferenceInitializeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str


class RunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    project_id: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class ScientistCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    evidence: dict[str, Any] = Field(default_factory=dict)


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _decode(value: str | None, default: Any = None) -> Any:
    if value is None:
        return default
    return json.loads(value)


def _code_version() -> str:
    configured = os.getenv("EVOLENS_CODE_VERSION")
    if configured:
        return configured
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "workspace"


def _manifest_files() -> list[Path]:
    return sorted(MANIFEST_DIR.glob("*.json"))


def _read_manifest(path: Path) -> dict[str, Any]:
    try:
        value = load_dataset_manifest(path).model_dump(mode="json")
    except (OSError, ValueError) as error:
        raise RuntimeError(f"invalid dataset manifest: {path.name}") from error
    return value


def _resolve_dataset_id(value: str) -> str:
    return DATASET_ALIASES.get(value, value)


def _showcase_path(dataset_id: str) -> Path:
    resolved = _resolve_dataset_id(dataset_id)
    path = SHOWCASE_PATHS.get(resolved)
    if path is None or not path.is_file():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"The prepared public derivative for {resolved!r} is not installed.",
        )
    return path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _record_load_kwargs(record: DatasetRecord) -> dict[str, Any]:
    """Recover the validated loader contract persisted with a dataset record."""

    manifest = _decode(record.manifest_json, {})
    return {
        "target_column": str(manifest.get("target_column", "target")),
        "group_column": manifest.get("group_column", "group_id"),
        "sample_id_column": manifest.get("sample_id_column"),
        "max_bytes": MAX_UPLOAD_BYTES,
    }


def _sync_registry() -> None:
    with Session(database_engine) as session:
        for path in _manifest_files():
            manifest = _read_manifest(path)
            dataset_id = str(manifest["id"])
            existing = session.get(DatasetRecord, dataset_id)
            processed = SHOWCASE_PATHS.get(dataset_id)
            installed = bool(processed and processed.is_file())
            processed_path = str(processed) if installed and processed else None
            # Prepared showcase derivatives are immutable for a manifest version.  Reuse
            # their persisted digest on ordinary startups so launching the API does not
            # repeatedly stream multi-megabyte scientific artifacts from cloud-backed
            # workspaces.  Preparation/upload paths still compute a fresh digest.
            checksum = None
            if installed and processed:
                checksum = (
                    existing.checksum
                    if existing is not None
                    and existing.version == str(manifest["version"])
                    and existing.processed_path == processed_path
                    and existing.checksum
                    else _sha256(processed)
                )
            values = {
                "version": str(manifest["version"]),
                "display_name": str(manifest.get("display_name", dataset_id)),
                "manifest_json": _json(manifest),
                "installed": installed,
                "processed_path": processed_path,
                "checksum": checksum,
                "updated_at": now(),
            }
            if existing is None:
                session.add(DatasetRecord(id=dataset_id, **values))
            else:
                for key, item in values.items():
                    setattr(existing, key, item)
                session.add(existing)
        session.commit()


def _dataset_summary(record: DatasetRecord) -> dict[str, Any]:
    manifest = _decode(record.manifest_json, {})
    targets = list(manifest.get("target_names") or [])
    target_display = (
        " / ".join(str(item) for item in targets)
        if manifest.get("task_type") == "classification"
        else str(targets[0])
        if targets
        else None
    )
    summary: dict[str, Any] = {
        "id": record.id,
        "name": record.display_name,
        "version": record.version,
        "description": manifest.get("description"),
        "task_type": manifest.get("task_type"),
        "target": target_display,
        "source": manifest.get("official_source"),
        "provenance": manifest.get("attribution_text"),
        "license": manifest.get("license_name"),
        "commercial_use_status": manifest.get("commercial_use_status"),
        "installed": record.installed,
        "checksum_sha256": record.checksum,
        "number_of_bands": manifest.get("number_of_bands"),
        "hardware_readiness_grade": manifest.get("hardware_readiness_grade"),
        "public_reference": bool(
            manifest.get("public_reference", manifest.get("judge_showcase", False))
        ),
    }
    availability: dict[str, Any]
    if not record.installed or not record.processed_path:
        availability = {
            "status": "not_installed",
            "ready": False,
            "explanation": "Prepare this public dataset before running an experiment.",
            "technical_reason": "No prepared derivative is registered.",
            "recovery_action": f"make dataset-prepare DATASET={record.id}",
            "other_datasets_remain_usable": True,
        }
    else:
        path = Path(record.processed_path)
        try:
            stat_result = path.stat()
            if stat_result.st_size > 0 and stat_result.st_blocks == 0:
                raise OSError("file bytes are unavailable locally (dataless placeholder)")
            if not path.is_file():
                raise FileNotFoundError(path)
            dataset = load_dataset(path, **_record_load_kwargs(record))
            loaded = dataset.summary()
            actual_checksum = _sha256(path)
            if record.checksum and actual_checksum != record.checksum:
                availability = {
                    "status": "checksum_mismatch",
                    "ready": False,
                    "explanation": "The local dataset artifact no longer matches its record.",
                    "technical_reason": (
                        f"Expected {record.checksum}; measured {actual_checksum}."
                    ),
                    "recovery_action": f"make dataset-prepare DATASET={record.id}",
                    "other_datasets_remain_usable": True,
                }
            else:
                availability = {
                    "status": "ready",
                    "ready": True,
                    "explanation": "The prepared dataset is available and validated.",
                    "technical_reason": None,
                    "recovery_action": None,
                    "other_datasets_remain_usable": True,
                }
                summary.update(
                    {
                        "samples": loaded["samples"],
                        "bands": loaded["bands"],
                        "groups": loaded["groups"],
                        "wavelength_min": loaded["wavelength_min"],
                        "wavelength_max": loaded["wavelength_max"],
                        "wavelength_metadata": loaded["wavelength_metadata"],
                    }
                )
        except FileNotFoundError:
            availability = {
                "status": "unavailable",
                "ready": False,
                "explanation": (
                    "The local dataset artifact is unavailable. Restore or prepare it before "
                    "running this reference experiment."
                ),
                "technical_reason": "The registered artifact path does not exist.",
                "recovery_action": f"make dataset-prepare DATASET={record.id}",
                "other_datasets_remain_usable": True,
            }
        except OSError as error:
            availability = {
                "status": "unavailable",
                "ready": False,
                "explanation": (
                    "The local dataset artifact is unavailable. Restore or prepare it before "
                    "running this reference experiment."
                ),
                "technical_reason": str(error),
                "recovery_action": f"make dataset-prepare DATASET={record.id}",
                "other_datasets_remain_usable": True,
            }
        except (DatasetValidationError, ValueError, zipfile.BadZipFile) as error:
            availability = {
                "status": "corrupt",
                "ready": False,
                "explanation": "The prepared dataset failed scientific container validation.",
                "technical_reason": str(error),
                "recovery_action": f"make dataset-prepare DATASET={record.id}",
                "other_datasets_remain_usable": True,
            }
    summary["availability"] = availability
    return summary


def _task_for(dataset_id: str, manifest: Mapping[str, Any]) -> dict[str, Any]:
    if dataset_id == "hypso1-sea-land-cloud":
        return {
            "task_type": "classification",
            "target_index": 0,
            "target_name": "sea / land / cloud",
            "target_labels": ["sea", "land", "cloud"],
            "primary_metric": "balanced_accuracy",
        }
    task_type = str(manifest.get("task_type", "regression"))
    target_names = list(manifest.get("target_names") or [])
    return {
        "task_type": task_type,
        "target_index": 0,
        "target_name": (
            str(target_names[0]) if target_names else "soil organic carbon (weight percent)"
        ),
        "target_labels": list(manifest.get("target_labels") or []),
        "primary_metric": "balanced_accuracy" if task_type == "classification" else "r2",
    }


def _engine_config(
    dataset_id: str,
    value: Mapping[str, Any],
    *,
    processed_path: str | Path,
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    channel_mode = str(value.get("channelMode", value.get("channel_mode", "fixed")))
    channel_count = int(value.get("channels", value.get("channel_count", 4)))
    minimum = int(value.get("minChannels", value.get("min_channels", channel_count)))
    maximum = int(value.get("maxChannels", value.get("max_channels", channel_count)))
    seed = int(value.get("seed", 5600))
    population = int(value.get("population", value.get("population_size", 8)))
    generations = int(value.get("generations", 3))
    if not 4 <= population <= 100 or not 1 <= generations <= 50:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid compute envelope")
    if channel_mode == "variable" and not 1 <= minimum <= maximum <= 12:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid channel bounds")
    if channel_mode != "variable":
        minimum = maximum = channel_count
    load_config = {
        "target_column": str(manifest.get("target_column", "target")),
        "group_column": manifest.get("group_column", "group_id"),
        "sample_id_column": manifest.get("sample_id_column"),
        "max_bytes": MAX_UPLOAD_BYTES,
    }
    dataset = load_dataset(processed_path, **load_config)
    span = float(dataset.wavelengths[-1] - dataset.wavelengths[0])
    estimator = str(value.get("estimator", "extra_trees"))
    if estimator not in {"ridge", "extra_trees"}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid estimator")
    preferred_split = str(manifest.get("split_strategy", "auto"))
    split: dict[str, Any]
    if dataset_id == "hypso1-sea-land-cloud":
        split = {
            "strategy": "metadata_prescribed",
            "seed": seed,
        }
    elif dataset.groups is not None and preferred_split != "random":
        split = {
            "strategy": "group_stratified",
            "validation_fraction": 0.2,
            "test_fraction": 0.2,
            "seed": seed,
        }
    else:
        split = {
            "strategy": "random",
            "validation_fraction": 0.2,
            "test_fraction": 0.2,
            "seed": seed,
            "warning": (
                "User explicitly requested a sample-level random fallback; supplied groups "
                "are not used."
                if dataset.groups is not None
                else "No group IDs were supplied; sample-level isolation is used."
            ),
        }
    return {
        **load_config,
        "task": _task_for(dataset_id, manifest),
        "split": split,
        "channel_count": channel_count,
        "min_channels": minimum,
        "max_channels": maximum,
        "variable_channels": channel_mode == "variable",
        "seed": seed,
        "profile": "quick",
        "constraints": {
            "fwhm_min": float(value.get("minFwhm", value.get("fwhm_min", span * 0.015))),
            "fwhm_max": float(value.get("maxFwhm", value.get("fwhm_max", span * 0.12))),
            "min_separation": max(1.0, span * 0.012),
            "max_pairwise_overlap": 0.8,
            "max_channels": 12,
        },
        "evaluation": {
            "estimator": estimator,
            "noise_level": float(value.get("noise", value.get("noise_level", 0.02))),
            "seed": seed,
        },
        "evolution": {
            "population_size": population,
            "generations": generations,
            "seed": seed,
            "min_channels": minimum,
            "max_channels": maximum,
            "variable_channels": channel_mode == "variable",
        },
        "include_baselines": bool(value.get("include_baselines", True)),
        "include_robustness": bool(value.get("include_robustness", True)),
        "include_spatial": bool(value.get("include_spatial", True)),
        "robustness_trials": int(value.get("robustness_trials", 3)),
        "random_baseline_repeats": int(value.get("random_baseline_repeats", 3)),
    }


def _candidate_payload(
    item: Mapping[str, Any], *, candidate_id: str, selected: bool
) -> dict[str, Any]:
    evaluation_value = item.get("evaluation")
    evaluation: Mapping[str, Any] = (
        evaluation_value if isinstance(evaluation_value, Mapping) else item
    )
    genome = evaluation.get("genome", item.get("genome", {}))
    rank_value = item.get("rank")
    result = {
        "id": candidate_id,
        "rank": int(rank_value) + 1 if rank_value is not None else 1,
        "selected": selected,
        "genome": genome,
        "genome_hash": evaluation.get("genome_hash", item.get("genome_hash")),
        "validation_metrics": dict(evaluation.get("validation_metrics", {})),
        "test_metrics": evaluation.get("test_metrics") if selected else None,
        "overlap": evaluation.get("overlap", 0.0),
        "manufacturing_penalty": evaluation.get("manufacturability_penalty", 0.0),
        "parents": list(item.get("parents", [])),
        "mutation": item.get("operation", "selected on validation-only Pareto policy"),
    }
    result["validation_metrics"]["robustness"] = evaluation.get("robustness_score")
    return result


def _frontend_config(result: Mapping[str, Any]) -> dict[str, Any]:
    evolution = dict(result.get("evolution_config", {}))
    evaluation = dict(result.get("evaluation_config", {}))
    constraints = dict(result.get("constraints", {}))
    return {
        "channelMode": "variable" if evolution.get("variable_channels") else "fixed",
        "channels": int(evolution.get("max_channels", 4)),
        "minChannels": int(evolution.get("min_channels", 4)),
        "maxChannels": int(evolution.get("max_channels", 4)),
        "population": int(evolution.get("population_size", 8)),
        "generations": int(evolution.get("generations", 3)),
        "seed": int(evolution.get("seed", 0)),
        "noise": float(evaluation.get("noise_level", 0.0)),
        "minFwhm": float(constraints.get("fwhm_min", 0.0)),
        "maxFwhm": float(constraints.get("fwhm_max", 0.0)),
        "estimator": str(evaluation.get("estimator", "extra_trees")),
    }


def _result_payload(result: Mapping[str, Any]) -> dict[str, Any]:
    search = dict(result.get("search", {}))
    post = result.get("post_selection") or {}
    selected = post.get("selected")
    candidates: list[dict[str, Any]] = []
    selected_hash = selected.get("genome_hash") if isinstance(selected, Mapping) else None
    if isinstance(selected, Mapping):
        candidates.append(_candidate_payload(selected, candidate_id="selected-eye", selected=True))
    for index, item in enumerate(search.get("pareto_front", [])):
        if not isinstance(item, Mapping) or item.get("genome_hash") == selected_hash:
            continue
        candidates.append(
            _candidate_payload(item, candidate_id=f"pareto-{index + 1}", selected=False)
        )
    generations = []
    for item in search.get("generations", []):
        generations.append(
            {
                **item,
                "evaluated": item.get("evaluated_candidates", 0),
                "primary_metric": item.get("best_validation_score"),
                "primary_label": result.get("task", {}).get("primary_metric"),
                "robustness": item.get("best_robustness_score"),
                "diversity": item.get("population_diversity"),
                "event": f"Generation {item.get('generation', 0)} measured on validation only",
            }
        )
    baselines = []
    for item in post.get("baselines", []):
        baselines.append(
            {
                **item,
                "metrics": item.get("validation_metrics", {}),
                "detail": item.get("note") or "Measured on the identical persisted split.",
                "selected": item.get("kind") == "evolved",
            }
        )
    return {
        "candidates": candidates,
        "generations": generations,
        "baselines": baselines,
        "spatial": post.get("spatial") or {},
        "deployment_profile": post.get("deployment_profile") or {},
    }


def _record_event(run_id: str, event: Mapping[str, Any]) -> None:
    generation = int(event.get("generation", -1))
    with Session(database_engine) as session:
        session.add(
            GenerationRecord(
                run_id=run_id,
                generation=generation,
                event_json=_json(dict(event)),
            )
        )
        session.commit()


def _run_worker(run_id: str) -> None:
    with Session(database_engine) as session:
        run = session.get(RunRecord, run_id)
        if run is None:
            return
        dataset_record = session.get(DatasetRecord, run.dataset_id)
        if (
            dataset_record is None
            or not dataset_record.installed
            or not dataset_record.processed_path
        ):
            run.status = "failed"
            run.error = "The dataset file is no longer available."
            run.completed_at = now()
            session.add(run)
            session.commit()
            return
        run.status = "running"
        run.started_at = now()
        session.add(run)
        session.commit()
        config = _decode(run.config_json, {})
        dataset_id = run.dataset_id
        dataset_path = dataset_record.processed_path
    try:
        result = run_evolution(
            dataset_path,
            config,
            progress_callback=lambda event: _record_event(run_id, event),
            cancel_event=_cancel_events[run_id],
        )
        with Session(database_engine) as session:
            run = session.get(RunRecord, run_id)
            if run is None:
                return
            run.result_json = _json(result)
            run.status = "cancelled" if result.get("status") == "cancelled" else "completed"
            run.completed_at = now()
            session.add(run)
            session.add(
                AuditEventRecord(
                    entity_type="run",
                    entity_id=run_id,
                    event_type=run.status,
                    payload_json=_json(
                        {
                            "dataset_id": dataset_id,
                            "test_opened_post_selection": run.status == "completed",
                        }
                    ),
                )
            )
            session.commit()
    except Exception as error:  # noqa: BLE001 - worker failure must be persisted
        with Session(database_engine) as session:
            run = session.get(RunRecord, run_id)
            if run is not None:
                run.status = "failed"
                run.error = f"{type(error).__name__}: {error}"
                run.completed_at = now()
                session.add(run)
                session.commit()


def _run_response(run: RunRecord, session: Session) -> dict[str, Any]:
    result = _decode(run.result_json)
    payload = (
        _result_payload(result)
        if result
        else {
            "candidates": [],
            "generations": [],
            "baselines": [],
            "spatial": {},
            "deployment_profile": {},
        }
    )
    if not result:
        records = session.exec(
            select(GenerationRecord)
            .where(GenerationRecord.run_id == run.id)
            .order_by(col(GenerationRecord.created_at))
        ).all()
        payload["generations"] = [
            {
                **_decode(item.event_json, {}),
                "evaluated": _decode(item.event_json, {}).get("evaluated_candidates", 0),
                "primary_metric": _decode(item.event_json, {}).get("best_validation_score"),
                "robustness": _decode(item.event_json, {}).get("best_robustness_score"),
            }
            for item in records
            if item.generation >= 0
        ]
    return {
        "id": run.id,
        "run_id": run.id,
        "dataset_id": run.dataset_id,
        "status": run.status,
        "seed": run.seed,
        "code_version": run.code_version,
        "error": run.error,
        "created_at": run.created_at.isoformat(),
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        **payload,
    }


def _scientist_evidence(run: RunRecord, provided: Mapping[str, Any]) -> ScientistEvidenceRequest:
    result = _decode(run.result_json)
    if not result or not result.get("post_selection"):
        raise HTTPException(status.HTTP_409_CONFLICT, "a completed measured run is required")
    selected = result["post_selection"]["selected"]
    dataset = result["dataset"]
    robustness = result["post_selection"].get("robustness") or {}
    pareto = result["search"].get("pareto_front", [])[:8]
    compact_candidates = [
        {
            "genome_hash": item.get("genome_hash"),
            "rank": item.get("rank"),
            "validation_metrics": (item.get("evaluation") or {}).get("validation_metrics"),
            "robustness_score": (item.get("evaluation") or {}).get("robustness_score"),
            "channel_count": len((item.get("genome") or {}).get("channels", [])),
        }
        for item in pareto
    ]
    task_type = result["task"]["task_type"]
    return ScientistEvidenceRequest(
        run_id=run.id,
        task_type=task_type,
        dataset_id=run.dataset_id,
        sample_count=int(dataset["summary"]["samples"]),
        group_count=dataset["summary"].get("groups"),
        wavelength_min=dataset["summary"].get("wavelength_min"),
        wavelength_max=dataset["summary"].get("wavelength_max"),
        metric_units="nm"
        if dataset["summary"]["wavelength_metadata"].get("can_display_nm")
        else "band_index",
        run_configuration=_decode(run.config_json, {}),
        aggregate_metrics={"validation": selected["validation_metrics"]},
        pareto_candidates=compact_candidates,
        robustness_summary={
            "primary_metric": robustness.get("primary_metric"),
            "original_primary_score": robustness.get("original_primary_score"),
            "training_seed_distribution": robustness.get("training_seed_distribution"),
        },
        ablation_results=robustness.get("channel_ablation", [])[:12],
        failure_slices=list(provided.get("failure_slices", []))[:20],
        explicit_private_summary_approval=bool(
            provided.get("explicit_private_summary_approval", False)
        ),
    )


def _proposal_response(record: ScientistProposalRecord) -> dict[str, Any]:
    envelope = _decode(record.proposal_json, {})
    validation = _decode(record.validation_decision_json, {})
    result = _decode(record.resulting_metrics_json)
    return {
        "id": record.id,
        "proposal_id": record.id,
        "run_id": record.run_id,
        "status": record.status,
        "approved": record.status in {"approved", "executed"},
        "executed": record.status == "executed",
        "mode": "fallback" if record.mode == "offline_sample" else "live",
        "label": envelope.get("label"),
        "model": record.model,
        "response_id": record.response_id,
        "proposal": envelope.get("proposal", envelope),
        "validation": validation,
        "result": result,
        "interpretation": result.get("interpretation") if isinstance(result, dict) else None,
        "interpretation_mode": (
            result.get("interpretation_mode") if isinstance(result, dict) else None
        ),
        "interpretation_response_id": (
            result.get("interpretation_response_id") if isinstance(result, dict) else None
        ),
    }


def _experiment_context(
    result: Mapping[str, Any],
) -> tuple[Any, DataSplit, TaskSpec, Genome, EvaluationConfig]:
    dataset = load_dataset(result["dataset_path"], **dict(result.get("dataset_load_config", {})))
    split_value = result["split"]
    split = DataSplit(
        train=np.asarray(split_value["train"], dtype=int),
        validation=np.asarray(split_value["validation"], dtype=int),
        test=np.asarray(split_value["test"], dtype=int),
        seed=int(split_value["seed"]),
        group_aware=bool(split_value["group_aware"]),
        strategy=str(split_value["strategy"]),
    )
    task = TaskSpec(**dict(result["task"]))
    selected = result["post_selection"]["selected"]
    genome = Genome.from_dict(dict(selected["genome"]))
    evaluation = EvaluationConfig(**dict(result["evaluation_config"]))
    return dataset, split, task, genome, evaluation


def _execute_ablation(result: Mapping[str, Any], parameters: Mapping[str, Any]) -> dict[str, Any]:
    dataset, split, task, genome, evaluation = _experiment_context(result)
    features = integrate_spectra(dataset.X, dataset.wavelengths, genome)
    target = task.target(dataset)
    control = fit_and_measure(
        features[split.train],
        target[split.train],
        features[split.validation],
        target[split.validation],
        task,
        evaluation,
    )
    indices = list(parameters.get("channel_indices", range(genome.channel_count)))
    if not indices or any(index >= genome.channel_count for index in indices):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "an ablation index is outside the selected candidate",
        )
    measurements = []
    for index in indices:
        kept = [column for column in range(genome.channel_count) if column != index]
        if not kept:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "at least one channel must remain after ablation",
            )
        measured = fit_and_measure(
            features[split.train][:, kept],
            target[split.train],
            features[split.validation][:, kept],
            target[split.validation],
            task,
            evaluation,
        )
        measurements.append(
            {
                "channel_index": index,
                "channel": genome.canonical().channels[index].to_dict(),
                "validation_metrics": measured.metrics,
                "primary_score": measured.primary_score,
                "absolute_change": measured.primary_score - control.primary_score,
            }
        )
    return {
        "experiment_type": "channel_ablation",
        "scope": (
            "Deterministic retraining on train and measurement on unchanged validation only."
        ),
        "primary_metric": task.resolved_primary_metric,
        "control": {
            "validation_metrics": control.metrics,
            "primary_score": control.primary_score,
        },
        "measurements": measurements,
        "held_out_test_used": False,
    }


def _execute_target_ranges(
    result: Mapping[str, Any], parameters: Mapping[str, Any]
) -> dict[str, Any]:
    dataset, split, task, genome, evaluation = _experiment_context(result)
    if task.task_type != "regression":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "target-range analysis requires a regression task",
        )
    features = integrate_spectra(dataset.X, dataset.wavelengths, genome)
    target = task.target(dataset).astype(float)
    fitted = fit_and_measure(
        features[split.train],
        target[split.train],
        features[split.validation],
        target[split.validation],
        task,
        evaluation,
    )
    quantiles = np.asarray(parameters["quantiles"], dtype=float)
    edges = np.quantile(target[split.train], quantiles)
    minimum_samples = int(parameters.get("minimum_samples", 5))
    measurements = []
    validation_target = target[split.validation]
    predictions = fitted.predictions.astype(float)
    training_scale = max(float(np.std(target[split.train])), np.finfo(float).eps)
    for index, (low, high) in enumerate(zip(edges[:-1], edges[1:], strict=True)):
        mask = (validation_target >= low) & (
            validation_target <= high if index == len(edges) - 2 else validation_target < high
        )
        residuals = predictions[mask] - validation_target[mask]
        count = int(mask.sum())
        item: dict[str, Any] = {
            "quantile_range": [float(quantiles[index]), float(quantiles[index + 1])],
            "target_range_from_training": [float(low), float(high)],
            "samples": count,
            "minimum_samples_met": count >= minimum_samples,
        }
        if count:
            rmse = float(np.sqrt(np.mean(residuals**2)))
            item.update(
                {
                    "rmse": rmse,
                    "nrmse_training_scale": rmse / training_scale,
                    "mae": float(np.mean(np.abs(residuals))),
                    "bias": float(np.mean(residuals)),
                }
            )
        measurements.append(item)
    return {
        "experiment_type": "target_range_analysis",
        "scope": (
            "Training-derived target ranges measured on the unchanged validation split; "
            "bins below the declared sample floor remain visible but are flagged."
        ),
        "primary_metric": task.resolved_primary_metric,
        "control": {"validation_metrics": fitted.metrics},
        "measurements": measurements,
        "held_out_test_used": False,
    }


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    bind_host = os.getenv("API_HOST", os.getenv("EVOLENS_HOST", "127.0.0.1")).strip()
    loopback = bind_host.lower() in {"127.0.0.1", "localhost", "::1"}
    boundary = os.getenv("EVOLENS_AUTH_BOUNDARY")
    if not loopback and boundary not in {
        "authenticated_reverse_proxy",
        "private_network_gateway",
    }:
        raise RuntimeError(
            "EvoLens refuses a non-loopback API bind without EVOLENS_AUTH_BOUNDARY="
            "authenticated_reverse_proxy or private_network_gateway"
        )
    initialize_database()
    _sync_registry()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="EvoLens API",
    description="Deterministic laboratory for candidate virtual spectral sensors.",
    version=PRODUCT_VERSION,
    lifespan=lifespan,
)
app.include_router(lab_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        item.strip()
        for item in os.getenv(
            "EVOLENS_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
        ).split(",")
        if item.strip()
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_identifier(request: Request, call_next: Any) -> Any:
    request_id = request.headers.get("X-Request-ID") or f"evl-{uuid4()}"
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "product": "EvoLens",
        "version": PRODUCT_VERSION,
        "code_version": _code_version(),
        "scientist_mode": "live" if os.getenv("OPENAI_API_KEY") else "offline_sample",
    }


@app.get("/version")
def version() -> dict[str, str]:
    return {"version": PRODUCT_VERSION, "code_version": _code_version()}


@app.get("/datasets")
def list_datasets(session: Session = Depends(session_dependency)) -> list[dict[str, Any]]:
    records = session.exec(select(DatasetRecord).order_by(DatasetRecord.display_name)).all()
    return [_dataset_summary(item) for item in records]


@app.get("/references/comparison")
@app.get("/showcases/comparison", include_in_schema=False)
def compare_reference_eyes(
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    items = []
    for dataset_id in ("hypso1-sea-land-cloud", "ossl-icraf-isric-visnir"):
        record = session.get(DatasetRecord, dataset_id)
        artifact_path = ARTIFACT_PATHS[dataset_id]
        if record is None:
            items.append(
                {
                    "dataset": {"id": dataset_id, "availability": {"status": "not_installed"}},
                    "candidate": None,
                    "error": "The reference dataset is not registered.",
                }
            )
            continue
        dataset_summary = _dataset_summary(record)
        if not artifact_path.is_file():
            items.append(
                {
                    "dataset": dataset_summary,
                    "candidate": None,
                    "error": "The measured reference-result artifact is unavailable.",
                }
            )
            continue
        result = load_demo_artifact(artifact_path)
        selected = (result.get("post_selection") or {}).get("selected")
        if not isinstance(selected, Mapping):
            items.append(
                {
                    "dataset": dataset_summary,
                    "candidate": None,
                    "error": "The measured reference candidate is unavailable.",
                }
            )
            continue
        baselines = (result.get("post_selection") or {}).get("baselines") or []
        assessment = assess_result(
            task_type=str((result.get("task") or {}).get("task_type", "classification")),
            validation_metrics=selected.get("validation_metrics"),
            test_metrics=selected.get("test_metrics"),
            baselines=baselines,
        )
        items.append(
            {
                "dataset": dataset_summary,
                "candidate": _candidate_payload(
                    selected,
                    candidate_id=f"{dataset_id}-selected-eye",
                    selected=True,
                ),
                "task": result.get("task"),
                "assessment": assessment,
                "artifact_sha256": _sha256(artifact_path),
            }
        )
    return {
        "title": "Different tasks require different spectral designs",
        "items": items,
        "claim": "Task-specific measured candidates; no cross-dataset transfer claim.",
    }


@app.get("/references/{dataset_id}")
def get_public_reference(
    dataset_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    resolved = _resolve_dataset_id(dataset_id)
    record = session.get(DatasetRecord, resolved)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "public reference dataset not found")
    artifact_path = ARTIFACT_PATHS.get(resolved)
    if artifact_path is None or not artifact_path.is_file():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The measured public reference result is unavailable. Restore it before opening "
            "this experiment.",
        )
    result = load_demo_artifact(artifact_path)
    post = result.get("post_selection") or {}
    selected = post.get("selected")
    if not isinstance(selected, Mapping):
        raise HTTPException(status.HTTP_409_CONFLICT, "selected reference candidate is unavailable")
    task = result.get("task") or {}
    assessment = assess_result(
        task_type=str(task.get("task_type", "classification")),
        validation_metrics=selected.get("validation_metrics"),
        test_metrics=selected.get("test_metrics"),
        baselines=post.get("baselines") or [],
    )
    return {
        "schema": "evolens.public-reference/v1",
        "dataset": _dataset_summary(record),
        "task": task,
        "candidate": _candidate_payload(selected, candidate_id="selected-candidate", selected=True),
        "assessment": assessment,
        "baselines": _result_payload(result)["baselines"],
        "spatial": post.get("spatial") or {},
        "generations": _result_payload(result)["generations"],
        "configuration": _frontend_config(result),
        "artifact_sha256": _sha256(artifact_path),
        "source_file_sha256": (result.get("dataset") or {}).get("source_file_sha256"),
        "measured_result": True,
        "precomputed_reference": True,
        "live_run": False,
        "physical_validation": False,
        "claims_boundary": (
            "This is a reproducible measured software reference on the recorded public dataset. "
            "It is not a live run and does not establish physical sensor readiness."
        ),
    }


@app.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    record = session.get(DatasetRecord, _resolve_dataset_id(dataset_id))
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "dataset not found")
    return {**_dataset_summary(record), "manifest": _decode(record.manifest_json, {})}


@app.post("/datasets/{dataset_id}/prepare")
def prepare_dataset(
    dataset_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    resolved = _resolve_dataset_id(dataset_id)
    record = session.get(DatasetRecord, resolved)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "dataset not found")
    path = SHOWCASE_PATHS.get(resolved)
    if path is None or not path.is_file():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Source acquisition is intentionally a CLI operation; run "
            "`make dataset-fetch DATASET=...` then prepare.",
        )
    record.installed = True
    record.processed_path = str(path)
    record.checksum = _sha256(path)
    record.updated_at = now()
    session.add(record)
    session.commit()
    return _dataset_summary(record)


@app.delete("/datasets/{dataset_id}/cache")
def clear_dataset_cache(
    dataset_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    resolved = _resolve_dataset_id(dataset_id)
    record = session.get(DatasetRecord, resolved)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "dataset not found")
    cache_dir = ROOT / "data" / "cache" / resolved
    if cache_dir.is_dir():
        shutil.rmtree(cache_dir)
    return {"dataset_id": resolved, "cache_removed": True, "prepared_derivative_preserved": True}


@app.post("/datasets/upload", status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    file: UploadFile = File(...),
    target_column: str = Form("target"),
    group_column: str | None = Form(None),
    sample_id_column: str | None = Form(None),
    task_type: str = Form("auto"),
    split_strategy: str = Form("auto"),
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".csv", ".npz"}:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "only CSV and NPZ are supported"
        )
    upload_id = f"upload-{hashlib.sha256(os.urandom(32)).hexdigest()[:12]}"
    destination = UPLOAD_DIR / f"{upload_id}{suffix}"
    size = 0
    try:
        with destination.open("wb") as stream:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "upload too large"
                    )
                stream.write(chunk)
        dataset = load_dataset(
            destination,
            target_column=target_column,
            group_column=group_column,
            sample_id_column=sample_id_column,
            max_bytes=MAX_UPLOAD_BYTES,
        )
    except (DatasetValidationError, ValueError) as error:
        destination.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    if task_type not in {"auto", "classification", "regression"}:
        destination.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid task type")
    if split_strategy not in {"auto", "group_stratified", "random"}:
        destination.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid split strategy")
    if split_strategy == "group_stratified" and dataset.groups is None:
        destination.unlink(missing_ok=True)
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "group_stratified requires a valid group column or NPZ groups array",
        )
    if task_type == "auto":
        inferred_task = infer_task(dataset)
    elif task_type == "classification":
        inferred_task = TaskSpec("classification")
    else:
        inferred_task = TaskSpec("regression")
    try:
        inferred_task.validate(dataset)
    except ValueError as error:
        destination.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    manifest = {
        "id": upload_id,
        "version": "local-1",
        "display_name": Path(file.filename or upload_id).stem,
        "task_type": inferred_task.task_type,
        "split_strategy": split_strategy,
        "target_names": [target_column],
        "target_column": target_column,
        "group_column": group_column,
        "sample_id_column": sample_id_column,
        "description": "Private local upload; never bundled or transmitted to the scientist.",
        "license_name": "user supplied / not assessed",
        "official_source": None,
        "wavelength_metadata": dataset.wavelength_metadata.to_dict(),
        "privacy": "private_local_upload",
    }
    record = DatasetRecord(
        id=upload_id,
        version="local-1",
        display_name=manifest["display_name"],
        manifest_json=_json(manifest),
        installed=True,
        processed_path=str(destination),
        checksum=_sha256(destination),
    )
    session.add(record)
    session.commit()
    return {**_dataset_summary(record), "kind": "uploaded"}


@app.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    request: ProjectCreateRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    project = ProjectRecord(name=request.name, description=request.description)
    session.add(project)
    session.commit()
    session.refresh(project)
    return project.model_dump(mode="json")


@app.post("/runs", status_code=status.HTTP_201_CREATED)
def create_run(
    request: RunCreateRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    dataset_id = _resolve_dataset_id(request.dataset_id)
    record = session.get(DatasetRecord, dataset_id)
    if record is None or not record.installed:
        raise HTTPException(status.HTTP_409_CONFLICT, "prepare the dataset before creating a run")
    if request.project_id and session.get(ProjectRecord, request.project_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    if not record.processed_path:
        raise HTTPException(status.HTTP_409_CONFLICT, "prepared dataset file is unavailable")
    manifest = _decode(record.manifest_json, {})
    config = _engine_config(
        dataset_id,
        request.config,
        processed_path=record.processed_path,
        manifest=manifest,
    )
    run = RunRecord(
        project_id=request.project_id,
        dataset_id=dataset_id,
        config_json=_json(config),
        seed=int(config["seed"]),
        code_version=_code_version(),
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return _run_response(run, session)


@app.post("/runs/{run_id}/start", status_code=status.HTTP_202_ACCEPTED)
def start_run(run_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    run = session.get(RunRecord, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    if run.status != "created":
        raise HTTPException(status.HTTP_409_CONFLICT, f"run is already {run.status}")
    with _worker_lock:
        _cancel_events[run_id] = Event()
        worker = Thread(
            target=_run_worker, args=(run_id,), daemon=True, name=f"evolens-{run_id[:8]}"
        )
        worker.start()
    return {"id": run_id, "run_id": run_id, "status": "accepted"}


@app.post("/runs/{run_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
def cancel_run(run_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    run = session.get(RunRecord, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    event = _cancel_events.get(run_id)
    if event is not None:
        event.set()
    run.cancel_requested = True
    session.add(run)
    session.commit()
    return {"id": run_id, "status": "cancellation_requested"}


@app.get("/runs/{run_id}")
def get_run(run_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    run = session.get(RunRecord, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    return _run_response(run, session)


@app.get("/runs/{run_id}/events")
async def run_events(run_id: str) -> StreamingResponse:
    async def stream() -> AsyncIterator[str]:
        delivered: set[str] = set()
        terminal_sent = False
        while True:
            with Session(database_engine) as session:
                run = session.get(RunRecord, run_id)
                if run is None:
                    yield 'event: error\ndata: {"error":"run not found"}\n\n'
                    return
                events = session.exec(
                    select(GenerationRecord)
                    .where(GenerationRecord.run_id == run_id)
                    .order_by(col(GenerationRecord.created_at))
                ).all()
                for item in events:
                    if item.id in delivered:
                        continue
                    delivered.add(item.id)
                    event = _decode(item.event_json, {})
                    event_name = (
                        "generation" if item.generation >= 0 else str(event.get("type", "message"))
                    )
                    yield f"event: {event_name}\ndata: {_json(event)}\n\n"
                if run.status in {"completed", "failed", "cancelled"}:
                    if not terminal_sent:
                        terminal_sent = True
                        yield f"event: complete\ndata: {_json({'status': run.status})}\n\n"
                    return
            yield ": keep-alive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/runs/{run_id}/robustness")
def get_robustness(run_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    run = session.get(RunRecord, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    result = _decode(run.result_json)
    robustness = (result or {}).get("post_selection", {}).get("robustness")
    if robustness is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "robustness has not been measured")
    return robustness


@app.post("/scientist/proposals", status_code=status.HTTP_201_CREATED)
def propose(
    request: ScientistCreateRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    run = session.get(RunRecord, request.run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    if run.dataset_id.startswith("upload-") and not bool(
        request.evidence.get("explicit_private_summary_approval", False)
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Explicit approval is required before sending aggregate private-dataset evidence "
            "to the configured GPT service.",
        )
    evidence = _scientist_evidence(run, request.evidence)
    envelope: ProposalEnvelope = create_proposal(evidence)
    dumped = envelope.model_dump(mode="json")
    record = ScientistProposalRecord(
        run_id=run.id,
        mode=envelope.mode,
        model=envelope.model,
        response_id=envelope.response_id,
        request_manifest_json=_json(envelope.request_manifest),
        proposal_json=_json(dumped),
        validation_decision_json=_json(envelope.validation),
        status="proposed" if envelope.validation.get("approved") else "rejected",
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return _proposal_response(record)


@app.post("/scientist/proposals/{proposal_id}/approve")
def approve_proposal(
    proposal_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(ScientistProposalRecord, proposal_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "proposal not found")
    validation = _decode(record.validation_decision_json, {})
    if not validation.get("approved"):
        raise HTTPException(status.HTTP_409_CONFLICT, "proposal failed deterministic validation")
    if record.status not in {"proposed", "approved"}:
        raise HTTPException(status.HTTP_409_CONFLICT, f"proposal is {record.status}")
    record.status = "approved"
    session.add(record)
    session.commit()
    return _proposal_response(record)


@app.post("/scientist/proposals/{proposal_id}/execute")
def execute_proposal(
    proposal_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(ScientistProposalRecord, proposal_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "proposal not found")
    if record.status != "approved":
        raise HTTPException(status.HTTP_409_CONFLICT, "explicit approval is required")
    run = session.get(RunRecord, record.run_id)
    if run is None or not run.result_json:
        raise HTTPException(status.HTTP_409_CONFLICT, "measured run result is unavailable")
    result = _decode(run.result_json, {})
    experiment = (
        _decode(record.proposal_json, {}).get("proposal", {}).get("proposed_experiment", {})
    )
    experiment_type = experiment.get("experiment_type")
    if experiment_type == "channel_ablation":
        measured = _execute_ablation(result, experiment.get("parameters", {}))
    elif experiment_type == "target_range_analysis":
        measured = _execute_target_ranges(result, experiment.get("parameters", {}))
    else:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "this allowlisted proposal has no deterministic executor in the prototype",
        )
    proposal = ScientificProposal.model_validate(
        _decode(record.proposal_json, {}).get("proposal", {})
    )
    interpretation = interpret_result(proposal, measured)
    measured["interpretation"] = interpretation["interpretation"]
    measured["interpretation_mode"] = interpretation["mode"]
    measured["interpretation_response_id"] = interpretation["response_id"]
    measured["interpretation_uncertainty"] = interpretation["uncertainty"]
    measured["next_step"] = interpretation["next_step"]
    record.status = "executed"
    record.resulting_metrics_json = _json(measured)
    session.add(record)
    session.commit()
    return _proposal_response(record)


@app.post("/runs/{run_id}/export", status_code=status.HTTP_201_CREATED)
def create_run_export(
    run_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    run = session.get(RunRecord, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    if run.status != "completed" or not run.result_json:
        raise HTTPException(status.HTTP_409_CONFLICT, "only completed runs can be exported")
    destination = EXPORT_DIR / f"{run_id}.evolens.zip"
    exported = export_candidate(
        _decode(run.result_json, {}),
        destination,
        run_id=run.id,
        code_version=run.code_version,
    )
    digest = _sha256(exported)
    manifest = {
        "run_id": run_id,
        "dataset_id": run.dataset_id,
        "code_version": run.code_version,
        "sha256": digest,
        "created_at": datetime.now(UTC).isoformat(),
    }
    session.add(
        ExportedPackageRecord(
            run_id=run_id,
            path=str(exported),
            sha256=digest,
            manifest_json=_json(manifest),
        )
    )
    session.commit()
    return {
        **manifest,
        "download_url": f"/exports/{run_id}",
        "format": ".evolens.zip",
    }


@app.get("/exports/{run_id}")
def download_export(run_id: str, session: Session = Depends(session_dependency)) -> FileResponse:
    record = session.exec(
        select(ExportedPackageRecord)
        .where(ExportedPackageRecord.run_id == run_id)
        .order_by(col(ExportedPackageRecord.created_at).desc())
    ).first()
    if record is None or not Path(record.path).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "export not found")
    return FileResponse(
        record.path,
        media_type="application/zip",
        filename=f"{run_id}.evolens.zip",
    )


@app.post("/references/initialize")
@app.post("/demo/initialize", include_in_schema=False)
def initialize_reference(
    request: ReferenceInitializeRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    dataset_id = _resolve_dataset_id(request.dataset_id)
    record = session.get(DatasetRecord, dataset_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "dataset not found")
    if not record.installed:
        raise HTTPException(status.HTTP_409_CONFLICT, "prepared public derivative is not installed")
    artifact_path = ARTIFACT_PATHS.get(dataset_id)
    if artifact_path is None or not artifact_path.is_file():
        return {
            "dataset": _dataset_summary(record),
            "run": {"status": "ready", "generations": []},
            "candidates": [],
            "baselines": [],
            "spatial": {},
            "artifact_label": "Real public derivative ready — launch a live measured evolution",
        }
    result = load_demo_artifact(artifact_path)
    payload = _result_payload(result)
    artifact_run_id = f"reference-{dataset_id}"
    artifact_run = session.get(RunRecord, artifact_run_id)
    if artifact_run is None:
        artifact_run = RunRecord(
            id=artifact_run_id,
            dataset_id=dataset_id,
            status="completed",
            config_json=_json(result.get("evolution_config", {})),
            result_json=_json(result),
            seed=int(result.get("evolution_config", {}).get("seed", 0)),
            code_version=str(result.get("runtime", {}).get("code_version", _code_version())),
            started_at=now(),
            completed_at=now(),
        )
        session.add(artifact_run)
        session.commit()
    elif artifact_run.result_json != _json(result):
        artifact_run.result_json = _json(result)
        artifact_run.config_json = _json(result.get("evolution_config", {}))
        artifact_run.completed_at = now()
        session.add(artifact_run)
        session.commit()
    return {
        "dataset": _dataset_summary(record),
        "run": {
            "id": artifact_run_id,
            "run_id": artifact_run_id,
            "status": "completed",
            "generations": payload["generations"],
        },
        **payload,
        "configuration": _frontend_config(result),
        "artifact_label": "Precomputed measured public reference — reproducible from pinned inputs",
    }
