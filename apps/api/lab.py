"""Expanded project, data, model, verification, inference, and GPT laboratory routes."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Literal

import numpy as np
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
from evolens_engine.verification import verify_model
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session, col, select

from apps.api.database import session_dependency
from apps.api.forge import (
    AlgorithmSpec,
    ResearchDraft,
    compile_algorithm,
    execute_algorithm,
    validate_research_draft,
)
from apps.api.models import (
    ChannelExperimentRecord,
    DataImportRecord,
    DatasetRecord,
    GptUsageRecord,
    InferenceRecord,
    LabProjectRecord,
    ModelExperimentRecord,
    VerificationReportRecord,
    now,
)

ROOT = Path(__file__).resolve().parents[2]
LAB_DIR = ROOT / ".evolens" / "lab"
IMPORT_DIR = LAB_DIR / "imports"
MODEL_DIR = LAB_DIR / "models"
INFERENCE_DIR = LAB_DIR / "inference"
MAX_UPLOAD_BYTES = int(os.getenv("EVOLENS_MAX_UPLOAD_BYTES", str(250 * 1024 * 1024)))
router = APIRouter(prefix="/lab", tags=["complete-lab"])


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
    status: Literal["draft", "data_ready", "modeled", "verified", "inference_ready"] | None = None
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


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    value: ProjectCreate, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = LabProjectRecord(
        name=value.name,
        objective=value.objective,
        mode=value.mode,
        task_type=value.task_type,
        dataset_id=value.dataset_id,
        status="data_ready" if value.dataset_id else "draft",
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return _project_payload(record)


@router.get("/projects")
def list_projects(session: Session = Depends(session_dependency)) -> list[dict[str, Any]]:
    records = session.exec(
        select(LabProjectRecord).order_by(col(LabProjectRecord.updated_at).desc())
    ).all()
    return [_project_payload(record) for record in records]


@router.get("/projects/{project_id}")
def get_project(project_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    record = session.get(LabProjectRecord, project_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    payload = _project_payload(record)
    payload["model_experiments"] = [
        {"id": item.id, "model_name": item.model_name, "status": item.status}
        for item in session.exec(
            select(ModelExperimentRecord).where(ModelExperimentRecord.project_id == project_id)
        ).all()
    ]
    payload["verification_reports"] = [
        {"id": item.id, "status": item.status, "model_experiment_id": item.model_experiment_id}
        for item in session.exec(
            select(VerificationReportRecord).where(
                VerificationReportRecord.project_id == project_id
            )
        ).all()
    ]
    payload["gpt_budget"] = _budget_status(project_id, session)
    return payload


@router.patch("/projects/{project_id}")
def update_project(
    project_id: str, value: ProjectUpdate, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(LabProjectRecord, project_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "project not found")
    for key, item in value.model_dump(exclude_unset=True).items():
        if key == "settings":
            record.settings_json = _json(item)
        else:
            setattr(record, key, item)
    record.updated_at = now()
    session.add(record)
    session.commit()
    session.refresh(record)
    return _project_payload(record)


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
            project.updated_at = now()
            session.add(project)
    session.add(record)
    session.commit()
    return {"id": record.id, "status": record.status, "checksum": record.checksum, **summary}


def _create_model_record(
    value: ModelTrainRequest | ModelCompareRequest, session: Session, model_name: str
) -> tuple[ModelExperimentRecord, Path]:
    record = ModelExperimentRecord(
        project_id=value.project_id,
        dataset_id=value.dataset_id,
        model_name=model_name,
        task_type=value.task_type,
        status="running",
        config_json=value.model_dump_json(),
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
    dataset_path = _dataset_path(value.dataset_id, session)
    record, artifact = _create_model_record(value, session, value.model_name)
    try:
        result = train_model(
            dataset_path,
            value.model_name,
            value.task_type,
            seed=value.seed,
            preprocessing=list(value.preprocessing),
            budget=value.budget.engine(),
            output_path=artifact,
        )
    except (ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.result_json = _json({"error": str(error)})
        session.add(record)
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.status = "completed"
    record.result_json = _json(result)
    record.artifact_path = str(artifact)
    record.completed_at = now()
    session.add(record)
    if value.project_id:
        project = session.get(LabProjectRecord, value.project_id)
        if project:
            project.status = "modeled"
            _merge_project_settings(project, selected_model_experiment_id=record.id)
            project.updated_at = now()
            session.add(project)
    session.commit()
    return {"id": record.id, "status": record.status, **result}


@router.post("/models/compare", status_code=status.HTTP_201_CREATED)
def compare_models(
    value: ModelCompareRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    dataset_path = _dataset_path(value.dataset_id, session)
    record, artifact = _create_model_record(value, session, "automatic_comparison")
    try:
        result = automatic_model_comparison(
            dataset_path,
            value.task_type,
            seed=value.seed,
            thorough=value.thorough,
            include_neural=value.include_neural,
            budget=value.budget.engine(),
            output_path=artifact,
        )
    except (ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.result_json = _json({"error": str(error)})
        session.add(record)
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.model_name = str(result["selected_model"])
    record.status = "completed"
    record.result_json = _json(result)
    record.artifact_path = str(artifact)
    record.completed_at = now()
    session.add(record)
    if value.project_id:
        project = session.get(LabProjectRecord, value.project_id)
        if project:
            project.status = "modeled"
            _merge_project_settings(project, selected_model_experiment_id=record.id)
            project.updated_at = now()
            session.add(project)
    session.commit()
    return {"id": record.id, "status": record.status, **result}


@router.get("/models/{experiment_id}")
def get_model(experiment_id: str, session: Session = Depends(session_dependency)) -> dict[str, Any]:
    record = session.get(ModelExperimentRecord, experiment_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "model experiment not found")
    return {
        "id": record.id,
        "project_id": record.project_id,
        "dataset_id": record.dataset_id,
        "model_name": record.model_name,
        "task_type": record.task_type,
        "status": record.status,
        "result": _decode(record.result_json, None),
        "artifact_available": bool(record.artifact_path and Path(record.artifact_path).is_file()),
    }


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
    dataset_path = _dataset_path(value.dataset_id, session)
    record = ChannelExperimentRecord(
        project_id=value.project_id,
        dataset_id=value.dataset_id,
        method=value.method,
        status="running",
        config_json=value.model_dump_json(),
        code_version=_code_version(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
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
    except (ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.result_json = _json({"error": str(error)})
        session.add(record)
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.status = "completed"
    record.result_json = _json(result)
    record.completed_at = now()
    session.add(record)
    session.commit()
    return {"id": record.id, "status": record.status, **result}


@router.post("/verification", status_code=status.HTTP_201_CREATED)
def run_verification(
    value: VerificationRequest, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    experiment = session.get(ModelExperimentRecord, value.model_experiment_id)
    if experiment is None or experiment.status != "completed" or not experiment.artifact_path:
        raise HTTPException(status.HTTP_409_CONFLICT, "completed model experiment is required")
    record = VerificationReportRecord(
        project_id=value.project_id,
        model_experiment_id=experiment.id,
        status="running",
        code_version=_code_version(),
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    try:
        experiment_config = _decode(experiment.config_json, {})
        report = verify_model(
            _dataset_path(experiment.dataset_id, session),
            experiment.artifact_path,
            experiment.task_type,  # type: ignore[arg-type]
            seed=int(experiment_config.get("seed", 42)),
            repeated_seeds=value.repeated_seeds,
        )
    except (ValueError, DatasetValidationError) as error:
        record.status = "failed"
        record.report_json = _json({"error": str(error)})
        session.add(record)
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.status = "completed"
    record.report_json = _json(report)
    record.completed_at = now()
    session.add(record)
    if value.project_id:
        project = session.get(LabProjectRecord, value.project_id)
        if project:
            project.status = "verified"
            _merge_project_settings(
                project,
                selected_model_experiment_id=experiment.id,
                selected_verification_report_id=record.id,
            )
            project.updated_at = now()
            session.add(project)
    session.commit()
    return {"id": record.id, **report}


@router.get("/verification/{report_id}")
def get_verification(
    report_id: str, session: Session = Depends(session_dependency)
) -> dict[str, Any]:
    record = session.get(VerificationReportRecord, report_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "verification report not found")
    return {"id": record.id, "status": record.status, "report": _decode(record.report_json, None)}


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
    )
    session.add(record)
    session.commit()
    session.refresh(record)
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
    except (DatasetValidationError, ValueError, OSError) as error:
        record.status = "failed"
        record.result_json = _json({"error": str(error)})
        session.add(record)
        session.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    record.status = "completed"
    record.result_json = _json(result)
    record.predictions_path = str(prediction_path)
    record.completed_at = now()
    session.add(record)
    if project_id:
        project = session.get(LabProjectRecord, project_id)
        if project:
            project.status = "inference_ready"
            _merge_project_settings(
                project,
                selected_model_experiment_id=model_experiment_id,
                selected_inference_id=record.id,
            )
            project.updated_at = now()
            session.add(project)
    session.commit()
    return {"id": record.id, "download_url": f"/lab/inference/{record.id}/download", **result}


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
