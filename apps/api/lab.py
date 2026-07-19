"""Expanded project, data, model, verification, inference, and GPT laboratory routes."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
from evolens_engine.channel_count import measure_design_engineering, recommend_channel_count
from evolens_engine.channel_discovery import channel_method_manifest, run_channel_discovery
from evolens_engine.datasets import DatasetValidationError, load_dataset
from evolens_engine.inference import predict_bundle, write_prediction_csv
from evolens_engine.ingestion import (
    compatible_inference_matrix,
    inspect_inputs,
    materialize_training_dataset,
    supported_format_manifest,
)
from evolens_engine.modeling import (
    ComputeBudget,
    automatic_model_comparison,
    model_registry_manifest,
    recommendation,
    train_model,
)
from evolens_engine.result_status import assess_result
from evolens_engine.sensor import (
    channel_transform_manifest,
    effective_response_matrix,
    genome_from_channels,
    numeric_checksum,
    transform_with_channels,
)
from evolens_engine.splits import DataSplit, make_split
from evolens_engine.tasks import TaskSpec
from evolens_engine.verification import verify_model
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlmodel import Session, col, select

from apps.api.database import DATABASE_URL, session_dependency
from apps.api.dataset_scout import (
    DatasetCandidate,
    DatasetSearchSpec,
    data_collection_plan,
    score_candidate,
    search_authoritative_sources,
)
from apps.api.forge import (
    AlgorithmSpec,
    ResearchDraft,
    compile_algorithm,
    execute_algorithm,
    validate_research_draft,
)
from apps.api.models import (
    ChannelCountRecommendationRecord,
    ChannelExperimentRecord,
    DataImportRecord,
    DatasetRecord,
    GptUsageRecord,
    InferenceRecord,
    JobRecord,
    LabProjectRecord,
    ModelExperimentRecord,
    ProjectActivityRecord,
    ProjectExportRecord,
    ProjectProposalRecord,
    VerificationReportRecord,
    now,
)
from apps.api.schemas import ScientistEvidenceRequest
from apps.api.scientist import ProposedExperiment, ScientificProposal, validate_proposal

ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = Path(os.getenv("EVOLENS_RUNTIME_DIR", str(ROOT / ".evolens")))
LAB_DIR = RUNTIME_DIR / "lab"
IMPORT_DIR = LAB_DIR / "imports"
MODEL_DIR = LAB_DIR / "models"
INFERENCE_DIR = LAB_DIR / "inference"
EXPORT_DIR = LAB_DIR / "exports"
MAX_UPLOAD_BYTES = int(os.getenv("EVOLENS_MAX_UPLOAD_BYTES", str(250 * 1024 * 1024)))
PROJECT_SELECTION_KEYS = {
    "selected_sensor_design_id",
    "selected_model_id",
    "selected_verification_id",
    "latest_inference_id",
    "selected_export_id",
}
router = APIRouter(prefix="/lab", tags=["complete-lab"])


def _storage_usage(path: Path) -> dict[str, int]:
    """Measure local storage without following links outside the configured directory."""

    if path.is_file():
        try:
            return {"bytes": path.stat().st_size, "files": 1}
        except OSError:
            return {"bytes": 0, "files": 0}
    total = 0
    files = 0
    if path.is_dir():
        for candidate in path.rglob("*"):
            try:
                if candidate.is_file() and not candidate.is_symlink():
                    total += candidate.stat().st_size
                    files += 1
            except OSError:
                continue
    return {"bytes": total, "files": files}


def _database_location() -> str:
    if not DATABASE_URL.startswith("sqlite:///"):
        return "External database configured; connection details are hidden"
    configured = DATABASE_URL.removeprefix("sqlite:///")
    location = Path(configured)
    if not location.is_absolute():
        location = ROOT / location
    return str(location.resolve())


def _bind_security() -> dict[str, Any]:
    host = os.getenv("API_HOST", os.getenv("EVOLENS_HOST", "127.0.0.1")).strip()
    loopback = host.lower() in {"127.0.0.1", "localhost", "::1"}
    boundary = os.getenv("EVOLENS_AUTH_BOUNDARY")
    return {
        "bind_address": host,
        "loopback_only": loopback,
        "security_boundary": boundary if boundary else "local_loopback" if loopback else None,
        "remote_binding_allowed": bool(
            loopback or boundary in {"authenticated_reverse_proxy", "private_network_gateway"}
        ),
        "statement": (
            "Private-data APIs are reachable only from this computer."
            if loopback
            else "A declared external security boundary is required before startup."
        ),
    }


def _json(value: Any) -> str:
    def default(item: Any) -> Any:
        if isinstance(item, np.ndarray):
            return item.tolist()
        if isinstance(item, np.generic):
            return item.item()
        if isinstance(item, Path):
            return str(item)
        raise TypeError(f"unsupported JSON value: {type(item).__name__}")

    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False, default=default
    )


def _decode(value: str | None, default: Any) -> Any:
    return default if value is None else json.loads(value)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _code_version() -> str:
    import subprocess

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


def _json_hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _split_from_payload(value: dict[str, Any]) -> DataSplit:
    split = DataSplit(
        train=np.asarray(value["train"], dtype=int),
        validation=np.asarray(value["validation"], dtype=int),
        test=np.asarray(value["test"], dtype=int),
        seed=int(value["seed"]),
        group_aware=bool(value["group_aware"]),
        strategy=str(value["strategy"]),
    )
    return split


def _task(dataset: Any, task_type: Literal["classification", "regression"]) -> TaskSpec:
    return TaskSpec(
        task_type=task_type,
        target_index=0,
        target_name="target",
        target_labels=(
            tuple(str(item) for item in np.unique(dataset.y))
            if task_type == "classification"
            else ()
        ),
        primary_metric="balanced_accuracy" if task_type == "classification" else "r2",
    )


def _dataset_context(dataset_id: str, session: Session) -> tuple[Path, Any, str]:
    path = _dataset_path(dataset_id, session)
    dataset = load_dataset(path)
    return path, dataset, dataset.dataset_id


def _preprocessing_version(steps: list[str]) -> str:
    return _json_hash({"schema": "evolens.preprocessing/v1", "steps": steps})


def _split_version(split: DataSplit) -> str:
    return _json_hash({"schema": "evolens.split/v1", **split.to_dict()})


def _activity(
    session: Session,
    project_id: str | None,
    event_type: str,
    entity_type: str,
    entity_id: str | None,
    payload: dict[str, Any] | None = None,
) -> None:
    if project_id:
        session.add(
            ProjectActivityRecord(
                project_id=project_id,
                event_type=event_type,
                entity_type=entity_type,
                entity_id=entity_id,
                payload_json=_json(payload or {}),
            )
        )


def _start_job(
    session: Session,
    *,
    project_id: str | None,
    job_type: str,
    configuration: dict[str, Any],
) -> JobRecord:
    deduplication_key = _json_hash(
        {"project_id": project_id, "job_type": job_type, "configuration": configuration}
    )
    active = session.exec(
        select(JobRecord).where(
            JobRecord.deduplication_key == deduplication_key,
            col(JobRecord.status).in_(["queued", "running", "cancelling"]),
        )
    ).first()
    if active is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "an equivalent job is already active")
    record = JobRecord(
        project_id=project_id,
        job_type=job_type,
        status="running",
        progress=0.05,
        stage="validating",
        configuration_json=_json(configuration),
        deduplication_key=deduplication_key,
        started_at=now(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


def _finish_job(
    session: Session,
    record: JobRecord,
    *,
    artifact_ids: list[str],
    status_value: str = "completed",
    error: str | None = None,
) -> None:
    record.status = status_value
    record.progress = 1.0 if status_value == "completed" else record.progress
    record.stage = status_value
    record.artifact_ids_json = _json(artifact_ids)
    record.error_json = _json({"message": error}) if error else None
    record.completed_at = now()
    record.updated_at = now()
    session.add(record)


def _cancel_if_requested(
    session: Session,
    job: JobRecord,
    artifact: Any,
) -> None:
    """Stop publication after a cancellation request at a safe computation boundary."""

    session.refresh(job)
    if not job.cancellation_requested:
        return
    if hasattr(artifact, "status"):
        artifact.status = "cancelled"
        session.add(artifact)
    job.status = "cancelled"
    job.stage = "cancelled_after_safe_boundary"
    job.completed_at = now()
    job.updated_at = now()
    job.recovery_status = "partial_result_retained"
    job.artifact_ids_json = _json([getattr(artifact, "id", "unknown")])
    session.add(job)
    session.commit()
    raise HTTPException(
        status.HTTP_409_CONFLICT,
        "job cancelled at a safe boundary; partial artifacts were retained but not selected",
    )


def _job_payload(record: JobRecord) -> dict[str, Any]:
    retryable = record.status in {"failed", "cancelled"}
    return {
        "id": record.id,
        "project_id": record.project_id,
        "job_type": record.job_type,
        "status": record.status,
        "progress": record.progress,
        "stage": record.stage,
        "configuration": _decode(record.configuration_json, {}),
        "artifact_ids": _decode(record.artifact_ids_json, []),
        "logs": _decode(record.log_json, []),
        "error": _decode(record.error_json, None),
        "cancellation_requested": record.cancellation_requested,
        "recovery_status": record.recovery_status,
        "retryable": retryable,
        "retry_configuration": (
            {
                "job_type": record.job_type,
                "configuration": _decode(record.configuration_json, {}),
            }
            if retryable
            else None
        ),
        "created_at": record.created_at.isoformat(),
        "started_at": record.started_at.isoformat() if record.started_at else None,
        "completed_at": record.completed_at.isoformat() if record.completed_at else None,
        "updated_at": record.updated_at.isoformat(),
    }


def _replace_project_selection(
    project: LabProjectRecord,
    *,
    selection_key: str,
    selection_id: str,
    invalidate: tuple[str, ...] = (),
) -> None:
    settings = _decode(project.settings_json, {})
    if not isinstance(settings, dict):
        settings = {}
    for key in invalidate:
        settings.pop(key, None)
    settings[selection_key] = selection_id
    project.settings_json = _json(settings)


def _model_result(record: ModelExperimentRecord) -> dict[str, Any]:
    result = _decode(record.result_json, {})
    if isinstance(result, dict) and isinstance(result.get("final"), dict):
        return result["final"]
    return result if isinstance(result, dict) else {}


def _model_payload(record: ModelExperimentRecord) -> dict[str, Any]:
    result = _decode(record.result_json, None)
    return {
        "id": record.id,
        "project_id": record.project_id,
        "dataset_id": record.dataset_id,
        "dataset_version_id": record.dataset_version_id,
        "preprocessing_version_id": record.preprocessing_version_id,
        "split_version_id": record.split_version_id,
        "model_name": record.model_name,
        "task_type": record.task_type,
        "status": record.status,
        "input_mode": record.input_mode,
        "sensor_design_id": record.sensor_design_id,
        "relationship_status": record.relationship_status,
        "transformed_input_checksum": record.transformed_input_checksum,
        "reference_model_id": record.reference_model_id,
        "result": result,
        "artifact_available": bool(record.artifact_path and Path(record.artifact_path).is_file()),
        "code_version": record.code_version,
        "created_at": record.created_at.isoformat(),
        "completed_at": record.completed_at.isoformat() if record.completed_at else None,
    }


def _channel_payload(record: ChannelExperimentRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "project_id": record.project_id,
        "dataset_id": record.dataset_id,
        "dataset_version_id": record.dataset_version_id,
        "preprocessing_version_id": record.preprocessing_version_id,
        "split_version_id": record.split_version_id,
        "method": record.method,
        "status": record.status,
        "relationship_status": record.relationship_status,
        "transformed_input_checksum": record.transformed_input_checksum,
        "response_curve": _decode(record.response_curve_json, None),
        "assessment": _decode(record.assessment_json, None),
        "result": _decode(record.result_json, None),
        "code_version": record.code_version,
        "created_at": record.created_at.isoformat(),
        "completed_at": record.completed_at.isoformat() if record.completed_at else None,
    }


def _project_payload(record: LabProjectRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "name": record.name,
        "objective": record.objective,
        "mode": record.mode,
        "task_type": record.task_type,
        "dataset_id": record.dataset_id,
        "status": record.status,
        "settings": _decode(record.settings_json, {}),
        "warnings": _decode(record.warnings_json, []),
        "archived": record.archived,
        "deleted_at": record.deleted_at.isoformat() if record.deleted_at else None,
        "created_at": record.created_at.isoformat(),
        "updated_at": record.updated_at.isoformat(),
    }


def _merge_project_settings(record: LabProjectRecord, **values: Any) -> None:
    """Persist workflow pointers without discarding user/project settings."""

    settings = _decode(record.settings_json, {})
    if not isinstance(settings, dict):
        settings = {}
    settings.update(values)
    record.settings_json = _json(settings)


def _project_aggregate(record: LabProjectRecord, session: Session) -> dict[str, Any]:
    settings = _decode(record.settings_json, {})
    if not isinstance(settings, dict):
        settings = {}
    designs = session.exec(
        select(ChannelExperimentRecord)
        .where(ChannelExperimentRecord.project_id == record.id)
        .order_by(col(ChannelExperimentRecord.created_at).desc())
    ).all()
    models = session.exec(
        select(ModelExperimentRecord)
        .where(ModelExperimentRecord.project_id == record.id)
        .order_by(col(ModelExperimentRecord.created_at).desc())
    ).all()
    reports = session.exec(
        select(VerificationReportRecord)
        .where(VerificationReportRecord.project_id == record.id)
        .order_by(col(VerificationReportRecord.created_at).desc())
    ).all()
    inferences = session.exec(
        select(InferenceRecord)
        .where(InferenceRecord.project_id == record.id)
        .order_by(col(InferenceRecord.created_at).desc())
    ).all()
    exports = session.exec(
        select(ProjectExportRecord)
        .where(ProjectExportRecord.project_id == record.id)
        .order_by(col(ProjectExportRecord.created_at).desc())
    ).all()
    channel_count_recommendations = session.exec(
        select(ChannelCountRecommendationRecord)
        .where(ChannelCountRecommendationRecord.project_id == record.id)
        .order_by(col(ChannelCountRecommendationRecord.created_at).desc())
    ).all()
    proposals = session.exec(
        select(ProjectProposalRecord)
        .where(ProjectProposalRecord.project_id == record.id)
        .order_by(col(ProjectProposalRecord.created_at).desc())
    ).all()
    activity = session.exec(
        select(ProjectActivityRecord)
        .where(ProjectActivityRecord.project_id == record.id)
        .order_by(col(ProjectActivityRecord.created_at).desc())
        .limit(30)
    ).all()
    jobs = session.exec(
        select(JobRecord)
        .where(JobRecord.project_id == record.id)
        .order_by(col(JobRecord.created_at).desc())
        .limit(20)
    ).all()

    def linked(items: Sequence[Any], selected_id: Any) -> Any | None:
        return next(
            (
                item
                for item in items
                if item.id == selected_id and item.relationship_status == "linked"
            ),
            None,
        )

    selected_design = linked(designs, settings.get("selected_sensor_design_id"))
    if selected_design is not None and selected_design.dataset_id != record.dataset_id:
        selected_design = None
    selected_model = linked(models, settings.get("selected_model_id"))
    if selected_model is not None and (
        selected_design is None
        or selected_model.dataset_id != record.dataset_id
        or selected_model.input_mode != "selected_virtual_sensor"
        or selected_model.sensor_design_id != selected_design.id
    ):
        selected_model = None
    selected_report = linked(reports, settings.get("selected_verification_id"))
    if selected_report is not None and (
        selected_model is None
        or selected_report.model_experiment_id != selected_model.id
        or selected_report.sensor_design_id != selected_model.sensor_design_id
    ):
        selected_report = None
    latest_inference = linked(inferences, settings.get("latest_inference_id"))
    if latest_inference is not None and (
        selected_model is None
        or latest_inference.model_experiment_id != selected_model.id
        or latest_inference.sensor_design_id != selected_model.sensor_design_id
    ):
        latest_inference = None
    selected_export = next(
        (item for item in exports if item.id == settings.get("selected_export_id")), None
    )
    if selected_export is not None and (
        selected_model is None
        or selected_report is None
        or selected_export.model_experiment_id != selected_model.id
        or selected_export.verification_report_id != selected_report.id
    ):
        selected_export = None

    data_summary: dict[str, Any] | None = None
    data_ready = False
    if record.dataset_id:
        imported = session.get(DataImportRecord, record.dataset_id)
        registered = session.get(DatasetRecord, record.dataset_id)
        if imported is not None:
            data_ready = bool(
                imported.status == "mapped"
                and imported.canonical_path
                and Path(imported.canonical_path).is_file()
            )
            data_summary = {
                "id": imported.id,
                "name": "Private mapped dataset",
                "kind": "private_import",
                "status": imported.status,
                "checksum": imported.checksum,
                "mapping": _decode(imported.mapping_json, None),
                "summary": _decode(imported.summary_json, None),
            }
        elif registered is not None:
            manifest = _decode(registered.manifest_json, {})
            data_ready = bool(
                registered.installed
                and registered.processed_path
                and Path(registered.processed_path).is_file()
            )
            availability = "ready" if data_ready else "unavailable"
            data_summary = {
                "id": registered.id,
                "name": registered.display_name,
                "kind": "public_reference",
                "status": availability,
                "checksum": registered.checksum,
                "version": registered.version,
                "source": manifest.get("official_source"),
                "persistent_identifier": manifest.get("persistent_identifier"),
                "license": manifest.get("license_name"),
                "attribution": manifest.get("attribution_text"),
            }

    assessment = (
        _decode(selected_report.assessment_json, None) if selected_report is not None else None
    )
    reference_ready = bool(
        selected_model
        and selected_model.input_mode == "selected_virtual_sensor"
        and selected_model.reference_model_id
        and any(
            item.id == selected_model.reference_model_id
            and item.relationship_status == "linked"
            and item.input_mode == "full_spectrum"
            for item in models
        )
    )
    if not data_ready:
        next_action = {"label": "Complete dataset mapping", "href": "/data"}
        stage = "prepare_data"
    elif selected_design is None:
        next_action = {"label": "Select a sensor design", "href": "/design"}
        stage = "discover_sensor"
    elif selected_model is None:
        next_action = {
            "label": "Train a model using the selected eye",
            "href": "/models",
        }
        stage = "compare_models"
    elif not reference_ready:
        next_action = {
            "label": "Compare against the full-spectrum reference",
            "href": "/models",
        }
        stage = "compare_models"
    elif selected_report is None:
        next_action = {"label": "Run verification", "href": "/verification"}
        stage = "verify_evidence"
    elif isinstance(assessment, dict) and assessment.get("status") in {
        "Fragile",
        "Failed verification",
        "Uncertain",
    }:
        next_action = {
            "label": "Review fragile held-out evidence",
            "href": "/verification",
        }
        stage = "review_evidence"
    elif latest_inference is None:
        next_action = {
            "label": "Apply the verified model to new data",
            "href": "/inference",
        }
        stage = "apply_model"
    elif selected_export is None:
        next_action = {
            "label": "Export the selected evidence package",
            "href": "/export",
        }
        stage = "export"
    else:
        next_action = {"label": "Review project evidence", "href": f"/projects/{record.id}"}
        stage = "complete"

    legacy = {
        "designs": [item.id for item in designs if item.relationship_status != "linked"],
        "models": [item.id for item in models if item.relationship_status != "linked"],
        "reports": [item.id for item in reports if item.relationship_status != "linked"],
        "inferences": [item.id for item in inferences if item.relationship_status != "linked"],
    }
    warnings = list(_decode(record.warnings_json, []))
    if any(legacy.values()):
        warnings.append(
            "Inherited records are preserved as legacy_unlinked and are not part of the "
            "connected evidence chain."
        )
    if record.dataset_id == "ossl-icraf-isric-visnir" and "leaf" in record.objective.lower():
        warnings.append(
            "The stated leaf-disease goal is not compatible with the attached soil-property "
            "regression reference dataset."
        )
    return {
        **_project_payload(record),
        "current_stage": stage,
        "recommended_next_action": next_action,
        "data_readiness": {"ready": data_ready, "dataset": data_summary},
        "selected_sensor_design": _channel_payload(selected_design) if selected_design else None,
        "selected_model": _model_payload(selected_model) if selected_model else None,
        "selected_verification": (
            {
                "id": selected_report.id,
                "status": selected_report.status,
                "assessment": assessment,
                "report": _decode(selected_report.report_json, None),
            }
            if selected_report
            else None
        ),
        "latest_inference": (
            {
                "id": latest_inference.id,
                "status": latest_inference.status,
                "result": _decode(latest_inference.result_json, None),
                "prediction_checksum": latest_inference.prediction_checksum,
            }
            if latest_inference
            else None
        ),
        "selected_export": (
            {
                "id": selected_export.id,
                "status": selected_export.status,
                "artifact_checksum": selected_export.artifact_checksum,
            }
            if selected_export
            else None
        ),
        "versions": {
            "sensor_designs": [_channel_payload(item) for item in designs],
            "models": [_model_payload(item) for item in models],
            "verification_reports": [
                {
                    "id": item.id,
                    "model_experiment_id": item.model_experiment_id,
                    "status": item.status,
                    "relationship_status": item.relationship_status,
                    "assessment": _decode(item.assessment_json, None),
                    "created_at": item.created_at.isoformat(),
                }
                for item in reports
            ],
            "inference_runs": [
                {
                    "id": item.id,
                    "model_experiment_id": item.model_experiment_id,
                    "status": item.status,
                    "relationship_status": item.relationship_status,
                    "created_at": item.created_at.isoformat(),
                }
                for item in inferences
            ],
            "exports": [
                {
                    "id": item.id,
                    "status": item.status,
                    "model_experiment_id": item.model_experiment_id,
                    "verification_report_id": item.verification_report_id,
                    "created_at": item.created_at.isoformat(),
                }
                for item in exports
            ],
            "channel_count_recommendations": [
                {
                    "id": item.id,
                    "status": item.status,
                    "selected_k": item.selected_k,
                    "selected_design_id": item.selected_design_id,
                    "result": _decode(item.result_json, None),
                    "created_at": item.created_at.isoformat(),
                }
                for item in channel_count_recommendations
            ],
            "gpt_proposals": [
                {
                    "id": item.id,
                    "purpose": item.purpose,
                    "status": item.status,
                    "created_at": item.created_at.isoformat(),
                }
                for item in proposals
            ],
        },
        "legacy_unlinked": legacy,
        "warnings": warnings,
        "recent_activity": [
            {
                "id": item.id,
                "event_type": item.event_type,
                "entity_type": item.entity_type,
                "entity_id": item.entity_id,
                "payload": _decode(item.payload_json, {}),
                "created_at": item.created_at.isoformat(),
            }
            for item in activity
        ],
        "jobs": [_job_payload(item) for item in jobs],
        "gpt_budget": _budget_status(record.id, session),
    }


def _dataset_path(dataset_id: str, session: Session) -> Path:
    imported = session.get(DataImportRecord, dataset_id)
    if imported is not None and imported.status == "mapped" and imported.canonical_path:
        path = Path(imported.canonical_path)
    else:
        registered = session.get(DatasetRecord, dataset_id)
        if registered is None or not registered.installed or not registered.processed_path:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "mapped or installed dataset not found")
        path = Path(registered.processed_path)
    if not path.is_file():
        raise HTTPException(status.HTTP_409_CONFLICT, "dataset artifact is no longer available")
    return path


def _import_paths(record: DataImportRecord) -> list[Path]:
    directory = Path(record.source_directory)
    files = [directory / str(name) for name in _decode(record.file_names_json, [])]
    if not files or any(not path.is_file() for path in files):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "one or more staged import files are unavailable"
        )
    return files


async def _stage_files(files: list[UploadFile], destination: Path) -> list[Path]:
    if not files:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "at least one file is required")
    destination.mkdir(parents=True, exist_ok=False)
    saved: list[Path] = []
    total = 0
    seen: set[str] = set()
    try:
        for upload in files:
            name = Path(upload.filename or "upload").name
            if not name or name in seen:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY, "file names must be unique"
                )
            seen.add(name)
            path = destination / name
            with path.open("wb") as stream:
                while block := await upload.read(1024 * 1024):
                    total += len(block)
                    if total > MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            f"combined upload exceeds {MAX_UPLOAD_BYTES} bytes",
                        )
                    stream.write(block)
            saved.append(path)
    except Exception:
        import shutil

        shutil.rmtree(destination, ignore_errors=True)
        raise
    return saved


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    objective: str = Field(min_length=1, max_length=4_000)
    mode: Literal["simple", "expert"] = "simple"
    task_type: Literal["classification", "regression"] | None = None
    dataset_id: str | None = None


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    objective: str | None = Field(default=None, min_length=1, max_length=4_000)
    mode: Literal["simple", "expert"] | None = None
    task_type: Literal["classification", "regression"] | None = None
    dataset_id: str | None = None
    status: (
        Literal[
            "draft",
            "data_ready",
            "sensor_ready",
            "modeled",
            "verified",
            "inference_ready",
            "exported",
        ]
        | None
    ) = None
    settings: dict[str, Any] | None = None


class MappingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    table: str | None = None
    array_key: str | None = None
    axis_order: list[Literal["samples", "bands", "rows", "columns"]] = Field(
        default_factory=list, max_length=3
    )
    spectral_columns: list[str] = Field(default_factory=list, max_length=20_000)
    target_column: str | None = None
    group_column: str | None = None
    sample_id_column: str | None = None
    wavelength_array: str | None = None
    target_array: str | None = None
    group_array: str | None = None
    wavelengths: list[float] | None = Field(default=None, max_length=20_000)
    wavelength_unit: Literal["nm", "band_index"] = "band_index"
    allow_index_wavelengths: bool = False
    task_type: Literal["classification", "regression"]
    ignored_labels: list[str] = Field(default_factory=list, max_length=100)
    spatial_block_height: int = Field(default=8, ge=1, le=1_024)
    spatial_block_width: int = Field(default=8, ge=1, le=1_024)


class BudgetRequest(BaseModel):
    epochs: int = Field(default=12, ge=1, le=100)
    patience: int = Field(default=3, ge=1, le=20)
    batch_size: int = Field(default=64, ge=8, le=512)
    maximum_training_samples: int = Field(default=8_000, ge=32, le=100_000)
    maximum_trials: int = Field(default=12, ge=1, le=50)
    device: Literal["cpu", "mps", "cuda", "auto"] = "cpu"

    def engine(self) -> ComputeBudget:
        return ComputeBudget(**self.model_dump())


class ModelTrainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    dataset_id: str
    model_name: str
    task_type: Literal["classification", "regression"]
    input_mode: Literal["full_spectrum", "selected_virtual_sensor"]
    sensor_design_id: str | None = None
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    preprocessing: list[Literal["snv", "smoothing", "derivative", "scaling"]] = Field(
        default_factory=list, max_length=6
    )
    budget: BudgetRequest = Field(default_factory=BudgetRequest)


class ModelCompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    dataset_id: str
    task_type: Literal["classification", "regression"]
    input_mode: Literal["full_spectrum", "selected_virtual_sensor"]
    sensor_design_id: str | None = None
    include_full_spectrum_reference: bool = True
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    thorough: bool = False
    include_neural: bool = True
    budget: BudgetRequest = Field(default_factory=BudgetRequest)


class ChannelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    dataset_id: str
    method: Literal[
        "sequential_forward",
        "sequential_backward",
        "mutual_information",
        "sparse_linear",
        "pls_vip",
        "permutation_importance",
        "recursive_feature_elimination",
        "random_search",
        "bayesian_gaussian",
        "differentiable_gaussian",
    ]
    task_type: Literal["classification", "regression"]
    channels: int = Field(default=4, ge=1, le=12)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    trials: int = Field(default=12, ge=3, le=50)
    budget: BudgetRequest = Field(default_factory=BudgetRequest)


class VerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    model_experiment_id: str
    repeated_seeds: int = Field(default=3, ge=2, le=10)


class ProjectExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    model_experiment_id: str
    verification_report_id: str
    inference_result_id: str | None = None


class SimplePlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_type: Literal["classification", "regression"]
    maximum_hardware_channels: int = Field(default=6, ge=1, le=12)
    channel_count_strategy: Literal["recommend", "exact", "up_to"] = "recommend"
    exact_channels: int | None = Field(default=None, ge=1, le=12)
    priority: Literal["performance", "robustness", "smaller_sensor", "latency", "balanced"] = (
        "balanced"
    )
    compute: Literal["quick", "balanced", "thorough"] = "balanced"
    operating_variability: Literal["low", "moderate", "high"] = "moderate"
    deployment_environment: str = Field(default="laboratory", min_length=1, max_length=500)
    acceptable_prediction_error: float | None = Field(default=None, ge=0)
    spatial_information_allowed: bool = False
    grouping_unit: Literal["scene", "site", "subject", "batch", "acquisition"] = "site"
    manufacturing_preference: Literal[
        "no_preference", "broad_filters", "narrow_filters", "minimal_overlap"
    ] = "no_preference"


class ChannelCountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    dataset_id: str
    task_type: Literal["classification", "regression"]
    method: Literal[
        "sequential_forward",
        "mutual_information",
        "sparse_linear",
        "pls_vip",
        "permutation_importance",
        "recursive_feature_elimination",
        "random_search",
        "bayesian_gaussian",
        "differentiable_gaussian",
    ] = "sequential_forward"
    minimum_channels: int = Field(default=2, ge=1, le=12)
    maximum_hardware_channels: int = Field(default=6, ge=1, le=12)
    matched_resamples: int = Field(default=3, ge=2, le=8)
    trials_per_k: int = Field(default=8, ge=3, le=50)
    base_seed: int = Field(default=5602, ge=0, le=2**31 - 9)
    performance_retention: float = Field(default=0.98, gt=0, le=1)
    noninferiority_margin: float = Field(default=0.02, ge=0, le=0.25)
    maximum_robustness_degradation: float = Field(default=0.12, ge=0, le=1)
    maximum_redundancy: float = Field(default=0.45, ge=0, le=1)
    budget: BudgetRequest = Field(default_factory=BudgetRequest)


class ChannelCountSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    k: int = Field(ge=1, le=12)


def _translate_simple_plan(value: SimplePlanRequest) -> dict[str, Any]:
    if value.channel_count_strategy == "exact" and value.exact_channels is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "an exact channel count is required when the exact strategy is selected",
        )
    if value.exact_channels and value.exact_channels > value.maximum_hardware_channels:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "the exact channel count cannot exceed the hardware maximum",
        )
    budgets = {
        "quick": {"trials": 6, "epochs": 8, "repeated_seeds": 2, "k_resamples": 2},
        "balanced": {"trials": 16, "epochs": 18, "repeated_seeds": 3, "k_resamples": 4},
        "thorough": {"trials": 40, "epochs": 40, "repeated_seeds": 5, "k_resamples": 8},
    }
    methods = {
        "performance": "differentiable_gaussian",
        "robustness": "bayesian_gaussian",
        "smaller_sensor": "sequential_forward",
        "latency": "mutual_information",
        "balanced": "random_search",
    }
    robustness = ["additive_noise", "wavelength_drift"]
    if value.operating_variability in {"moderate", "high"}:
        robustness += ["multiplicative_illumination", "baseline_offset", "bit_depth"]
    if value.operating_variability == "high":
        robustness += ["saturation", "missing_channel", "cross_group_stability"]
    maximum = value.maximum_hardware_channels
    if value.channel_count_strategy == "exact":
        k_values = [int(value.exact_channels or maximum)]
    elif value.channel_count_strategy == "up_to":
        k_values = list(range(1, maximum + 1))
    else:
        k_values = list(range(min(2, maximum), min(maximum, 6) + 1))
    budget = budgets[value.compute]
    return {
        "schema": "evolens.simple-plan/v1",
        "scientific_invariants": {
            "group_aware_split": True,
            "grouping_unit": value.grouping_unit,
            "validation_only_selection": True,
            "held_out_test_sealed_until_freeze": True,
            "preprocessing_fit_on_training_only": True,
            "physical_validation": False,
        },
        "channel_search": {
            "method": methods[value.priority],
            "k_strategy": value.channel_count_strategy,
            "k_values": k_values,
            "maximum_hardware_channels": maximum,
            "trials_per_k": budget["trials"],
            "matched_group_resamples": budget["k_resamples"],
            "selection_policy": "smallest statistically noninferior robust design",
        },
        "modeling": {
            "families": (
                ["trivial", "linear", "tree_ensemble", "neural"]
                if value.task_type == "classification"
                else ["trivial", "linear", "latent_variable", "tree_ensemble", "neural"]
            ),
            "epochs": budget["epochs"],
            "early_stopping": True,
            "include_full_spectrum_reference": True,
            "selected_eye_and_reference_use_identical_split": True,
        },
        "robustness_tests": robustness,
        "deployment": {
            "environment": value.deployment_environment,
            "priority": value.priority,
            "acceptable_prediction_error": value.acceptable_prediction_error,
            "spatial_information_allowed": value.spatial_information_allowed,
            "manufacturing_preference": value.manufacturing_preference,
        },
        "seeds": {"split": 5601, "search": 5602, "model": 5603},
        "compute": {
            "choice": value.compute,
            "relative_runtime": {
                "quick": "minutes",
                "balanced": "tens of minutes",
                "thorough": "hours",
            }[value.compute],
        },
    }


class ForgeExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    dataset_id: str
    spec: AlgorithmSpec


class OnboardingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    goal: str = Field(min_length=10, max_length=8_000)
    target: str | None = Field(default=None, max_length=240)
    sensing_geometry: str | None = Field(default=None, max_length=500)
    deployment_constraints: str | None = Field(default=None, max_length=1_000)


class OnboardingDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task: Literal["classification", "regression", "pixel_classification", "needs_clarification"]
    target: str
    expected_data: list[str]
    required_ground_truth: list[str]
    sensing_geometry: str
    possible_confounders: list[str]
    wavelength_needs: str
    deployment_requirements: list[str]
    validation_plan: list[str]
    scientific_risks: list[str]
    public_data_recommendation: str
    paired_data_recommendation: str
    feasibility_warning: str
    requires_user_approval: Literal[True] = True


ScientistPurpose = Literal[
    "explain_page",
    "recommend_settings",
    "explain_channel",
    "explain_generalization_gap",
    "propose_next_experiment",
    "explain_result_status",
    "review_dataset_fit",
    "explain_channel_count",
    "suggest_data_collection",
    "interpret_verification_failure",
    "custom_question",
]


class ContextualScientistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: ScientistPurpose
    current_page: Literal[
        "project_overview",
        "data_lab",
        "design_lab",
        "model_lab",
        "verification_lab",
        "inference_lab",
        "visual_evidence",
        "export",
        "settings",
    ] = "project_overview"
    question: str | None = Field(default=None, min_length=3, max_length=2_000)
    explicit_private_summary_approval: bool = False


class ContextualScientistAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    response_kind: Literal["explanation", "experiment_proposal"]
    answer: str = Field(min_length=1, max_length=4_000)
    evidence_used: list[str] = Field(min_length=1, max_length=20)
    uncertainty: str = Field(min_length=1, max_length=1_500)
    next_action: str = Field(min_length=1, max_length=1_000)
    proposed_experiment: ProposedExperiment | None = None

    @model_validator(mode="after")
    def proposal_matches_kind(self) -> ContextualScientistAnswer:
        if (self.response_kind == "experiment_proposal") != (self.proposed_experiment is not None):
            raise ValueError("experiment_proposal responses require one structured experiment")
        return self


class DatasetScoutGoalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    scientific_goal: str = Field(min_length=10, max_length=4_000)
    task_hint: Literal["classification", "regression", "segmentation", "inference"] | None = None
    sensing_geometry_hint: str | None = Field(default=None, max_length=500)
    deployment_hint: str | None = Field(default=None, max_length=500)


class DatasetScoutSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    specification: DatasetSearchSpec
    include_external_sources: bool = True
    limit_per_source: int = Field(default=6, ge=1, le=12)


def _budget_status(project_id: str | None, session: Session) -> dict[str, Any]:
    maximum_calls = int(os.getenv("EVOLENS_GPT_MAX_CALLS_PER_PROJECT", "5"))
    calls = 0
    if project_id:
        calls = len(
            session.exec(
                select(GptUsageRecord).where(GptUsageRecord.project_id == project_id)
            ).all()
        )
    return {
        "calls_used": calls,
        "maximum_calls": maximum_calls,
        "calls_remaining": max(0, maximum_calls - calls),
        "maximum_input_tokens": int(os.getenv("EVOLENS_GPT_MAX_INPUT_TOKENS", "12000")),
        "maximum_output_tokens": int(os.getenv("EVOLENS_GPT_MAX_OUTPUT_TOKENS", "2500")),
        "maximum_estimated_project_spend_usd": (
            float(os.environ["EVOLENS_GPT_MAX_PROJECT_SPEND_USD"])
            if os.getenv("EVOLENS_GPT_MAX_PROJECT_SPEND_USD")
            else None
        ),
        "require_approval_before_followup": True,
    }


def _check_call_budget(project_id: str | None, session: Session) -> dict[str, Any]:
    budget = _budget_status(project_id, session)
    if budget["calls_remaining"] <= 0:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "project GPT call budget is exhausted"
        )
    return budget


def _usage(response: Any) -> tuple[int, int]:
    usage = getattr(response, "usage", None)
    return int(getattr(usage, "input_tokens", 0) or 0), int(getattr(usage, "output_tokens", 0) or 0)


def _estimated_cost(input_tokens: int, output_tokens: int) -> float | None:
    input_rate = os.getenv("OPENAI_INPUT_COST_PER_MILLION")
    output_rate = os.getenv("OPENAI_OUTPUT_COST_PER_MILLION")
    if not input_rate or not output_rate:
        return None
    return input_tokens / 1_000_000 * float(input_rate) + output_tokens / 1_000_000 * float(
        output_rate
    )


@router.get("/capabilities")
def capabilities(session: Session = Depends(session_dependency)) -> dict[str, Any]:
    return {
        "formats": supported_format_manifest(),
        "models": model_registry_manifest(),
        "channel_methods": channel_method_manifest(),
        "tasks": ["classification", "regression", "pixel_classification", "cube_inference"],
        "gpt": {
            "mode": "live_ready" if os.getenv("OPENAI_API_KEY") else "offline_sample",
            "model": os.getenv("OPENAI_MODEL", "gpt-5.6-sol"),
            "key_exposed_to_frontend": False,
            "pricing_rates_configured": bool(
                os.getenv("OPENAI_INPUT_COST_PER_MILLION")
                and os.getenv("OPENAI_OUTPUT_COST_PER_MILLION")
            ),
            "budget": _budget_status(None, session),
        },
    }


@router.get("/settings/local")
def local_settings(session: Session = Depends(session_dependency)) -> dict[str, Any]:
    """Describe the local privacy/storage boundary without returning credentials."""

    runtime = RUNTIME_DIR.resolve()
    database_location = _database_location()
    database_path = Path(database_location) if database_location.startswith("/") else None
    locations = {
        "local_data_directory": str(runtime),
        "database_location": database_location,
        "artifact_location": str(LAB_DIR.resolve()),
        "private_import_location": str(IMPORT_DIR.resolve()),
        "model_location": str(MODEL_DIR.resolve()),
        "inference_location": str(INFERENCE_DIR.resolve()),
        "export_location": str(EXPORT_DIR.resolve()),
    }
    usage = {
        "runtime": _storage_usage(runtime),
        "private_imports": _storage_usage(IMPORT_DIR),
        "models": _storage_usage(MODEL_DIR),
        "inference": _storage_usage(INFERENCE_DIR),
        "exports": _storage_usage(EXPORT_DIR),
        "database": (_storage_usage(database_path) if database_path else {"bytes": 0, "files": 0}),
    }
    return {
        "schema": "evolens.local-settings/v1",
        "locations": locations,
        "storage_use": usage,
        "retention": {
            "policy": "Local files remain until the user explicitly removes them.",
            "project_delete": "Recoverable soft deletion preserves evidence integrity.",
            "archive": "Archived projects remain available for restoration.",
            "export": "Generated export bundles remain local until explicitly removed.",
        },
        "connectivity": {
            "api": "connected",
            "openai": "configured" if os.getenv("OPENAI_API_KEY") else "offline_sample",
            "openai_key_exposed": False,
        },
        "binding": _bind_security(),
        "privacy": {
            "raw_private_data_sent_to_openai_by_default": False,
            "browser_receives_openai_key": False,
            "physical_validation_in_scope": False,
            "statement": (
                "Private spectra and generated artifacts stay in the configured local data "
                "directory. GPT requests use bounded summaries only after explicit action."
            ),
        },
        "defaults": {
            "interface_mode": "simple",
            "maximum_upload_bytes": MAX_UPLOAD_BYTES,
            "openai_model": os.getenv("OPENAI_MODEL", "gpt-5.6-sol"),
            "group_aware_splits": True,
            "held_out_test_sealed_during_selection": True,
        },
        "deletion_controls": {
            "projects": {
                "route": "/projects",
                "behavior": (
                    "Rename, duplicate, archive, restore, or soft-delete with confirmation."
                ),
            },
            "dataset_cache": {
                "route": "/data",
                "behavior": (
                    "Remove downloaded caches while preserving tracked prepared derivatives."
                ),
            },
        },
        "record_counts": {
            "projects": len(session.exec(select(LabProjectRecord)).all()),
            "private_imports": len(session.exec(select(DataImportRecord)).all()),
            "models": len(session.exec(select(ModelExperimentRecord)).all()),
            "exports": len(session.exec(select(ProjectExportRecord)).all()),
        },
    }


@router.get("/jobs/{job_id}")
def get_job(job_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    record = session.get(JobRecord, job_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found")
    return _job_payload(record)


@router.get("/projects/{project_id}/jobs")
def list_project_jobs(
    project_id: str, session: Session = Depends(session_dependency)
) -> list[dict[str, Any]]:
    records = session.exec(
        select(JobRecord)
        .where(JobRecord.project_id == project_id)
        .order_by(col(JobRecord.created_at).desc())
    ).all()
    return [_job_payload(record) for record in records]


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    record = session.get(JobRecord, job_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found")
    if record.status in {"completed", "failed", "cancelled"}:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"a {record.status} job can no longer be cancelled",
        )
    record.cancellation_requested = True
    if record.status == "queued":
        record.status = "cancelled"
        record.stage = "cancelled_before_start"
        record.completed_at = now()
    else:
        record.status = "cancelling"
        record.stage = "cancellation_requested"
    record.updated_at = now()
    session.add(record)
    session.commit()
    session.refresh(record)
    return _job_payload(record)


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    record = session.get(JobRecord, job_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found")
    if record.status not in {"failed", "cancelled"}:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "only failed or cancelled jobs can be retried",
        )
    endpoint_by_type = {
        "sensor_design": "/lab/channels",
        "model_training": "/lab/models/train",
        "model_comparison": "/lab/models/compare",
        "channel_count_recommendation": "/lab/channel-count/recommendations",
        "verification": "/lab/verification",
        "export": "/lab/exports",
    }
    endpoint = endpoint_by_type.get(record.job_type)
    if endpoint is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "this job requires its source files to be selected again before retry",
        )
    return {
        "retryable": True,
        "method": "POST",
        "endpoint": endpoint,
        "configuration": _decode(record.configuration_json, {}),
        "creates_new_immutable_artifacts": True,
        "previous_job_id": record.id,
    }


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    value: ProjectCreate, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    data_ready = False
    if value.dataset_id:
        registered = session.get(DatasetRecord, value.dataset_id)
        imported = session.get(DataImportRecord, value.dataset_id)
        data_ready = bool(
            (
                registered
                and registered.installed
                and registered.processed_path
                and Path(registered.processed_path).is_file()
            )
            or (
                imported
                and imported.status == "mapped"
                and imported.canonical_path
                and Path(imported.canonical_path).is_file()
            )
        )
    record = LabProjectRecord(
        name=value.name,
        objective=value.objective,
        mode=value.mode,
        task_type=value.task_type,
        dataset_id=value.dataset_id,
        status="data_ready" if data_ready else "draft",
    )
    session.add(record)
    _activity(session, record.id, "project_created", "project", record.id)
    session.commit()
    session.refresh(record)
    return _project_payload(record)


@router.get("/projects")
def list_projects(session: Session = Depends(session_dependency)) -> list[dict[str, Any]]:
    records = session.exec(
        select(LabProjectRecord)
        .where(col(LabProjectRecord.deleted_at).is_(None))
        .order_by(col(LabProjectRecord.updated_at).desc())
    ).all()
    payload: list[dict[str, Any]] = []
    for record in records:
        aggregate = _project_aggregate(record, session)
        payload.append(
            {
                **_project_payload(record),
                "current_stage": aggregate["current_stage"],
                "recommended_next_action": aggregate["recommended_next_action"],
            }
        )
    return payload


@router.get("/projects/{project_id}")
def get_project(project_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    record = session.get(LabProjectRecord, project_id)
    if record is None or record.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    return _project_aggregate(record, session)


@router.get("/projects/{project_id}/aggregate")
def get_project_aggregate(
    project_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    return get_project(project_id, session)


@router.patch("/projects/{project_id}")
def update_project(
    project_id: str, value: ProjectUpdate, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(LabProjectRecord, project_id)
    if record is None or record.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    changes = value.model_dump(exclude_unset=True)
    data_or_task_changed = (
        "dataset_id" in changes and changes["dataset_id"] != record.dataset_id
    ) or ("task_type" in changes and changes["task_type"] != record.task_type)
    for key, item in changes.items():
        if key == "settings":
            current = _decode(record.settings_json, {})
            if not isinstance(current, dict):
                current = {}
            attempted = PROJECT_SELECTION_KEYS.intersection(item)
            if attempted:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    "scientific result selections must use their dedicated selection endpoints",
                )
            current.update(item)
            record.settings_json = _json(current)
        else:
            setattr(record, key, item)
    if data_or_task_changed:
        settings = _decode(record.settings_json, {})
        if not isinstance(settings, dict):
            settings = {}
        for key in PROJECT_SELECTION_KEYS:
            settings.pop(key, None)
        record.settings_json = _json(settings)
        record.status = "draft"
    record.updated_at = now()
    session.add(record)
    _activity(
        session,
        record.id,
        "project_updated",
        "project",
        record.id,
        {"fields": sorted(value.model_dump(exclude_unset=True))},
    )
    session.commit()
    session.refresh(record)
    return _project_aggregate(record, session)


@router.post("/projects/{project_id}/duplicate", status_code=status.HTTP_201_CREATED)
def duplicate_project(
    project_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    source = session.get(LabProjectRecord, project_id)
    if source is None or source.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    copy = LabProjectRecord(
        name=f"{source.name} copy",
        objective=source.objective,
        mode=source.mode,
        task_type=source.task_type,
        dataset_id=source.dataset_id,
        status="data_ready" if source.dataset_id else "draft",
        settings_json="{}",
        warnings_json=_json(
            [
                "Scientific results were not copied. Create new design, model, and "
                "verification versions for this project."
            ]
        ),
    )
    session.add(copy)
    session.commit()
    session.refresh(copy)
    _activity(
        session,
        copy.id,
        "project_duplicated",
        "project",
        copy.id,
        {"source_project_id": source.id},
    )
    session.commit()
    return _project_aggregate(copy, session)


@router.post("/projects/{project_id}/simple-plan")
def configure_simple_plan(
    project_id: str,
    value: SimplePlanRequest,
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    project = session.get(LabProjectRecord, project_id)
    if project is None or project.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    if project.task_type and project.task_type != value.task_type:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "the Simple-mode task does not match the project target definition",
        )
    plan = _translate_simple_plan(value)
    settings = _decode(project.settings_json, {})
    if not isinstance(settings, dict):
        settings = {}
    settings["simple_configuration"] = value.model_dump(mode="json")
    settings["translated_plan"] = plan
    project.settings_json = _json(settings)
    project.mode = "simple"
    project.updated_at = now()
    session.add(project)
    _activity(
        session,
        project.id,
        "simple_plan_configured",
        "project",
        project.id,
        {"plan_schema": plan["schema"], "plan_checksum": _json_hash(plan)},
    )
    session.commit()
    return {
        "configuration": value.model_dump(mode="json"),
        "technical_plan": plan,
        "technical_plan_checksum": _json_hash(plan),
        "review_required_before_execution": True,
        "expert_reproducible": True,
    }


@router.post("/projects/{project_id}/archive")
def archive_project(
    project_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(LabProjectRecord, project_id)
    if record is None or record.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    record.archived = True
    record.updated_at = now()
    session.add(record)
    _activity(session, record.id, "project_archived", "project", record.id)
    session.commit()
    return _project_aggregate(record, session)


@router.post("/projects/{project_id}/restore")
def restore_project(
    project_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(LabProjectRecord, project_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    record.archived = False
    record.deleted_at = None
    record.updated_at = now()
    session.add(record)
    _activity(session, record.id, "project_restored", "project", record.id)
    session.commit()
    return _project_aggregate(record, session)


@router.delete("/projects/{project_id}")
def delete_project(
    project_id: str, confirm: bool = False, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    if not confirm:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "explicit confirmation is required; use ?confirm=true",
        )
    record = session.get(LabProjectRecord, project_id)
    if record is None or record.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    record.deleted_at = now()
    record.archived = True
    record.updated_at = now()
    session.add(record)
    _activity(session, record.id, "project_soft_deleted", "project", record.id)
    session.commit()
    return {"id": project_id, "deleted": True, "recoverable": True}


@router.post("/imports/inspect", status_code=status.HTTP_201_CREATED)
async def inspect_upload(
    files: list[UploadFile] = File(...),
    project_id: str | None = Form(default=None),
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    record = DataImportRecord(
        project_id=project_id,
        source_directory="pending",
        file_names_json="[]",
        inspection_json="{}",
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    directory = IMPORT_DIR / record.id / "source"
    try:
        paths = await _stage_files(files, directory)
        inspection = inspect_inputs(paths)
    except (DatasetValidationError, ValueError, OSError) as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.source_directory = str(directory)
    record.file_names_json = _json([path.name for path in paths])
    record.inspection_json = _json(inspection)
    session.add(record)
    session.commit()
    return {"id": record.id, "project_id": project_id, **inspection}


@router.get("/imports/{import_id}")
def get_import(import_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    record = session.get(DataImportRecord, import_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "import not found")
    return {
        "id": record.id,
        "project_id": record.project_id,
        "status": record.status,
        "inspection": _decode(record.inspection_json, {}),
        "mapping": _decode(record.mapping_json, None),
        "summary": _decode(record.summary_json, None),
    }


@router.post("/imports/{import_id}/mapping")
def apply_mapping(
    import_id: str, value: MappingRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(DataImportRecord, import_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "import not found")
    output = IMPORT_DIR / record.id / "canonical.npz"
    try:
        summary = materialize_training_dataset(_import_paths(record), value.model_dump(), output)
    except (DatasetValidationError, ValueError, OSError) as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.mapping_json = value.model_dump_json()
    record.summary_json = _json(summary)
    record.canonical_path = str(output)
    record.checksum = _sha256(output)
    record.status = "mapped"
    record.updated_at = now()
    if value.project_id:
        record.project_id = value.project_id
        project = session.get(LabProjectRecord, value.project_id)
        if project is not None:
            project.dataset_id = record.id
            project.task_type = value.task_type
            project.status = "data_ready"
            project.settings_json = _json(
                {
                    **{
                        key: item
                        for key, item in _decode(project.settings_json, {}).items()
                        if not str(key).startswith("selected_")
                        and key not in {"latest_inference_id"}
                    },
                    "active_data_import_id": record.id,
                }
            )
            project.updated_at = now()
            session.add(project)
            _activity(
                session,
                project.id,
                "dataset_version_selected",
                "data_import",
                record.id,
                {"checksum": record.checksum, "task_type": value.task_type},
            )
    session.add(record)
    session.commit()
    return {"id": record.id, "status": record.status, "checksum": record.checksum, **summary}


def _model_training_context(
    value: ModelTrainRequest | ModelCompareRequest,
    session: Session,
) -> tuple[Path, Any, str, DataSplit, ChannelExperimentRecord | None, list[dict[str, Any]] | None]:
    dataset_path, dataset, dataset_version_id = _dataset_context(value.dataset_id, session)
    project = session.get(LabProjectRecord, value.project_id) if value.project_id else None
    if project is not None:
        if project.dataset_id != value.dataset_id:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "the model dataset does not match the project's active dataset version",
            )
        if project.task_type and project.task_type != value.task_type:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "the model target definition does not match the project task",
            )
    if value.input_mode == "full_spectrum":
        if value.sensor_design_id is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "full-spectrum reference models cannot specify a sensor design",
            )
        split = make_split(
            dataset, seed=value.seed, strategy="auto", task=_task(dataset, value.task_type)
        )
        return dataset_path, dataset, dataset_version_id, split, None, None

    if not value.sensor_design_id:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "selected-eye modeling requires a selected sensor-design ID",
        )
    design = session.get(ChannelExperimentRecord, value.sensor_design_id)
    if design is None or design.status != "completed":
        raise HTTPException(status.HTTP_409_CONFLICT, "a completed sensor design is required")
    if design.relationship_status != "linked":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "legacy_unlinked sensor designs cannot be used as connected evidence",
        )
    if design.project_id != value.project_id or design.dataset_id != value.dataset_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "the selected design belongs to another project or dataset",
        )
    if design.dataset_version_id != dataset_version_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "the selected design belongs to another dataset version",
        )
    result = _decode(design.result_json, {})
    channels = result.get("channels") if isinstance(result, dict) else None
    split_value = result.get("split") if isinstance(result, dict) else None
    if not isinstance(channels, list) or not isinstance(split_value, dict):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "the selected design is missing its channel or split specification",
        )
    config = _decode(design.config_json, {})
    if config.get("task_type") != value.task_type:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "the selected design target definition differs from the model target",
        )
    split = _split_from_payload(split_value)
    split.validate(dataset)
    if _split_version(split) != design.split_version_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "sensor-design split checksum mismatch")
    return dataset_path, dataset, dataset_version_id, split, design, channels


def _create_model_record(
    value: ModelTrainRequest | ModelCompareRequest,
    session: Session,
    model_name: str,
    *,
    dataset_version_id: str,
    preprocessing_version_id: str,
    split_version_id: str,
    sensor_design_id: str | None,
    input_mode: str,
    response_curve_json: str | None,
) -> tuple[ModelExperimentRecord, Path]:
    record = ModelExperimentRecord(
        project_id=value.project_id,
        dataset_id=value.dataset_id,
        model_name=model_name,
        task_type=value.task_type,
        status="running",
        config_json=value.model_dump_json(),
        dataset_version_id=dataset_version_id,
        preprocessing_version_id=preprocessing_version_id,
        split_version_id=split_version_id,
        input_mode=input_mode,
        sensor_design_id=sensor_design_id,
        response_curve_json=response_curve_json,
        relationship_status="linked",
        seed_json=_json({"training": value.seed, "split": value.seed}),
        code_version=_code_version(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    path = MODEL_DIR / f"{record.id}.joblib"
    return record, path


@router.post("/models/train", status_code=status.HTTP_201_CREATED)
def train_fixed_model(
    value: ModelTrainRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    dataset_path, _, dataset_version_id, split, design, channels = _model_training_context(
        value, session
    )
    preprocessing_version_id = _preprocessing_version(list(value.preprocessing))
    split_version_id = _split_version(split)
    record, artifact = _create_model_record(
        value,
        session,
        value.model_name,
        dataset_version_id=dataset_version_id,
        preprocessing_version_id=preprocessing_version_id,
        split_version_id=split_version_id,
        sensor_design_id=design.id if design else None,
        input_mode=value.input_mode,
        response_curve_json=design.response_curve_json if design else None,
    )
    job = _start_job(
        session,
        project_id=value.project_id,
        job_type="model_training",
        configuration=value.model_dump(mode="json"),
    )
    try:
        result = train_model(
            dataset_path,
            value.model_name,
            value.task_type,
            seed=value.seed,
            preprocessing=list(value.preprocessing),
            budget=value.budget.engine(),
            output_path=artifact,
            split=split,
            sensor_channels=channels,
            input_mode=value.input_mode,
        )
        _cancel_if_requested(session, job, record)
    except (ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.result_json = _json({"error": str(error)})
        session.add(record)
        _finish_job(session, job, artifact_ids=[record.id], status_value="failed", error=str(error))
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.status = "completed"
    record.result_json = _json(result)
    record.artifact_path = str(artifact)
    record.transformed_input_checksum = result.get("transformed_input_checksum")
    record.completed_at = now()
    if design and record.transformed_input_checksum != design.transformed_input_checksum:
        record.status = "failed"
        _finish_job(
            session,
            job,
            artifact_ids=[record.id],
            status_value="failed",
            error="design/training transformed-input checksum mismatch",
        )
        session.add(record)
        session.commit()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "the model transform does not reproduce the selected sensor design",
        )
    session.add(record)
    if value.project_id:
        project = session.get(LabProjectRecord, value.project_id)
        if project:
            project.status = "modeled"
            _replace_project_selection(
                project,
                selection_key="selected_model_id",
                selection_id=record.id,
                invalidate=(
                    "selected_verification_id",
                    "latest_inference_id",
                    "selected_export_id",
                ),
            )
            project.updated_at = now()
            session.add(project)
            _activity(
                session,
                project.id,
                "model_selected",
                "model_experiment",
                record.id,
                {"input_mode": record.input_mode, "sensor_design_id": record.sensor_design_id},
            )
    _finish_job(session, job, artifact_ids=[record.id])
    session.commit()
    return {**_model_payload(record), **result}


@router.post("/models/compare", status_code=status.HTTP_201_CREATED)
def compare_models(
    value: ModelCompareRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    dataset_path, _, dataset_version_id, split, design, channels = _model_training_context(
        value, session
    )
    preprocessing_version_id = _preprocessing_version(["automatic_by_model_family"])
    split_version_id = _split_version(split)
    record, artifact = _create_model_record(
        value,
        session,
        "automatic_comparison",
        dataset_version_id=dataset_version_id,
        preprocessing_version_id=preprocessing_version_id,
        split_version_id=split_version_id,
        sensor_design_id=design.id if design else None,
        input_mode=value.input_mode,
        response_curve_json=design.response_curve_json if design else None,
    )
    job = _start_job(
        session,
        project_id=value.project_id,
        job_type="model_comparison",
        configuration=value.model_dump(mode="json"),
    )
    try:
        result = automatic_model_comparison(
            dataset_path,
            value.task_type,
            seed=value.seed,
            thorough=value.thorough,
            include_neural=value.include_neural,
            budget=value.budget.engine(),
            output_path=artifact,
            split=split,
            sensor_channels=channels,
            input_mode=value.input_mode,
        )
        reference_record: ModelExperimentRecord | None = None
        reference_result: dict[str, Any] | None = None
        if value.input_mode == "selected_virtual_sensor" and value.include_full_spectrum_reference:
            reference_value = value.model_copy(
                update={
                    "input_mode": "full_spectrum",
                    "sensor_design_id": None,
                    "include_full_spectrum_reference": False,
                }
            )
            reference_record, reference_artifact = _create_model_record(
                reference_value,
                session,
                "automatic_comparison",
                dataset_version_id=dataset_version_id,
                preprocessing_version_id=preprocessing_version_id,
                split_version_id=split_version_id,
                sensor_design_id=None,
                input_mode="full_spectrum",
                response_curve_json=None,
            )
            reference_result = automatic_model_comparison(
                dataset_path,
                value.task_type,
                seed=value.seed,
                thorough=value.thorough,
                include_neural=value.include_neural,
                budget=value.budget.engine(),
                output_path=reference_artifact,
                split=split,
                input_mode="full_spectrum",
            )
            reference_record.model_name = str(reference_result["selected_model"])
            reference_record.status = "completed"
            reference_record.result_json = _json(reference_result)
            reference_record.artifact_path = str(reference_artifact)
            reference_record.completed_at = now()
            session.add(reference_record)
        _cancel_if_requested(session, job, record)
    except (ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.result_json = _json({"error": str(error)})
        session.add(record)
        _finish_job(session, job, artifact_ids=[record.id], status_value="failed", error=str(error))
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.model_name = str(result["selected_model"])
    record.status = "completed"
    record.result_json = _json(result)
    record.artifact_path = str(artifact)
    record.transformed_input_checksum = result.get("transformed_input_checksum")
    if design and record.transformed_input_checksum != design.transformed_input_checksum:
        record.status = "failed"
        _finish_job(
            session,
            job,
            artifact_ids=[record.id],
            status_value="failed",
            error="design/training transformed-input checksum mismatch",
        )
        session.add(record)
        session.commit()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "the model transform does not reproduce the selected sensor design",
        )
    if reference_record is not None:
        record.reference_model_id = reference_record.id
    record.completed_at = now()
    session.add(record)
    if value.project_id:
        project = session.get(LabProjectRecord, value.project_id)
        if project:
            project.status = "modeled"
            _replace_project_selection(
                project,
                selection_key="selected_model_id",
                selection_id=record.id,
                invalidate=(
                    "selected_verification_id",
                    "latest_inference_id",
                    "selected_export_id",
                ),
            )
            project.updated_at = now()
            session.add(project)
            _activity(
                session,
                project.id,
                "model_comparison_completed",
                "model_experiment",
                record.id,
                {
                    "input_mode": record.input_mode,
                    "sensor_design_id": record.sensor_design_id,
                    "full_spectrum_reference_id": (
                        reference_record.id if reference_record else None
                    ),
                },
            )
    artifact_ids = [record.id] + ([reference_record.id] if reference_record else [])
    _finish_job(session, job, artifact_ids=artifact_ids)
    session.commit()
    return {
        **_model_payload(record),
        **result,
        "full_spectrum_reference": (_model_payload(reference_record) if reference_record else None),
    }


@router.get("/models/{experiment_id}")
def get_model(experiment_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    record = session.get(ModelExperimentRecord, experiment_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "model experiment not found")
    return _model_payload(record)


@router.get("/projects/{project_id}/models")
def list_project_models(
    project_id: str, session: Session = Depends(session_dependency)
) -> list[dict[str, Any]]:
    records = session.exec(
        select(ModelExperimentRecord)
        .where(ModelExperimentRecord.project_id == project_id)
        .order_by(col(ModelExperimentRecord.created_at).desc())
    ).all()
    return [_model_payload(record) for record in records]


def _normalized_image(values: np.ndarray) -> np.ndarray:
    array = np.asarray(values, dtype=float)
    result = np.zeros_like(array, dtype=float)
    channels = array.shape[-1] if array.ndim == 3 else 1
    source = array[..., None] if array.ndim == 2 else array
    for index in range(channels):
        band = source[..., index]
        finite = band[np.isfinite(band)]
        if finite.size:
            low, high = np.quantile(finite, [0.02, 0.98])
            result_band = np.clip((band - low) / max(float(high - low), 1e-12), 0.0, 1.0)
            if array.ndim == 2:
                result = result_band
            else:
                result[..., index] = result_band
    return result


@router.get("/projects/{project_id}/visual-evidence")
def get_project_visual_evidence(
    project_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    project = session.get(LabProjectRecord, project_id)
    if project is None or project.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    settings = _decode(project.settings_json, {})
    model = session.get(ModelExperimentRecord, settings.get("selected_model_id", ""))
    design = session.get(ChannelExperimentRecord, settings.get("selected_sensor_design_id", ""))
    reference = (
        session.get(ModelExperimentRecord, model.reference_model_id)
        if model and model.reference_model_id
        else None
    )
    if (
        model is None
        or design is None
        or reference is None
        or model.project_id != project.id
        or design.project_id != project.id
        or reference.project_id != project.id
        or model.relationship_status != "linked"
        or design.relationship_status != "linked"
        or reference.relationship_status != "linked"
        or model.input_mode != "selected_virtual_sensor"
        or reference.input_mode != "full_spectrum"
        or model.sensor_design_id != design.id
        or model.split_version_id != reference.split_version_id
        or model.dataset_version_id != design.dataset_version_id
        or not model.artifact_path
        or not reference.artifact_path
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "visual evidence requires one linked selected-eye model, its design, and an "
            "identical-split full-spectrum reference",
        )
    dataset_path, dataset, dataset_version_id = _dataset_context(model.dataset_id, session)
    if dataset_version_id != model.dataset_version_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "dataset version changed after modeling")
    model_result = _model_result(model)
    split_value = model_result.get("split")
    design_result = _decode(design.result_json, {})
    channels = design_result.get("channels")
    if not isinstance(split_value, dict) or not isinstance(channels, list):
        raise HTTPException(status.HTTP_409_CONFLICT, "linked evidence is incomplete")
    split = _split_from_payload(split_value)
    split.validate(dataset)
    test_indices = np.asarray(split.test, dtype=int)
    selected_prediction = predict_bundle(
        model.artifact_path,
        dataset.X[test_indices],
        dataset.wavelengths,
    )
    reference_prediction = predict_bundle(
        reference.artifact_path,
        dataset.X[test_indices],
        dataset.wavelengths,
    )
    actual = np.asarray(dataset.y)[test_indices].reshape(-1)
    rows = []
    for index, (selected_row, reference_row) in enumerate(
        zip(selected_prediction["rows"], reference_prediction["rows"], strict=True)
    ):
        actual_value = actual[index]
        if model.task_type == "classification":
            selected_value = selected_row["predicted_class"]
            reference_value = reference_row["predicted_class"]
            rows.append(
                {
                    "sample_index": int(test_indices[index]),
                    "group": (
                        str(dataset.groups[test_indices[index]])
                        if dataset.groups is not None
                        else None
                    ),
                    "actual": str(actual_value),
                    "selected_eye_prediction": selected_value,
                    "full_spectrum_prediction": reference_value,
                    "selected_eye_error": str(selected_value) != str(actual_value),
                    "full_spectrum_error": str(reference_value) != str(actual_value),
                    "uncertainty_indicator": selected_row.get("uncertainty_indicator"),
                    "ood_indicator": selected_row.get("ood_indicator"),
                }
            )
        else:
            selected_value = float(selected_row["predicted_value"])
            reference_value = float(reference_row["predicted_value"])
            actual_float = float(actual_value)
            rows.append(
                {
                    "sample_index": int(test_indices[index]),
                    "group": (
                        str(dataset.groups[test_indices[index]])
                        if dataset.groups is not None
                        else None
                    ),
                    "actual": actual_float,
                    "selected_eye_prediction": selected_value,
                    "full_spectrum_prediction": reference_value,
                    "selected_eye_residual": actual_float - selected_value,
                    "full_spectrum_residual": actual_float - reference_value,
                    "uncertainty_indicator": selected_row.get("ensemble_spread_indicator"),
                    "ood_indicator": selected_row.get("ood_indicator"),
                }
            )
    representative_indices = np.unique(
        np.concatenate([split.train[:4], split.validation[:4], split.test[:4]])
    )
    representative = [
        {
            "sample_index": int(index),
            "split": (
                "train"
                if index in set(split.train.tolist())
                else "validation"
                if index in set(split.validation.tolist())
                else "held_out_test"
            ),
            "group": str(dataset.groups[index]) if dataset.groups is not None else None,
            "target": str(np.asarray(dataset.y)[index]),
            "spectrum": np.asarray(dataset.X[index], dtype=float).tolist(),
        }
        for index in representative_indices
    ]
    report_record = session.get(
        VerificationReportRecord, settings.get("selected_verification_id", "")
    )
    verification = _decode(report_record.report_json, {}) if report_record else {}
    payload: dict[str, Any] = {
        "schema": "evolens.visual-evidence/v1",
        "project_id": project.id,
        "task_type": model.task_type,
        "dataset_version_id": model.dataset_version_id,
        "split_version_id": model.split_version_id,
        "sensor_design_id": design.id,
        "selected_eye_model_id": model.id,
        "full_spectrum_reference_model_id": reference.id,
        "wavelengths": np.asarray(dataset.wavelengths, dtype=float).tolist(),
        "channels": channels,
        "representative_spectra": representative,
        "held_out_rows": rows[:1000],
        "robustness": verification.get("robustness"),
        "calibration": verification.get("calibration"),
        "channel_ablation": {
            "status": "unavailable",
            "explanation": "No linked persisted channel-ablation artifact exists for this model.",
        },
        "physical_validation": False,
        "dataset_path_embedded": False,
    }
    if dataset.cube is not None:
        cube = np.asarray(dataset.cube, dtype=float)
        spatial_shape = (int(cube.shape[0]), int(cube.shape[1]))
        flat_cube = cube.reshape(-1, cube.shape[-1])
        selected_spatial = predict_bundle(
            model.artifact_path,
            flat_cube,
            dataset.wavelengths,
            spatial_shape=spatial_shape,
        )
        reference_spatial = predict_bundle(
            reference.artifact_path,
            flat_cube,
            dataset.wavelengths,
            spatial_shape=spatial_shape,
        )
        compact_cube, _, _ = transform_with_channels(cube, dataset.wavelengths, channels, seed=0)
        display_channels = compact_cube[..., : min(3, compact_cube.shape[-1])]
        if display_channels.shape[-1] < 3:
            display_channels = np.repeat(display_channels[..., :1], 3, axis=-1)
        rgb_indices = [
            int(np.argmin(np.abs(dataset.wavelengths - wavelength)))
            for wavelength in (650.0, 550.0, 450.0)
        ]
        ground_truth = (
            np.asarray(dataset.spatial_target).tolist()
            if dataset.spatial_target is not None
            else None
        )
        selected_map = selected_spatial.get("prediction_map")
        error_map = None
        if ground_truth is not None and selected_map is not None:
            error_map = (
                (np.asarray(selected_map).astype("U") != np.asarray(ground_truth).astype("U"))
                .astype(int)
                .tolist()
            )
        payload["image_evidence"] = {
            "rgb_like_reference": _normalized_image(cube[..., rgb_indices]).tolist(),
            "selected_source_bands": [
                {
                    "center": float(channel["center"]),
                    "source_band": int(
                        np.argmin(np.abs(dataset.wavelengths - float(channel["center"])))
                    ),
                    "image": _normalized_image(
                        cube[
                            ...,
                            int(np.argmin(np.abs(dataset.wavelengths - float(channel["center"])))),
                        ]
                    ).tolist(),
                }
                for channel in channels
            ],
            "selected_eye_false_color": _normalized_image(display_channels).tolist(),
            "ground_truth": ground_truth,
            "full_spectrum_prediction": reference_spatial.get("prediction_map"),
            "selected_eye_prediction": selected_map,
            "uncertainty_or_ood": selected_spatial.get("ood_map"),
            "error_or_disagreement": error_map,
            "spatial_split": {
                "map": np.full(spatial_shape, 2, dtype=int).tolist(),
                "labels": {"2": "held_out_test_scene"},
                "explanation": (
                    "The stored spatial cube belongs to the held-out scene; training and "
                    "validation scenes are not embedded in this spatial artifact."
                ),
            },
        }
    payload["evidence_checksum"] = _json_hash(payload)
    return payload


@router.get("/datasets/{dataset_id}/recommendation")
def model_recommendation(
    dataset_id: str,
    task_type: Literal["classification", "regression"],
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    dataset = load_dataset(_dataset_path(dataset_id, session))
    return recommendation(dataset, task_type)


@router.post("/channels", status_code=status.HTTP_201_CREATED)
def channel_experiment(
    value: ChannelRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    dataset_path, dataset, dataset_version_id = _dataset_context(value.dataset_id, session)
    project = session.get(LabProjectRecord, value.project_id) if value.project_id else None
    if project is not None and (
        project.dataset_id != value.dataset_id
        or (project.task_type is not None and project.task_type != value.task_type)
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "the design dataset or target does not match the active project",
        )
    record = ChannelExperimentRecord(
        project_id=value.project_id,
        dataset_id=value.dataset_id,
        method=value.method,
        status="running",
        config_json=value.model_dump_json(),
        dataset_version_id=dataset_version_id,
        preprocessing_version_id=_preprocessing_version([]),
        relationship_status="linked",
        code_version=_code_version(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    job = _start_job(
        session,
        project_id=value.project_id,
        job_type="sensor_design",
        configuration=value.model_dump(mode="json"),
    )
    try:
        result = run_channel_discovery(
            dataset_path,
            value.method,
            value.task_type,
            channels=value.channels,
            seed=value.seed,
            trials=value.trials,
            budget=value.budget.engine(),
        )
        _cancel_if_requested(session, job, record)
    except (ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.result_json = _json({"error": str(error)})
        session.add(record)
        _finish_job(session, job, artifact_ids=[record.id], status_value="failed", error=str(error))
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    split_value = result.get("split")
    channels_value = result.get("channels")
    if not isinstance(split_value, dict) or not isinstance(channels_value, list):
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "channel discovery did not return its immutable split and response specification",
        )
    split = _split_from_payload(split_value)
    split.validate(dataset)
    transformed, genome, responses = transform_with_channels(
        dataset.X, dataset.wavelengths, channels_value, seed=value.seed
    )
    manifest = channel_transform_manifest(dataset.wavelengths, genome, responses)
    transformed_checksum = numeric_checksum(transformed)
    result["channel_transform"] = manifest
    result["transformed_input_checksum"] = transformed_checksum
    result["dataset_version_id"] = dataset_version_id
    result["split_version_id"] = _split_version(split)
    record.status = "completed"
    record.result_json = _json(result)
    record.split_version_id = _split_version(split)
    record.response_curve_json = _json(manifest)
    record.transformed_input_checksum = transformed_checksum
    record.assessment_json = _json(
        assess_result(
            task_type=value.task_type,
            validation_metrics=result.get("validation_metrics"),
            test_metrics=result.get("test_metrics"),
        )
    )
    record.completed_at = now()
    session.add(record)
    if project is not None:
        project.status = "sensor_ready"
        _replace_project_selection(
            project,
            selection_key="selected_sensor_design_id",
            selection_id=record.id,
            invalidate=(
                "selected_model_id",
                "selected_verification_id",
                "latest_inference_id",
                "selected_export_id",
            ),
        )
        project.updated_at = now()
        session.add(project)
        _activity(
            session,
            project.id,
            "sensor_design_selected",
            "channel_experiment",
            record.id,
            {
                "dataset_version_id": dataset_version_id,
                "split_version_id": record.split_version_id,
                "genome_hash": manifest["genome_hash"],
            },
        )
    _finish_job(session, job, artifact_ids=[record.id])
    session.commit()
    return {**_channel_payload(record), **result}


@router.get("/channels/{experiment_id}")
def get_channel_experiment(
    experiment_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(ChannelExperimentRecord, experiment_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "sensor design not found")
    return _channel_payload(record)


@router.get("/projects/{project_id}/channels")
def list_project_channel_experiments(
    project_id: str, session: Session = Depends(session_dependency)
) -> list[dict[str, Any]]:
    records = session.exec(
        select(ChannelExperimentRecord)
        .where(ChannelExperimentRecord.project_id == project_id)
        .order_by(col(ChannelExperimentRecord.created_at).desc())
    ).all()
    return [_channel_payload(record) for record in records]


@router.post("/projects/{project_id}/channels/{experiment_id}/select")
def select_channel_experiment(
    project_id: str,
    experiment_id: str,
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    project = session.get(LabProjectRecord, project_id)
    design = session.get(ChannelExperimentRecord, experiment_id)
    if project is None or design is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project or sensor design not found")
    if (
        design.project_id != project_id
        or design.dataset_id != project.dataset_id
        or design.status != "completed"
        or design.relationship_status != "linked"
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "only a linked completed design from the active dataset can be selected",
        )
    project.status = "sensor_ready"
    _replace_project_selection(
        project,
        selection_key="selected_sensor_design_id",
        selection_id=design.id,
        invalidate=(
            "selected_model_id",
            "selected_verification_id",
            "latest_inference_id",
            "selected_export_id",
        ),
    )
    project.updated_at = now()
    session.add(project)
    _activity(
        session,
        project.id,
        "sensor_design_selected",
        "channel_experiment",
        design.id,
    )
    session.commit()
    return _project_aggregate(project, session)


def _channel_count_payload(record: ChannelCountRecommendationRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "project_id": record.project_id,
        "dataset_id": record.dataset_id,
        "dataset_version_id": record.dataset_version_id,
        "status": record.status,
        "configuration": _decode(record.config_json, {}),
        "result": _decode(record.result_json, None),
        "selected_k": record.selected_k,
        "selected_design_id": record.selected_design_id,
        "code_version": record.code_version,
        "created_at": record.created_at.isoformat(),
        "completed_at": record.completed_at.isoformat() if record.completed_at else None,
    }


@router.post("/channel-count/recommendations", status_code=status.HTTP_201_CREATED)
def run_channel_count_recommendation(
    value: ChannelCountRequest,
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    if value.minimum_channels > value.maximum_hardware_channels:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "minimum channels cannot exceed the hardware maximum",
        )
    project = session.get(LabProjectRecord, value.project_id)
    if project is None or project.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    if project.dataset_id != value.dataset_id or (
        project.task_type and project.task_type != value.task_type
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "the K search dataset or target does not match the active project",
        )
    dataset_path, dataset, dataset_version_id = _dataset_context(value.dataset_id, session)
    if value.maximum_hardware_channels >= dataset.n_bands:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "maximum channels must be smaller than the source band count",
        )
    record = ChannelCountRecommendationRecord(
        project_id=project.id,
        dataset_id=value.dataset_id,
        dataset_version_id=dataset_version_id,
        status="running",
        config_json=value.model_dump_json(),
        code_version=_code_version(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    job = _start_job(
        session,
        project_id=project.id,
        job_type="channel_count_recommendation",
        configuration=value.model_dump(mode="json"),
    )
    try:
        evidence: list[dict[str, Any]] = []
        design_ids: dict[str, str] = {}
        k_values = list(range(value.minimum_channels, value.maximum_hardware_channels + 1))
        total_runs = len(k_values) * value.matched_resamples
        completed_runs = 0
        for k in k_values:
            validation_scores: list[float] = []
            engineering_rows: list[dict[str, float]] = []
            center_rows: list[list[float]] = []
            resample_rows: list[dict[str, Any]] = []
            canonical_result: dict[str, Any] | None = None
            canonical_engineering: dict[str, float] | None = None
            for offset in range(value.matched_resamples):
                seed = value.base_seed + offset
                result = run_channel_discovery(
                    dataset_path,
                    value.method,
                    value.task_type,
                    channels=k,
                    seed=seed,
                    trials=value.trials_per_k,
                    budget=value.budget.engine(),
                )
                split = _split_from_payload(result["split"])
                split.validate(dataset)
                channels = result["channels"]
                engineering = measure_design_engineering(
                    dataset, split, channels, value.task_type, seed
                )
                validation_scores.append(float(result["validation_score"]))
                engineering_rows.append(engineering)
                center_rows.append(sorted(float(item["center"]) for item in channels))
                resample_rows.append(
                    {
                        "seed": seed,
                        "split_version_id": _split_version(split),
                        "validation_score": float(result["validation_score"]),
                        "search_proxy_validation_score": result.get(
                            "search_proxy_validation_score"
                        ),
                        "channels": channels,
                        "engineering": engineering,
                        "held_out_test_used": False,
                    }
                )
                if canonical_result is None:
                    canonical_result = result
                    canonical_engineering = engineering
                completed_runs += 1
                job.progress = 0.05 + 0.85 * completed_runs / total_runs
                job.stage = f"evaluating_k_{k}_resample_{offset + 1}"
                job.updated_at = now()
                session.add(job)
                session.commit()
                _cancel_if_requested(session, job, record)
            assert canonical_result is not None and canonical_engineering is not None
            canonical_split = _split_from_payload(canonical_result["split"])
            canonical_channels = canonical_result["channels"]
            compact, genome, responses = transform_with_channels(
                dataset.X,
                dataset.wavelengths,
                canonical_channels,
                seed=value.base_seed,
            )
            transform_manifest = channel_transform_manifest(dataset.wavelengths, genome, responses)
            canonical_result = {
                **canonical_result,
                "channel_transform": transform_manifest,
                "transformed_input_checksum": numeric_checksum(compact),
                "dataset_version_id": dataset_version_id,
                "split_version_id": _split_version(canonical_split),
                "k_recommendation_id": record.id,
                "k_level_engineering": canonical_engineering,
            }
            design = ChannelExperimentRecord(
                project_id=project.id,
                dataset_id=value.dataset_id,
                method=f"{value.method}:k={k}",
                status="completed",
                config_json=_json(
                    {
                        **value.model_dump(mode="json"),
                        "k": k,
                        "recommendation_id": record.id,
                    }
                ),
                result_json=_json(canonical_result),
                dataset_version_id=dataset_version_id,
                preprocessing_version_id=_preprocessing_version([]),
                split_version_id=_split_version(canonical_split),
                response_curve_json=_json(transform_manifest),
                transformed_input_checksum=numeric_checksum(compact),
                relationship_status="linked",
                assessment_json=_json(
                    assess_result(
                        task_type=value.task_type,
                        validation_metrics={
                            (
                                "balanced_accuracy" if value.task_type == "classification" else "r2"
                            ): float(canonical_result["validation_score"])
                        },
                        test_metrics=None,
                    )
                ),
                code_version=_code_version(),
                completed_at=now(),
            )
            session.add(design)
            session.commit()
            session.refresh(design)
            design_ids[str(k)] = design.id
            evidence.append(
                {
                    "k": k,
                    "validation_scores": validation_scores,
                    "worst_robustness_degradation": float(
                        np.mean([item["worst_robustness_degradation"] for item in engineering_rows])
                    ),
                    "spectral_redundancy": float(
                        np.mean([item["spectral_redundancy"] for item in engineering_rows])
                    ),
                    "model_size_bytes": int(
                        np.mean([item["model_size_bytes"] for item in engineering_rows])
                    ),
                    "transform_latency_ms_per_sample": float(
                        np.median(
                            [item["transform_latency_ms_per_sample"] for item in engineering_rows]
                        )
                    ),
                    "manufacturing_proxy": float(
                        np.mean([item["manufacturing_proxy"] for item in engineering_rows])
                    ),
                    "selected_center_stability_nm": float(
                        np.std(np.asarray(center_rows, dtype=float), axis=0).mean()
                    ),
                    "design_id": design.id,
                    "resamples": resample_rows,
                }
            )
        recommendation = recommend_channel_count(
            evidence,
            maximum_channels=value.maximum_hardware_channels,
            performance_retention=value.performance_retention,
            noninferiority_margin=value.noninferiority_margin,
            maximum_robustness_degradation=value.maximum_robustness_degradation,
            maximum_redundancy=value.maximum_redundancy,
        )
        recommendation["design_ids_by_k"] = design_ids
        recommendation["dataset_version_id"] = dataset_version_id
        recommendation["task_type"] = value.task_type
        record.status = "completed"
        record.result_json = _json(recommendation)
        record.selected_k = int(recommendation["recommended_balance"])
        record.selected_design_id = design_ids[str(record.selected_k)]
        record.completed_at = now()
        session.add(record)
        _activity(
            session,
            project.id,
            "channel_count_recommended",
            "channel_count_recommendation",
            record.id,
            {
                "recommended_k": record.selected_k,
                "maximum_performance_k": recommendation["maximum_validated_performance"],
                "smallest_acceptable_k": recommendation["smallest_acceptable_design"],
                "held_out_test_used": False,
            },
        )
        _finish_job(session, job, artifact_ids=[record.id, *design_ids.values()])
        session.commit()
    except (ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.result_json = _json({"error": str(error)})
        session.add(record)
        _finish_job(session, job, artifact_ids=[record.id], status_value="failed", error=str(error))
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    return _channel_count_payload(record)


@router.get("/channel-count/recommendations/{recommendation_id}")
def get_channel_count_recommendation(
    recommendation_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(ChannelCountRecommendationRecord, recommendation_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "channel-count recommendation not found")
    return _channel_count_payload(record)


@router.get("/projects/{project_id}/channel-count/recommendations")
def list_channel_count_recommendations(
    project_id: str, session: Session = Depends(session_dependency)
) -> list[dict[str, Any]]:
    records = session.exec(
        select(ChannelCountRecommendationRecord)
        .where(ChannelCountRecommendationRecord.project_id == project_id)
        .order_by(col(ChannelCountRecommendationRecord.created_at).desc())
    ).all()
    return [_channel_count_payload(record) for record in records]


@router.post("/projects/{project_id}/channel-count/{recommendation_id}/select")
def select_recommended_channel_count(
    project_id: str,
    recommendation_id: str,
    value: ChannelCountSelectionRequest,
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    project = session.get(LabProjectRecord, project_id)
    recommendation = session.get(ChannelCountRecommendationRecord, recommendation_id)
    if (
        project is None
        or recommendation is None
        or recommendation.project_id != project.id
        or recommendation.status != "completed"
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project recommendation not found")
    result = _decode(recommendation.result_json, {})
    design_id = (result.get("design_ids_by_k") or {}).get(str(value.k))
    design = session.get(ChannelExperimentRecord, design_id) if design_id else None
    if (
        design is None
        or design.project_id != project.id
        or design.dataset_id != project.dataset_id
        or design.relationship_status != "linked"
        or design.status != "completed"
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "the requested K has no compatible persisted design"
        )
    recommendation.selected_k = value.k
    recommendation.selected_design_id = design.id
    session.add(recommendation)
    project.status = "sensor_ready"
    _replace_project_selection(
        project,
        selection_key="selected_sensor_design_id",
        selection_id=design.id,
        invalidate=(
            "selected_model_id",
            "selected_verification_id",
            "latest_inference_id",
            "selected_export_id",
        ),
    )
    project.updated_at = now()
    session.add(project)
    _activity(
        session,
        project.id,
        "channel_count_selected",
        "channel_experiment",
        design.id,
        {
            "recommendation_id": recommendation.id,
            "selected_k": value.k,
            "override": value.k != result.get("recommended_balance"),
        },
    )
    session.commit()
    return _project_aggregate(project, session)


@router.post("/verification", status_code=status.HTTP_201_CREATED)
def run_verification(
    value: VerificationRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    experiment = session.get(ModelExperimentRecord, value.model_experiment_id)
    if experiment is None or experiment.status != "completed" or not experiment.artifact_path:
        raise HTTPException(status.HTTP_409_CONFLICT, "completed model experiment is required")
    if experiment.relationship_status != "linked" or experiment.input_mode not in {
        "full_spectrum",
        "selected_virtual_sensor",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "legacy_unlinked models cannot be presented as connected verification evidence",
        )
    if value.project_id != experiment.project_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "the verification project does not own this model"
        )
    record = VerificationReportRecord(
        project_id=value.project_id,
        model_experiment_id=experiment.id,
        status="running",
        dataset_version_id=experiment.dataset_version_id,
        preprocessing_version_id=experiment.preprocessing_version_id,
        split_version_id=experiment.split_version_id,
        sensor_design_id=experiment.sensor_design_id,
        input_mode=experiment.input_mode,
        relationship_status="linked",
        code_version=_code_version(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    job = _start_job(
        session,
        project_id=value.project_id,
        job_type="verification",
        configuration=value.model_dump(mode="json"),
    )
    try:
        experiment_config = _decode(experiment.config_json, {})
        result = _model_result(experiment)
        split_value = result.get("split")
        if not isinstance(split_value, dict):
            raise ValueError("model artifact is missing its persisted split")
        split = _split_from_payload(split_value)
        if _split_version(split) != experiment.split_version_id:
            raise ValueError("model split checksum mismatch")
        report = verify_model(
            _dataset_path(experiment.dataset_id, session),
            experiment.artifact_path,
            experiment.task_type,  # type: ignore[arg-type]
            seed=int(experiment_config.get("seed", 42)),
            repeated_seeds=value.repeated_seeds,
            split=split,
        )
        _cancel_if_requested(session, job, record)
    except (ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.report_json = _json({"error": str(error)})
        session.add(record)
        _finish_job(session, job, artifact_ids=[record.id], status_value="failed", error=str(error))
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.status = "completed"
    record.report_json = _json(report)
    model_result = _model_result(experiment)
    baselines: list[dict[str, Any]] = []
    if experiment.reference_model_id:
        reference = session.get(ModelExperimentRecord, experiment.reference_model_id)
        if (
            reference is not None
            and reference.relationship_status == "linked"
            and reference.input_mode == "full_spectrum"
            and reference.dataset_version_id == experiment.dataset_version_id
            and reference.split_version_id == experiment.split_version_id
        ):
            reference_result = _model_result(reference)
            baselines.append(
                {
                    "name": "full_spectrum_reference",
                    "test_metrics": reference_result.get("test_metrics"),
                }
            )
    assessment = assess_result(
        task_type=experiment.task_type,
        validation_metrics=model_result.get("validation_metrics"),
        test_metrics=model_result.get("test_metrics"),
        baselines=baselines,
        verification=report,
    )
    record.assessment_json = _json(assessment)
    record.completed_at = now()
    session.add(record)
    if value.project_id:
        project = session.get(LabProjectRecord, value.project_id)
        if project:
            project.status = "verified"
            _replace_project_selection(
                project,
                selection_key="selected_verification_id",
                selection_id=record.id,
                invalidate=("latest_inference_id", "selected_export_id"),
            )
            project.updated_at = now()
            session.add(project)
            _activity(
                session,
                project.id,
                "verification_completed",
                "verification_report",
                record.id,
                {"assessment": assessment, "model_experiment_id": experiment.id},
            )
    _finish_job(session, job, artifact_ids=[record.id])
    session.commit()
    return {
        "id": record.id,
        "model_experiment_id": experiment.id,
        "sensor_design_id": record.sensor_design_id,
        "input_mode": record.input_mode,
        "relationship_status": record.relationship_status,
        "assessment": assessment,
        **report,
    }


@router.get("/verification/{report_id}")
def get_verification(
    report_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(VerificationReportRecord, report_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "verification report not found")
    return {
        "id": record.id,
        "project_id": record.project_id,
        "model_experiment_id": record.model_experiment_id,
        "sensor_design_id": record.sensor_design_id,
        "dataset_version_id": record.dataset_version_id,
        "preprocessing_version_id": record.preprocessing_version_id,
        "split_version_id": record.split_version_id,
        "input_mode": record.input_mode,
        "relationship_status": record.relationship_status,
        "status": record.status,
        "assessment": _decode(record.assessment_json, None),
        "report": _decode(record.report_json, None),
        "code_version": record.code_version,
    }


@router.get("/projects/{project_id}/verification")
def list_project_verification(
    project_id: str, session: Session = Depends(session_dependency)
) -> list[dict[str, Any]]:
    records = session.exec(
        select(VerificationReportRecord)
        .where(VerificationReportRecord.project_id == project_id)
        .order_by(col(VerificationReportRecord.created_at).desc())
    ).all()
    return [get_verification(record.id, session) for record in records]


@router.post("/inference", status_code=status.HTTP_201_CREATED)
async def run_inference(
    files: list[UploadFile] = File(...),
    model_experiment_id: str = Form(...),
    mapping_json: str = Form(...),
    approve_interpolation: bool = Form(default=False),
    project_id: str | None = Form(default=None),
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    experiment = session.get(ModelExperimentRecord, model_experiment_id)
    if experiment is None or experiment.status != "completed" or not experiment.artifact_path:
        raise HTTPException(status.HTTP_409_CONFLICT, "completed model experiment is required")
    if experiment.relationship_status != "linked" or experiment.input_mode not in {
        "full_spectrum",
        "selected_virtual_sensor",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "legacy_unlinked models cannot be used as connected inference evidence",
        )
    if project_id != experiment.project_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "the inference project does not own this model"
        )
    try:
        mapping = json.loads(mapping_json)
        if not isinstance(mapping, dict):
            raise ValueError("mapping must be an object")
    except (json.JSONDecodeError, ValueError) as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid inference mapping JSON"
        ) from error
    record = InferenceRecord(
        project_id=project_id,
        model_experiment_id=model_experiment_id,
        status="running",
        input_manifest_json=_json(
            {"mapping": mapping, "interpolation_approved": approve_interpolation}
        ),
        dataset_version_id=experiment.dataset_version_id,
        preprocessing_version_id=experiment.preprocessing_version_id,
        split_version_id=experiment.split_version_id,
        sensor_design_id=experiment.sensor_design_id,
        input_mode=experiment.input_mode,
        relationship_status="linked",
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    job = _start_job(
        session,
        project_id=project_id,
        job_type="inference",
        configuration={
            "model_experiment_id": model_experiment_id,
            "mapping": mapping,
            "approve_interpolation": approve_interpolation,
            "file_names": [Path(item.filename or "input").name for item in files],
        },
    )
    source = INFERENCE_DIR / record.id / "source"
    try:
        paths = await _stage_files(files, source)
        X, wavelengths, spatial_shape = compatible_inference_matrix(paths, mapping)
        result = predict_bundle(
            experiment.artifact_path,
            X,
            wavelengths,
            approve_interpolation=approve_interpolation,
            spatial_shape=spatial_shape,
        )
        prediction_path = write_prediction_csv(
            result, INFERENCE_DIR / record.id / "predictions.csv"
        )
        _cancel_if_requested(session, job, record)
    except (DatasetValidationError, ValueError, OSError) as error:
        record.status = "failed"
        record.result_json = _json({"error": str(error)})
        session.add(record)
        _finish_job(session, job, artifact_ids=[record.id], status_value="failed", error=str(error))
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.status = "completed"
    record.result_json = _json(result)
    record.predictions_path = str(prediction_path)
    record.compatibility_json = _json(result.get("compatibility", {}))
    record.prediction_checksum = _sha256(prediction_path)
    record.completed_at = now()
    session.add(record)
    if project_id:
        project = session.get(LabProjectRecord, project_id)
        if project:
            project.status = "inference_ready"
            _replace_project_selection(
                project,
                selection_key="latest_inference_id",
                selection_id=record.id,
                invalidate=("selected_export_id",),
            )
            project.updated_at = now()
            session.add(project)
            _activity(
                session,
                project.id,
                "inference_completed",
                "inference_run",
                record.id,
                {
                    "model_experiment_id": experiment.id,
                    "sensor_design_id": experiment.sensor_design_id,
                    "input_mode": experiment.input_mode,
                    "compatibility": result.get("compatibility"),
                },
            )
    _finish_job(session, job, artifact_ids=[record.id])
    session.commit()
    return {
        "id": record.id,
        "model_experiment_id": experiment.id,
        "sensor_design_id": experiment.sensor_design_id,
        "input_mode": experiment.input_mode,
        "relationship_status": record.relationship_status,
        "prediction_checksum": record.prediction_checksum,
        "download_url": f"/lab/inference/{record.id}/download",
        **result,
    }


@router.get("/inference/{inference_id}")
def get_inference(
    inference_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(InferenceRecord, inference_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "inference run not found")
    return {
        "id": record.id,
        "project_id": record.project_id,
        "model_experiment_id": record.model_experiment_id,
        "sensor_design_id": record.sensor_design_id,
        "dataset_version_id": record.dataset_version_id,
        "preprocessing_version_id": record.preprocessing_version_id,
        "split_version_id": record.split_version_id,
        "input_mode": record.input_mode,
        "relationship_status": record.relationship_status,
        "status": record.status,
        "input_manifest": _decode(record.input_manifest_json, {}),
        "compatibility": _decode(record.compatibility_json, None),
        "result": _decode(record.result_json, None),
        "prediction_checksum": record.prediction_checksum,
        "download_url": (
            f"/lab/inference/{record.id}/download"
            if record.status == "completed" and record.predictions_path
            else None
        ),
    }


@router.get("/projects/{project_id}/inference")
def list_project_inference(
    project_id: str, session: Session = Depends(session_dependency)
) -> list[dict[str, Any]]:
    records = session.exec(
        select(InferenceRecord)
        .where(InferenceRecord.project_id == project_id)
        .order_by(col(InferenceRecord.created_at).desc())
    ).all()
    return [get_inference(record.id, session) for record in records]


@router.get("/inference/{inference_id}/download")
def download_inference(
    inference_id: str, session: Session = Depends(session_dependency)
) -> FileResponse:
    record = session.get(InferenceRecord, inference_id)
    if record is None or record.status != "completed" or not record.predictions_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "completed inference output not found")
    path = Path(record.predictions_path)
    if not path.is_file():
        raise HTTPException(status.HTTP_410_GONE, "prediction file is no longer available")
    return FileResponse(
        path, media_type="text/csv", filename=f"evolens-{record.id}-predictions.csv"
    )


def _project_export_chain(
    value: ProjectExportRequest, session: Session
) -> tuple[
    LabProjectRecord,
    ChannelExperimentRecord,
    ModelExperimentRecord,
    ModelExperimentRecord,
    VerificationReportRecord,
    InferenceRecord | None,
]:
    project = session.get(LabProjectRecord, value.project_id)
    model = session.get(ModelExperimentRecord, value.model_experiment_id)
    report = session.get(VerificationReportRecord, value.verification_report_id)
    if project is None or model is None or report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project, model, or report not found")
    if (
        model.project_id != project.id
        or report.project_id != project.id
        or report.model_experiment_id != model.id
        or model.relationship_status != "linked"
        or report.relationship_status != "linked"
        or model.input_mode != "selected_virtual_sensor"
        or not model.sensor_design_id
        or report.sensor_design_id != model.sensor_design_id
        or report.input_mode != model.input_mode
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "export requires one linked selected-eye model and its exact verification report",
        )
    design = session.get(ChannelExperimentRecord, model.sensor_design_id)
    reference = (
        session.get(ModelExperimentRecord, model.reference_model_id)
        if model.reference_model_id
        else None
    )
    if (
        design is None
        or reference is None
        or design.project_id != project.id
        or design.dataset_id != model.dataset_id
        or design.dataset_version_id != model.dataset_version_id
        or design.split_version_id != model.split_version_id
        or design.relationship_status != "linked"
        or model.transformed_input_checksum != design.transformed_input_checksum
        or reference.project_id != project.id
        or reference.dataset_id != model.dataset_id
        or reference.relationship_status != "linked"
        or reference.input_mode != "full_spectrum"
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "export requires the exact linked sensor design and full-spectrum reference",
        )
    identities = {
        (
            model.dataset_version_id,
            model.preprocessing_version_id,
            model.split_version_id,
        ),
        (
            report.dataset_version_id,
            report.preprocessing_version_id,
            report.split_version_id,
        ),
        (
            reference.dataset_version_id,
            reference.preprocessing_version_id,
            reference.split_version_id,
        ),
    }
    if len(identities) != 1 or design.split_version_id != model.split_version_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "export refused to combine mismatched dataset, preprocessing, or split versions",
        )
    inference = (
        session.get(InferenceRecord, value.inference_result_id)
        if value.inference_result_id
        else None
    )
    if inference is not None and (
        inference.relationship_status != "linked"
        or inference.project_id != project.id
        or inference.model_experiment_id != model.id
        or inference.sensor_design_id != design.id
        or inference.dataset_version_id != model.dataset_version_id
        or inference.preprocessing_version_id != model.preprocessing_version_id
        or inference.split_version_id != model.split_version_id
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "inference result does not belong to the selected sensor/model evidence chain",
        )
    return project, design, model, reference, report, inference


@router.post("/exports", status_code=status.HTTP_201_CREATED)
def create_project_export(
    value: ProjectExportRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    project, design, model, reference, report, inference = _project_export_chain(value, session)
    if (
        not model.dataset_version_id
        or not model.preprocessing_version_id
        or not model.split_version_id
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "model provenance is incomplete")
    record = ProjectExportRecord(
        project_id=project.id,
        dataset_version_id=model.dataset_version_id,
        preprocessing_version_id=model.preprocessing_version_id,
        split_version_id=model.split_version_id,
        sensor_design_id=design.id,
        model_experiment_id=model.id,
        verification_report_id=report.id,
        inference_result_id=inference.id if inference else None,
        status="running",
        manifest_json="{}",
        code_version=_code_version(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    job = _start_job(
        session,
        project_id=project.id,
        job_type="export",
        configuration=value.model_dump(mode="json"),
    )
    try:
        _, dataset, dataset_version_id = _dataset_context(model.dataset_id, session)
        if dataset_version_id != model.dataset_version_id:
            raise ValueError("active dataset bytes differ from the model dataset version")
        design_result = _decode(design.result_json, {})
        channels = design_result.get("channels")
        if not isinstance(channels, list):
            raise ValueError("sensor design has no channel specification")
        genome = genome_from_channels(dataset.wavelengths, channels)
        responses = effective_response_matrix(dataset.wavelengths, genome)
        transform_manifest = channel_transform_manifest(dataset.wavelengths, genome, responses)
        persisted_transform = _decode(design.response_curve_json, {})
        if transform_manifest.get("response_matrix_checksum") != persisted_transform.get(
            "response_matrix_checksum"
        ):
            raise ValueError("export response curves do not reproduce the selected design")
        response_output = io.StringIO()
        writer = csv.writer(response_output, lineterminator="\n")
        writer.writerow(
            ["wavelength", *[f"channel_{index + 1}" for index in range(responses.shape[0])]]
        )
        for band, wavelength in enumerate(dataset.wavelengths):
            writer.writerow(
                [
                    f"{float(wavelength):.12g}",
                    *[
                        f"{float(responses[index, band]):.16g}"
                        for index in range(responses.shape[0])
                    ],
                ]
            )
        manifest = {
            "schema": "evolens.project-evidence/v1",
            "project_id": project.id,
            "scientific_goal": project.objective,
            "task_type": project.task_type,
            "dataset_id": model.dataset_id,
            "dataset_version_id": model.dataset_version_id,
            "dataset_artifact_path_embedded": False,
            "preprocessing_version_id": model.preprocessing_version_id,
            "split_version_id": model.split_version_id,
            "sensor_design_id": design.id,
            "sensor_genome_hash": transform_manifest["genome_hash"],
            "selected_eye_model_id": model.id,
            "full_spectrum_reference_model_id": reference.id,
            "verification_report_id": report.id,
            "inference_result_id": inference.id if inference else None,
            "prediction_checksum": inference.prediction_checksum if inference else None,
            "code_version": record.code_version,
            "physical_validation": False,
            "claims_boundary": (
                "Metrics apply only to the recorded dataset, preprocessing, split, sensor "
                "design, and model versions. Physical sensor validation was not performed."
            ),
        }
        destination = EXPORT_DIR / f"{record.id}.evolens.zip"
        destination.parent.mkdir(parents=True, exist_ok=True)
        contents = {
            "evidence_chain.json": _json(manifest),
            "project.json": _json(_project_payload(project)),
            "sensor_design.json": _json(_channel_payload(design)),
            "selected_eye_model.json": _json(_model_payload(model)),
            "full_spectrum_reference.json": _json(_model_payload(reference)),
            "verification.json": _json(get_verification(report.id, session)),
            "inference.json": _json(get_inference(inference.id, session) if inference else None),
            "response_curves.csv": response_output.getvalue(),
            "README.md": (
                "# EvoLens project evidence\n\n"
                "This archive preserves one immutable selected-eye evidence chain and its "
                "full-spectrum reference. It contains no private source spectra and makes no "
                "claim of physical sensor validation.\n"
            ),
            "limitations.md": (
                "# Limitations\n\nThe selected channels are a candidate virtual sensor. "
                "Fabrication, optical tolerances, calibration, environmental validation, and "
                "regulatory review remain out of scope.\n"
            ),
        }
        with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in contents.items():
                archive.writestr(name, content)
        _cancel_if_requested(session, job, record)
        record.status = "completed"
        record.manifest_json = _json(manifest)
        record.artifact_path = str(destination)
        record.artifact_checksum = _sha256(destination)
        record.completed_at = now()
    except (OSError, ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.manifest_json = _json({"error": str(error)})
        _finish_job(session, job, artifact_ids=[record.id], status_value="failed", error=str(error))
        session.add(record)
        session.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    session.add(record)
    project.status = "exported"
    _replace_project_selection(
        project,
        selection_key="selected_export_id",
        selection_id=record.id,
    )
    project.updated_at = now()
    session.add(project)
    _activity(
        session,
        project.id,
        "evidence_exported",
        "project_export",
        record.id,
        {"artifact_checksum": record.artifact_checksum},
    )
    _finish_job(session, job, artifact_ids=[record.id])
    session.commit()
    return {
        "id": record.id,
        "status": record.status,
        "artifact_checksum": record.artifact_checksum,
        "manifest": manifest,
        "download_url": f"/lab/exports/{record.id}/download",
    }


@router.get("/exports/{export_id}")
def get_project_export(
    export_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(ProjectExportRecord, export_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project export not found")
    return {
        "id": record.id,
        "project_id": record.project_id,
        "status": record.status,
        "dataset_version_id": record.dataset_version_id,
        "preprocessing_version_id": record.preprocessing_version_id,
        "split_version_id": record.split_version_id,
        "sensor_design_id": record.sensor_design_id,
        "model_experiment_id": record.model_experiment_id,
        "verification_report_id": record.verification_report_id,
        "inference_result_id": record.inference_result_id,
        "manifest": _decode(record.manifest_json, {}),
        "artifact_checksum": record.artifact_checksum,
        "download_url": (
            f"/lab/exports/{record.id}/download"
            if record.status == "completed" and record.artifact_path
            else None
        ),
    }


@router.get("/exports/{export_id}/download")
def download_project_export(
    export_id: str, session: Session = Depends(session_dependency)
) -> FileResponse:
    record = session.get(ProjectExportRecord, export_id)
    if record is None or record.status != "completed" or not record.artifact_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "completed project export not found")
    path = Path(record.artifact_path)
    if not path.is_file() or _sha256(path) != record.artifact_checksum:
        raise HTTPException(status.HTTP_410_GONE, "export artifact is unavailable or changed")
    return FileResponse(
        path,
        media_type="application/zip",
        filename=f"evolens-project-{record.project_id}.evolens.zip",
    )


@router.get("/projects/{project_id}/exports")
def list_project_exports(
    project_id: str, session: Session = Depends(session_dependency)
) -> list[dict[str, Any]]:
    records = session.exec(
        select(ProjectExportRecord)
        .where(ProjectExportRecord.project_id == project_id)
        .order_by(col(ProjectExportRecord.created_at).desc())
    ).all()
    return [get_project_export(record.id, session) for record in records]


@router.post("/forge/validate")
def forge_validate(spec: AlgorithmSpec) -> dict[str, Any]:
    return {"spec": spec.model_dump(mode="json"), "compiled": compile_algorithm(spec)}


@router.post("/forge/execute", status_code=status.HTTP_201_CREATED)
def forge_execute(
    value: ForgeExecutionRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    output = (
        MODEL_DIR
        / f"forge-{hashlib.sha256(value.spec.model_dump_json().encode()).hexdigest()[:16]}.joblib"
    )
    try:
        return execute_algorithm(
            value.spec, str(_dataset_path(value.dataset_id, session)), str(output)
        )
    except (ValueError, DatasetValidationError) as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error


@router.post("/forge/research-draft")
def store_research_draft(draft: ResearchDraft) -> dict[str, Any]:
    # This endpoint intentionally validates and returns metadata only.  It contains no
    # exec, eval, subprocess, import, or training path for source_code_draft.
    return validate_research_draft(draft)


def _bounded_scientist_context(
    project: LabProjectRecord,
    current_page: str,
    session: Session,
) -> tuple[dict[str, Any], ScientistEvidenceRequest, bool]:
    aggregate = _project_aggregate(project, session)
    design = aggregate.get("selected_sensor_design") or {}
    design_result = design.get("result") or {}
    model = aggregate.get("selected_model") or {}
    model_result = model.get("result") or {}
    if isinstance(model_result.get("final"), dict):
        model_result = model_result["final"]
    reference: dict[str, Any] = {}
    reference_id = model.get("reference_model_id")
    if reference_id:
        reference = next(
            (item for item in aggregate["versions"]["models"] if item.get("id") == reference_id),
            {},
        )
    reference_result = reference.get("result") or {}
    if isinstance(reference_result.get("final"), dict):
        reference_result = reference_result["final"]
    verification = aggregate.get("selected_verification") or {}
    report = verification.get("report") or {}
    k_recommendation: dict[str, Any] = next(
        (
            item
            for item in aggregate["versions"]["channel_count_recommendations"]
            if item.get("status") == "completed"
        ),
        {},
    )
    recommendation_result = k_recommendation.get("result") or {}
    k_summary = {
        "recommended_balance": recommendation_result.get("recommended_balance"),
        "maximum_validated_performance": recommendation_result.get("maximum_validated_performance"),
        "smallest_acceptable_design": recommendation_result.get("smallest_acceptable_design"),
        "recommendation_confidence": recommendation_result.get("recommendation_confidence"),
        "main_uncertainty": recommendation_result.get("main_uncertainty"),
        "held_out_test_used": recommendation_result.get("held_out_test_used"),
        "k_results": [
            {
                key: item.get(key)
                for key in (
                    "k",
                    "validation_mean",
                    "validation_ci_95",
                    "marginal_gain_over_previous_k",
                    "worst_robustness_degradation",
                    "spectral_redundancy",
                    "selected_center_stability_nm",
                    "statistically_noninferior",
                    "satisfies_recommendation_policy",
                )
            }
            for item in recommendation_result.get("k_results", [])
            if isinstance(item, dict)
        ],
    }
    dataset_summary = aggregate.get("data_readiness", {}).get("dataset") or {}
    private_dataset = dataset_summary.get("kind") == "private_import"
    sample_count = 1
    group_count: int | None = None
    wavelength_min: float | None = None
    wavelength_max: float | None = None
    metric_units: Literal["nm", "band_index"] = "nm"
    if project.dataset_id and aggregate.get("data_readiness", {}).get("ready"):
        try:
            _, dataset, _ = _dataset_context(project.dataset_id, session)
            sample_count = int(dataset.X.shape[0])
            group_count = (
                int(np.unique(dataset.groups).size) if dataset.groups is not None else None
            )
            wavelength_min = float(np.min(dataset.wavelengths))
            wavelength_max = float(np.max(dataset.wavelengths))
            if bool(getattr(dataset, "wavelengths_are_indices", False)):
                metric_units = "band_index"
        except (DatasetValidationError, HTTPException, OSError, ValueError):
            pass
    channels = design_result.get("channels") if isinstance(design_result, dict) else []
    if not isinstance(channels, list):
        channels = []
    selected_metrics = {
        "validation": model_result.get("validation_metrics"),
        "held_out_test": model_result.get("test_metrics"),
        "validation_primary": model_result.get("validation_primary"),
        "held_out_primary": model_result.get("test_primary"),
        "selection_statement": model_result.get("selection_statement"),
        "input_dimensionality": model_result.get("input_dimensionality"),
    }
    reference_metrics = {
        "validation": reference_result.get("validation_metrics"),
        "held_out_test": reference_result.get("test_metrics"),
        "validation_primary": reference_result.get("validation_primary"),
        "held_out_primary": reference_result.get("test_primary"),
        "input_dimensionality": reference_result.get("input_dimensionality"),
    }
    settings = _decode(project.settings_json, {})
    context = {
        "schema": "evolens.scientist-context/v1",
        "project": {
            "id": project.id,
            "scientific_goal": project.objective,
            "task_type": project.task_type,
            "current_page": current_page,
            "current_stage": aggregate.get("current_stage"),
            "recommended_next_action": aggregate.get("recommended_next_action"),
        },
        "dataset": {
            key: dataset_summary.get(key)
            for key in (
                "id",
                "name",
                "kind",
                "status",
                "version",
                "source",
                "persistent_identifier",
                "license",
                "attribution",
                "summary",
            )
        },
        "dataset_shape": {
            "samples": sample_count,
            "groups": group_count,
            "wavelength_min": wavelength_min,
            "wavelength_max": wavelength_max,
            "wavelength_units": metric_units,
        },
        "selected_design": {
            "id": design.get("id"),
            "method": design.get("method"),
            "channels": [
                {
                    key: channel.get(key)
                    for key in ("center", "fwhm", "exposure", "source_band_index")
                }
                for channel in channels[:12]
                if isinstance(channel, dict)
            ],
            "validation_metrics": design_result.get("validation_metrics"),
            "test_metrics": design_result.get("test_metrics"),
            "relationship_status": design.get("relationship_status"),
            "physical_validation": False,
        },
        "selected_eye_model": {
            "id": model.get("id"),
            "input_mode": model.get("input_mode"),
            "sensor_design_id": model.get("sensor_design_id"),
            "metrics": selected_metrics,
        },
        "full_spectrum_reference": {
            "id": reference.get("id"),
            "input_mode": reference.get("input_mode"),
            "metrics": reference_metrics,
        },
        "verification": {
            "id": verification.get("id"),
            "assessment": verification.get("assessment"),
            "report_card": report.get("report_card"),
            "statistical_evidence": report.get("statistical_evidence"),
            "robustness": report.get("robustness"),
            "calibration": report.get("calibration"),
            "physical_validation": report.get("physical_validation", False),
        },
        "channel_count_recommendation": k_summary,
        "translated_simple_plan": (
            settings.get("translated_plan") if isinstance(settings, dict) else None
        ),
        "known_warnings": aggregate.get("warnings", []),
        "privacy": {
            "raw_spectra_included": False,
            "target_records_included": False,
            "private_summary": private_dataset,
        },
    }
    serialized = _json(context)
    if len(serialized.encode()) > 64_000:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "bounded Scientist context exceeds 64 KB",
        )
    evidence = ScientistEvidenceRequest(
        run_id=f"project:{project.id}",
        task_type=cast(
            Literal["classification", "regression"], project.task_type or "classification"
        ),
        dataset_id=project.dataset_id or "unassigned",
        sample_count=sample_count,
        group_count=group_count,
        wavelength_min=wavelength_min,
        wavelength_max=wavelength_max,
        metric_units=metric_units,
        run_configuration=(
            settings.get("translated_plan", {}) if isinstance(settings, dict) else {}
        ),
        aggregate_metrics={
            "selected_eye": selected_metrics,
            "full_spectrum_reference": reference_metrics,
            "assessment": verification.get("assessment"),
        },
        pareto_candidates=[
            {
                "design_id": design.get("id"),
                "channel_count": len(channels),
                "validation_metrics": design_result.get("validation_metrics"),
            }
        ]
        if design
        else [],
        robustness_summary={"conditions": report.get("robustness") or []},
        explicit_private_summary_approval=False,
    )
    return context, evidence, private_dataset


def _offline_contextual_answer(
    purpose: ScientistPurpose,
    context: dict[str, Any],
    evidence: ScientistEvidenceRequest,
) -> ContextualScientistAnswer:
    project = context["project"]
    design = context["selected_design"]
    selected = context["selected_eye_model"]["metrics"]
    reference = context["full_spectrum_reference"]["metrics"]
    verification = context["verification"]
    assessment = verification.get("assessment") or {}
    channels = design.get("channels") or []
    if purpose in {"explain_channel", "propose_next_experiment"} and channels:
        if evidence.task_type == "classification":
            experiment = ProposedExperiment(
                experiment_type="channel_ablation",
                parameters={"channel_indices": list(range(len(channels))), "retrain": True},
                control="The frozen selected-eye model on the unchanged validation split.",
                expected_observation=(
                    "Disabling one response may reduce validation performance more than the "
                    "recorded seed variation."
                ),
                falsification_condition=(
                    "Every ablation remains within the recorded validation uncertainty of "
                    "the control."
                ),
                stop_condition=(
                    "Stop after each selected response has been disabled once on the "
                    "identical split."
                ),
            )
        else:
            experiment = ProposedExperiment(
                experiment_type="target_range_analysis",
                parameters={"quantiles": [0.0, 0.25, 0.5, 0.75, 1.0], "minimum_samples": 30},
                control="The frozen selected-eye model on the unchanged grouped validation split.",
                expected_observation=(
                    "Residual error may be concentrated in sparsely represented target ranges."
                ),
                falsification_condition=(
                    "Target-range error intervals overlap and normalized errors remain similar."
                ),
                stop_condition=(
                    "Stop after one prespecified summary of validation residuals by "
                    "training-derived target range."
                ),
            )
        return ContextualScientistAnswer(
            response_kind="experiment_proposal",
            answer=(
                "The current artifacts do not establish causal channel importance. "
                "A controlled ablation can measure whether any selected response contributes "
                "beyond the recorded validation uncertainty."
            ),
            evidence_used=[
                f"selected design {design.get('id')}",
                f"{len(channels)} persisted response functions",
                "unchanged validation split",
            ],
            uncertainty=(
                "This offline sample proposes a test; it does not assign importance or "
                "create a measurement."
            ),
            next_action=(
                "Review the parameters and approve only if the control and stopping rule "
                "answer the scientific question."
            ),
            proposed_experiment=experiment,
        )
    if purpose == "explain_result_status":
        reasons = assessment.get("reasons") or [
            "No deterministic verification assessment exists yet."
        ]
        return ContextualScientistAnswer(
            response_kind="explanation",
            answer=f"The deterministic policy reports {assessment.get('status', 'Not evaluated')}. "
            + " ".join(reasons),
            evidence_used=[
                "versioned deterministic result-status policy",
                "linked verification report",
            ],
            uncertainty=(
                "GPT does not assign or alter this status; the explanation is limited to "
                "stored policy factors."
            ),
            next_action=assessment.get("recommended_action")
            or project["recommended_next_action"]["label"],
        )
    if purpose == "explain_generalization_gap":
        validation = selected.get("validation_primary")
        held_out = selected.get("held_out_primary")
        gap = (
            validation - held_out
            if isinstance(validation, (int, float)) and isinstance(held_out, (int, float))
            else None
        )
        return ContextualScientistAnswer(
            response_kind="explanation",
            answer=(
                f"The selected-eye validation-to-test gap is {gap:.4f}. "
                if gap is not None
                else "A validation-to-test gap is not available for the linked selected-eye model. "
            )
            + (
                "A gap is evidence of weaker group or scene generalization, not proof of one "
                "cause. Check split groups, repeated seeds, robustness, and target/class "
                "failures before changing the design."
            ),
            evidence_used=[
                "selected-eye validation metric",
                "held-out test metric",
                "group-aware split",
            ],
            uncertainty=(
                "Possible causes remain hypotheses until tested with prespecified controls."
            ),
            next_action=project["recommended_next_action"]["label"],
        )
    if purpose == "explain_channel_count":
        recommendation = context["channel_count_recommendation"]
        recommendation_uncertainty = recommendation.get("main_uncertainty")
        if not recommendation_uncertainty:
            recommendation_uncertainty = "No completed K recommendation is stored."
        return ContextualScientistAnswer(
            response_kind="explanation",
            answer=(
                "The validation-only policy recommends "
                f"{recommendation.get('recommended_balance')} channels, with "
                f"{recommendation.get('smallest_acceptable_design')} as the smallest "
                "acceptable design and "
                f"{recommendation.get('maximum_validated_performance')} for maximum "
                "validated performance. "
                f"{recommendation_uncertainty}"
            ),
            evidence_used=[
                "matched group-aware validation",
                "noninferiority policy",
                "robustness and redundancy measurements",
            ],
            uncertainty=(
                "The held-out test is not used to recommend K, and physical "
                "manufacturability remains unvalidated."
            ),
            next_action=(
                "Review the K-level evidence and record any override before retraining the model."
            ),
        )
    if purpose == "review_dataset_fit":
        dataset = context["dataset"]
        return ContextualScientistAnswer(
            response_kind="explanation",
            answer=(
                f"The active dataset is {dataset.get('name') or 'not assigned'} for the "
                f"goal: {project['scientific_goal']}. Dataset readiness and provenance can "
                "be checked, but scientific target compatibility requires matching labels, "
                "sensing geometry, wavelength coverage, and defensible groups."
            ),
            evidence_used=[
                "active dataset metadata",
                "stated scientific goal",
                "group and wavelength summary",
            ],
            uncertainty=(
                "Metadata alone cannot establish physical detectability or target validity."
            ),
            next_action=(
                "Resolve any missing target, geometry, wavelength, license, or grouping "
                "evidence in Data Lab."
            ),
        )
    if purpose == "recommend_settings":
        plan = context.get("translated_simple_plan")
        return ContextualScientistAnswer(
            response_kind="explanation",
            answer=(
                "EvoLens has generated a reviewable Simple-mode technical plan using "
                "grouped validation, sealed held-out testing, matched seeds, and "
                "deployment-aware robustness."
                if plan
                else (
                    "No translated Simple-mode plan is stored yet. Express the hardware "
                    "budget, priority, compute, variability, grouping unit, and manufacturing "
                    "preference in Design Lab first."
                )
            ),
            evidence_used=["project task", "dataset readiness", "stored Simple-mode plan"],
            uncertainty=(
                "Recommendations are starting configurations; Expert mode should be used "
                "to inspect and reproduce every generated parameter."
            ),
            next_action="Open Design Lab and review How EvoLens configured this run.",
        )
    if purpose == "suggest_data_collection":
        return ContextualScientistAnswer(
            response_kind="explanation",
            answer=(
                "Collect paired spectra and independent ground truth under the intended "
                "sensing geometry. Preserve scene, site, subject, batch, or acquisition "
                "identifiers; sample expected operating variability; record wavelength "
                "calibration and illumination; and reserve untouched groups for final "
                "evaluation."
            ),
            evidence_used=[
                "stated scientific goal",
                "deployment context",
                "group-aware validation requirements",
            ],
            uncertainty=(
                "Exact sample counts and wavelength requirements depend on effect size, "
                "class balance, geometry, and instrument characteristics that are not yet "
                "measured."
            ),
            next_action=(
                "Create a prespecified collection protocol before searching for sensor channels."
            ),
        )
    if purpose == "interpret_verification_failure":
        return ContextualScientistAnswer(
            response_kind="explanation",
            answer=(
                "Treat a failed verification check as a reason to stop promotion of the "
                "current chain. Resolve leakage or duplicate failures in Data Lab; "
                "instability, drift, or ablation failures may require a new design or model "
                "version. Do not overwrite the failed report."
            ),
            evidence_used=[
                "linked verification report",
                "deterministic report card",
                "stored robustness evidence",
            ],
            uncertainty=(
                "The appropriate loop depends on which specific deterministic check failed."
            ),
            next_action=(
                "Use the failed check to return to Data Lab, Design Lab, or Model Lab and "
                "create a new version."
            ),
        )
    if purpose == "explain_page":
        return ContextualScientistAnswer(
            response_kind="explanation",
            answer=(
                f"This is {project['current_page'].replace('_', ' ')} for "
                f"{project['scientific_goal']}. The project is at "
                f"{project['current_stage'].replace('_', ' ')}, and the next stored-state "
                f"action is {project['recommended_next_action']['label']}."
            ),
            evidence_used=["active project", "current page", "persisted evidence chain"],
            uncertainty="This offline explanation does not create or reinterpret measurements.",
            next_action=project["recommended_next_action"]["label"],
        )
    comparison = (
        f" Selected-eye held-out: {selected.get('held_out_primary')}; full-spectrum "
        f"held-out: {reference.get('held_out_primary')}."
        if selected or reference
        else ""
    )
    return ContextualScientistAnswer(
        response_kind="explanation",
        answer=(
            f"The current project stage is "
            f"{project['current_stage'].replace('_', ' ')}.{comparison}"
        ),
        evidence_used=["active project summary", "linked measured artifacts"],
        uncertainty="Offline sample only; no live model reviewed the custom wording.",
        next_action=project["recommended_next_action"]["label"],
    )


def _contextual_response_payload(record: ProjectProposalRecord) -> dict[str, Any]:
    stored = _decode(record.proposal_json, {})
    return {
        "id": record.id,
        "project_id": record.project_id,
        "purpose": record.purpose,
        "status": record.status,
        "context_checksum": record.context_checksum,
        "approval": _decode(record.approval_json, {}),
        "resulting_job_id": record.resulting_job_id,
        "created_at": record.created_at.isoformat(),
        **stored,
    }


@router.post("/projects/{project_id}/scientist/responses", status_code=status.HTTP_201_CREATED)
def contextual_scientist_response(
    project_id: str,
    value: ContextualScientistRequest,
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    project = session.get(LabProjectRecord, project_id)
    if project is None or project.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    budget = _check_call_budget(project.id, session)
    context, evidence, private_dataset = _bounded_scientist_context(
        project, value.current_page, session
    )
    if (
        private_dataset
        and os.getenv("OPENAI_API_KEY")
        and not value.explicit_private_summary_approval
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Explicit approval is required before sending the bounded private-data summary "
            "to OpenAI.",
        )
    evidence.explicit_private_summary_approval = value.explicit_private_summary_approval
    context["request"] = {"purpose": value.purpose, "question": value.question}
    serialized = _json(context)
    context_checksum = hashlib.sha256(serialized.encode()).hexdigest()
    model = os.getenv("OPENAI_MODEL", "gpt-5.6-sol")
    mode: Literal["live", "offline_sample"] = "offline_sample"
    response_id: str | None = None
    usage = {"input_tokens": 0, "output_tokens": 0}
    cost: float | None = 0.0
    if os.getenv("OPENAI_API_KEY"):
        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=45.0, max_retries=1)
        response = client.responses.parse(
            model=model,
            reasoning={"effort": "low"},
            instructions=(
                "You are the EvoLens contextual scientific collaborator. Answer the requested "
                "purpose using only the bounded project context. Clearly distinguish measured "
                "artifacts, deterministic policy conclusions, and hypotheses. Never invent a "
                "metric, channel, dataset, or physical validation claim. Do not request raw "
                "spectra. When and only when the request calls for a controlled experiment, "
                "return one falsifiable structured proposal; otherwise return an explanation. "
                "The deterministic service will independently validate any proposal."
            ),
            input=serialized,
            text_format=ContextualScientistAnswer,
            max_output_tokens=min(2_500, budget["maximum_output_tokens"]),
            verbosity="medium",
            safety_identifier=f"evl_{hashlib.sha256(project.id.encode()).hexdigest()[:24]}",
            store=False,
        )
        parsed = response.output_parsed
        if parsed is None:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "GPT-5.6 returned no structured contextual response",
            )
        answer = parsed
        mode = "live"
        model = response.model
        response_id = response.id
        input_tokens, output_tokens = _usage(response)
        usage = {"input_tokens": input_tokens, "output_tokens": output_tokens}
        cost = _estimated_cost(input_tokens, output_tokens)
        session.add(
            GptUsageRecord(
                project_id=project.id,
                purpose=f"contextual_{value.purpose}",
                mode="live",
                model=model,
                response_id=response_id,
                evidence_sha256=context_checksum,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=cost,
            )
        )
    else:
        answer = _offline_contextual_answer(value.purpose, context, evidence)
    if answer.proposed_experiment is not None:
        scientific_proposal = ScientificProposal(
            hypothesis=answer.answer,
            evidence_used=answer.evidence_used,
            uncertainty=answer.uncertainty,
            proposed_experiment=answer.proposed_experiment,
            cautions=[
                "A model-authored proposal is not a measured result.",
                "The held-out test must remain sealed during experiment selection.",
            ],
            explanation_for_human=answer.next_action,
        )
        validation = validate_proposal(scientific_proposal, evidence)
        record_status = "proposed" if validation.get("approved") else "rejected"
    else:
        validation = {
            "approved": False,
            "reasons": ["No computation was proposed; approval does not apply."],
            "validator": "evolens-allowlist-v1",
        }
        record_status = "explained"
    stored = {
        "mode": mode,
        "label": (
            "Live GPT-5.6 contextual response — not a measured result"
            if mode == "live"
            else "Offline contextual sample — live GPT-5.6 disabled"
        ),
        "model": model,
        "response_id": response_id,
        "usage": usage,
        "estimated_cost_usd": cost,
        "answer": answer.model_dump(mode="json"),
        "validation": validation,
        "execution": {
            "available": False,
            "reason": (
                "Project-context experiments require a dedicated deterministic executor "
                "before launch."
            ),
        },
        "context_manifest": {
            "schema": context["schema"],
            "current_page": value.current_page,
            "raw_data_sent": False,
            "private_summary": private_dataset,
            "private_summary_approved": value.explicit_private_summary_approval,
        },
    }
    record = ProjectProposalRecord(
        project_id=project.id,
        purpose=value.purpose,
        status=record_status,
        context_checksum=context_checksum,
        proposal_json=_json(stored),
        approval_json=_json({"approved": False}),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    _activity(
        session,
        project.id,
        "scientist_response_stored",
        "project_proposal",
        record.id,
        {"purpose": value.purpose, "mode": mode, "status": record_status},
    )
    session.commit()
    return _contextual_response_payload(record)


@router.get("/projects/{project_id}/scientist/responses")
def list_contextual_scientist_responses(
    project_id: str, session: Session = Depends(session_dependency)
) -> list[dict[str, Any]]:
    project = session.get(LabProjectRecord, project_id)
    if project is None or project.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    records = session.exec(
        select(ProjectProposalRecord)
        .where(ProjectProposalRecord.project_id == project_id)
        .order_by(col(ProjectProposalRecord.created_at).desc())
        .limit(20)
    ).all()
    return [_contextual_response_payload(record) for record in records]


@router.post("/projects/{project_id}/scientist/responses/{response_id}/approve")
def approve_contextual_scientist_response(
    project_id: str,
    response_id: str,
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    record = session.get(ProjectProposalRecord, response_id)
    if record is None or record.project_id != project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project proposal not found")
    stored = _decode(record.proposal_json, {})
    validation = stored.get("validation", {})
    if record.status != "proposed" or not validation.get("approved"):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "only a deterministically validated experiment proposal can be approved",
        )
    record.status = "approved"
    record.approval_json = _json(
        {
            "approved": True,
            "approved_at": now().isoformat(),
            "execution_available": False,
        }
    )
    session.add(record)
    _activity(
        session,
        project_id,
        "scientist_proposal_approved",
        "project_proposal",
        record.id,
    )
    session.commit()
    session.refresh(record)
    return _contextual_response_payload(record)


def _offline_dataset_specification(value: DatasetScoutGoalRequest) -> DatasetSearchSpec:
    goal = value.scientific_goal.strip()
    lowered = goal.lower()
    task = value.task_hint
    if task is None:
        task = (
            "regression"
            if any(token in lowered for token in ("estimate", "predict amount", "concentration"))
            else "classification"
        )
    words = [
        word.strip(".,:;()[]{}").lower()
        for word in goal.split()
        if len(word.strip(".,:;()[]{}")) > 3
    ]
    search_terms = list(dict.fromkeys(words))[:10] or ["spectral sensing"]
    geometry = value.sensing_geometry_hint or "Sensing geometry must be specified"
    deployment = value.deployment_hint or "Deployment conditions must be specified"
    return DatasetSearchSpec(
        phenomenon=goal,
        target=goal,
        task_type=task,
        sensing_geometry=geometry,
        sample_or_scene_unit="Scene, site, subject, batch, or acquisition must be specified",
        required_wavelength_min_nm=None,
        required_wavelength_max_nm=None,
        ground_truth_requirement=(
            "Independent labels or measured reference values paired to every eligible sample"
        ),
        environment="The intended operating environment must be specified",
        deployment_conditions=deployment,
        grouping_needs=["scene", "site", "acquisition"],
        search_terms=search_terms,
        unresolved_questions=[
            "Confirm sensing geometry and sample unit.",
            "Confirm required wavelength coverage from domain evidence.",
            "Confirm independent ground truth and grouping unit.",
        ],
    )


def _curated_scout_candidates(spec: DatasetSearchSpec, session: Session) -> list[DatasetCandidate]:
    retrieved = now().isoformat()
    candidates: list[DatasetCandidate] = []
    records = session.exec(select(DatasetRecord)).all()
    for record in records:
        manifest = _decode(record.manifest_json, {})
        wavelength_metadata: dict[str, Any] = {
            "status": manifest.get("wavelength_metadata_type", "unresolved"),
            "units": manifest.get("wavelength_units"),
            "machine_readable_coordinates_verified": False,
        }
        if record.processed_path and Path(record.processed_path).is_file():
            try:
                dataset = load_dataset(record.processed_path)
                wavelength_metadata.update(
                    {
                        "range_nm": [
                            float(np.min(dataset.wavelengths)),
                            float(np.max(dataset.wavelengths)),
                        ],
                        "bands": int(dataset.X.shape[1]),
                        "machine_readable_coordinates_verified": True,
                    }
                )
            except (DatasetValidationError, OSError, ValueError):
                pass
        license_name = manifest.get("license_name")
        commercial_value = str(manifest.get("commercial_use_status", "")).lower()
        commercial: Literal["permitted", "prohibited", "unclear"] = "unclear"
        if "prohibited" in commercial_value:
            commercial = "prohibited"
        elif "permitted" in commercial_value:
            commercial = "permitted"
        redistribution: Literal["permitted", "restricted", "unclear"] = (
            "restricted"
            if "noncommercial" in str(manifest.get("usage_restrictions", "")).lower()
            else "permitted"
            if license_name
            else "unclear"
        )
        target_names = manifest.get("target_names") or []
        candidate = DatasetCandidate(
            id=f"curated:{record.id}",
            source="curated_registry",
            institution=str(manifest.get("source_organization") or "Not reported"),
            title=record.display_name,
            persistent_identifier=manifest.get("DOI_or_persistent_identifier"),
            version=record.version,
            retrieved_at=retrieved,
            landing_page=manifest.get("official_source"),
            license=license_name,
            license_url=manifest.get("license_reference"),
            commercial_use_status=commercial,
            redistribution_status=redistribution,
            attribution=manifest.get("attribution_text"),
            description=str(manifest.get("description") or ""),
            subjects=[
                str(manifest.get("domain") or ""),
                *[str(item) for item in target_names],
            ],
            target_metadata=(
                f"Targets: {', '.join(str(item) for item in target_names)}. "
                f"{manifest.get('labels_description', '')}"
            ),
            supported_task_types=(
                [manifest["task_type"]]
                if manifest.get("task_type") in {"classification", "regression"}
                else []
            ),
            sensing_geometry=(
                f"{manifest.get('domain', '')}; {manifest.get('spatial_format', '')}; "
                f"{manifest.get('spectral_format', '')}"
            ),
            grouping_metadata=manifest.get("grouping_strategy"),
            wavelength_metadata=wavelength_metadata,
            adapter_readiness="supported",
            states={
                "downloadable": bool(manifest.get("official_source")),
                "installed": bool(record.installed),
            },
            limitations=[
                str(manifest.get("usage_restrictions") or "Review source rights."),
                "A curated adapter does not make the dataset compatible with every goal.",
            ],
        )
        candidates.append(score_candidate(candidate, spec))
    return candidates


@router.post("/dataset-scout/specifications", status_code=status.HTTP_201_CREATED)
def create_dataset_scout_specification(
    value: DatasetScoutGoalRequest,
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    project = session.get(LabProjectRecord, value.project_id) if value.project_id else None
    if value.project_id and (project is None or project.deleted_at is not None):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    model = os.getenv("OPENAI_MODEL", "gpt-5.6-sol")
    serialized = value.model_dump_json()
    mode: Literal["live", "offline_sample"] = "offline_sample"
    response_id: str | None = None
    usage = {"input_tokens": 0, "output_tokens": 0}
    if os.getenv("OPENAI_API_KEY"):
        budget = _check_call_budget(value.project_id, session)
        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=45.0, max_retries=1)
        response = client.responses.parse(
            model=model,
            reasoning={"effort": "low"},
            instructions=(
                "Structure the user's scientific sensing goal for metadata discovery. Do "
                "not name or invent a dataset, wavelength range, ground truth, or sensor. "
                "Unknown requirements must remain in unresolved_questions. Search terms "
                "should describe the phenomenon, target, geometry, and spectral modality."
            ),
            input=serialized,
            text_format=DatasetSearchSpec,
            max_output_tokens=min(1_800, budget["maximum_output_tokens"]),
            verbosity="medium",
            safety_identifier=(
                "evl_"
                + hashlib.sha256((value.project_id or "dataset-scout").encode()).hexdigest()[:24]
            ),
            store=False,
        )
        specification = response.output_parsed
        if specification is None:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "GPT-5.6 returned no structured dataset search specification",
            )
        mode = "live"
        model = response.model
        response_id = response.id
        input_tokens, output_tokens = _usage(response)
        usage = {"input_tokens": input_tokens, "output_tokens": output_tokens}
        session.add(
            GptUsageRecord(
                project_id=value.project_id,
                purpose="dataset_scout_specification",
                mode="live",
                model=model,
                response_id=response_id,
                evidence_sha256=hashlib.sha256(serialized.encode()).hexdigest(),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_usd=_estimated_cost(input_tokens, output_tokens),
            )
        )
    else:
        specification = _offline_dataset_specification(value)
    payload = {
        "mode": mode,
        "label": (
            "Live GPT-5.6 search specification — review before search"
            if mode == "live"
            else "Offline search-specification sample — live GPT-5.6 disabled"
        ),
        "model": model,
        "response_id": response_id,
        "usage": usage,
        "specification": specification.model_dump(mode="json"),
        "requires_user_review": True,
        "raw_data_sent": False,
    }
    if project is not None:
        record = ProjectProposalRecord(
            project_id=project.id,
            purpose="dataset_scout_specification",
            status="structured",
            context_checksum=hashlib.sha256(serialized.encode()).hexdigest(),
            proposal_json=_json(payload),
        )
        session.add(record)
        _activity(
            session,
            project.id,
            "dataset_search_specified",
            "project_proposal",
            record.id,
            {"mode": mode},
        )
    session.commit()
    return payload


@router.post("/dataset-scout/searches")
def search_dataset_scout(
    value: DatasetScoutSearchRequest,
    session: Session = Depends(session_dependency),
) -> dict[str, Any]:
    if value.project_id:
        project = session.get(LabProjectRecord, value.project_id)
        if project is None or project.deleted_at is not None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    candidates = _curated_scout_candidates(value.specification, session)
    source_errors: list[dict[str, str]] = []
    if value.include_external_sources:
        external, source_errors = search_authoritative_sources(
            value.specification,
            limit_per_source=value.limit_per_source,
        )
        candidates.extend(external)
    candidates.sort(key=lambda item: (-item.compatibility_score, item.title.lower(), item.id))
    usable = [item for item in candidates if item.usable]
    return {
        "schema": "evolens.dataset-scout-results/v1",
        "searched_at": now().isoformat(),
        "specification": value.specification.model_dump(mode="json"),
        "candidates": [item.model_dump(mode="json") for item in candidates],
        "usable_candidate_count": len(usable),
        "source_errors": source_errors,
        "authoritative_sources": [
            {
                "name": "DataCite Public REST API",
                "api": "https://api.datacite.org/dois",
                "documentation": "https://support.datacite.org/docs/api",
                "role": "Findable dataset DOI metadata; no authentication for public search.",
            },
            {
                "name": "NASA Earthdata CMR Search",
                "api": "https://cmr.earthdata.nasa.gov/search/collections.umm_json",
                "documentation": (
                    "https://cmr.earthdata.nasa.gov/search/site/docs/search/api.html"
                ),
                "role": "NASA collection metadata and granule availability discovery.",
            },
        ],
        "safety": {
            "arbitrary_search_engine_scraping": False,
            "automatic_download": False,
            "automatic_gallery_addition": False,
            "hard_rejections_preserved": True,
        },
        "data_collection_plan": (data_collection_plan(value.specification) if not usable else None),
    }


@router.get("/gpt/status")
def gpt_status(
    project_id: str | None = None, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    return {
        "mode": "live_ready" if os.getenv("OPENAI_API_KEY") else "offline_sample",
        "label": (
            "Live GPT-5.6 Sol ready"
            if os.getenv("OPENAI_API_KEY")
            else "Offline sample state — add OPENAI_API_KEY to enable live calls"
        ),
        "model": os.getenv("OPENAI_MODEL", "gpt-5.6-sol"),
        "api_key_present": bool(os.getenv("OPENAI_API_KEY")),
        "api_key_exposed_to_frontend": False,
        "budget": _budget_status(project_id, session),
    }


@router.post("/gpt/connection-test")
def gpt_connection_test(session: Session = Depends(session_dependency)) -> dict[str, Any]:
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "OPENAI_API_KEY is not configured; EvoLens remains in labeled offline mode",
        )
    model = os.getenv("OPENAI_MODEL", "gpt-5.6-sol")
    client = OpenAI(api_key=key, timeout=30.0, max_retries=1)
    response = client.responses.create(
        model=model,
        reasoning={"effort": "none"},
        input="Reply with exactly: EvoLens connection verified.",
        max_output_tokens=32,
        store=False,
    )
    input_tokens, output_tokens = _usage(response)
    cost = _estimated_cost(input_tokens, output_tokens)
    record = GptUsageRecord(
        purpose="connection_test",
        mode="live",
        model=response.model,
        response_id=response.id,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=cost,
    )
    session.add(record)
    session.commit()
    return {
        "status": "connected",
        "model": response.model,
        "response_id": response.id,
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
        "estimated_cost_usd": cost,
        "cost_note": (
            "Calculated from configured per-million-token rates."
            if cost is not None
            else "Not calculated because pricing rates are not configured; no price is invented."
        ),
        "key_exposed_to_frontend": False,
    }


@router.post("/gpt/onboarding")
def gpt_onboarding(
    value: OnboardingRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    budget = _check_call_budget(value.project_id, session)
    model = os.getenv("OPENAI_MODEL", "gpt-5.6-sol")
    evidence = value.model_dump(mode="json")
    serialized = _json(evidence)
    if len(serialized.encode()) > budget["maximum_input_tokens"] * 4:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "onboarding context exceeds project token guard",
        )
    if not os.getenv("OPENAI_API_KEY"):
        draft = OnboardingDraft(
            task="needs_clarification",
            target=value.target or "Target must be confirmed by the scientist",
            expected_data=[
                "Spectra or a hyperspectral cube",
                "Band coordinates or wavelength metadata",
            ],
            required_ground_truth=[
                "Independent labels or measured reference values",
                "Scene/site/group identifiers",
            ],
            sensing_geometry=value.sensing_geometry
            or "Specify distance, field of view, and illumination geometry",
            possible_confounders=[
                "illumination",
                "site/scene shift",
                "sample preparation",
                "label leakage",
            ],
            wavelength_needs=(
                "Do not claim exact wavelengths until a compatible public or uploaded "
                "dataset is mapped."
            ),
            deployment_requirements=[
                value.deployment_constraints
                or "Channel count, latency, and physical constraints must be specified"
            ],
            validation_plan=[
                "group-aware train/validation/test split",
                "trivial and shuffled-label controls",
                "robustness and calibration checks",
            ],
            scientific_risks=[
                "insufficient ground truth",
                "domain shift",
                "software evidence mistaken for physical validation",
            ],
            public_data_recommendation=(
                "Review the verified HYPSO and OSSL examples, then choose a "
                "domain-compatible public source."
            ),
            paired_data_recommendation=(
                "Collect paired spectra and ground truth under the intended sensing geometry."
            ),
            feasibility_warning=(
                "Offline sample only. A live model has not reviewed this goal, and no "
                "sensor is being invented."
            ),
        )
        return {
            "mode": "offline_sample",
            "label": "Offline onboarding sample — live GPT-5.6 disabled",
            "model": model,
            "response_id": None,
            "usage": {"input_tokens": 0, "output_tokens": 0},
            "estimated_cost_usd": 0.0,
            "draft": draft.model_dump(mode="json"),
        }
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=45.0, max_retries=1)
    response = client.responses.parse(
        model=model,
        reasoning={"effort": "low"},
        instructions=(
            "Convert the user's spectral sensing goal into a cautious structured draft. "
            "Do not invent detectability, wavelengths, datasets, metrics, or a finished sensor. "
            "Identify required paired ground truth, confounders, group-safe validation, "
            "and physical-validation limits. "
            "The user must approve the draft before experiments."
        ),
        input=serialized,
        text_format=OnboardingDraft,
        max_output_tokens=min(2_000, budget["maximum_output_tokens"]),
        store=False,
    )
    parsed_draft = response.output_parsed
    if parsed_draft is None:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "GPT-5.6 returned no structured onboarding draft"
        )
    input_tokens, output_tokens = _usage(response)
    cost = _estimated_cost(input_tokens, output_tokens)
    record = GptUsageRecord(
        project_id=value.project_id,
        purpose="guided_onboarding",
        mode="live",
        model=response.model,
        response_id=response.id,
        evidence_sha256=hashlib.sha256(serialized.encode()).hexdigest(),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=cost,
    )
    session.add(record)
    session.commit()
    return {
        "mode": "live",
        "label": "Live GPT-5.6 onboarding draft — user approval required",
        "model": response.model,
        "response_id": response.id,
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
        "estimated_cost_usd": cost,
        "draft": parsed_draft.model_dump(mode="json"),
    }
