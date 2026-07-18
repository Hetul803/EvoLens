"""Typed local persistence for EvoLens runs and audit evidence."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlmodel import Field, SQLModel


def identifier() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(UTC)


class DatasetRecord(SQLModel, table=True):
    id: str = Field(primary_key=True)
    version: str
    display_name: str
    manifest_json: str
    installed: bool = False
    processed_path: str | None = None
    checksum: str | None = None
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class ProjectRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    name: str
    description: str = ""
    created_at: datetime = Field(default_factory=now)


class RunRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str | None = Field(default=None, index=True)
    dataset_id: str = Field(index=True)
    status: str = Field(default="created", index=True)
    config_json: str
    result_json: str | None = None
    error: str | None = None
    cancel_requested: bool = False
    seed: int
    code_version: str
    created_at: datetime = Field(default_factory=now)
    started_at: datetime | None = None
    completed_at: datetime | None = None


class GenerationRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    run_id: str = Field(index=True)
    generation: int = Field(index=True)
    event_json: str
    created_at: datetime = Field(default_factory=now)


class GenomeRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    run_id: str = Field(index=True)
    genome_hash: str = Field(index=True)
    genome_json: str
    generation: int
    parent_hashes_json: str = "[]"


class CandidateEvaluationRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    run_id: str = Field(index=True)
    genome_hash: str = Field(index=True)
    split_fingerprint: str
    preprocessing_version: str
    metrics_validation_json: str
    metrics_test_json: str | None = None
    objectives_json: str
    selected: bool = False
    created_at: datetime = Field(default_factory=now)


class ParetoSnapshotRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    run_id: str = Field(index=True)
    generation: int = Field(index=True)
    candidate_hashes_json: str
    created_at: datetime = Field(default_factory=now)


class RobustnessExperimentRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    run_id: str = Field(index=True)
    genome_hash: str = Field(index=True)
    experiment_type: str
    config_json: str
    result_json: str | None = None
    status: str = "created"
    created_at: datetime = Field(default_factory=now)


class ScientistProposalRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    run_id: str = Field(index=True)
    mode: str
    model: str
    response_id: str | None = None
    request_manifest_json: str
    proposal_json: str
    validation_decision_json: str
    status: str = "proposed"
    executed_experiment_id: str | None = None
    resulting_metrics_json: str | None = None
    created_at: datetime = Field(default_factory=now)


class ExportedPackageRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    run_id: str = Field(index=True)
    path: str
    sha256: str
    manifest_json: str
    created_at: datetime = Field(default_factory=now)


class AuditEventRecord(SQLModel, table=True):
    id: str = Field(default_factory=identifier, primary_key=True)
    entity_type: str = Field(index=True)
    entity_id: str = Field(index=True)
    event_type: str
    payload_json: str = "{}"
    created_at: datetime = Field(default_factory=now)


class LabProjectRecord(SQLModel, table=True):
    """Expanded project lifecycle kept separate from the legacy Build Week table."""

    __tablename__ = "lab_projects_v2"

    id: str = Field(default_factory=identifier, primary_key=True)
    name: str
    objective: str
    mode: str = "simple"
    task_type: str | None = None
    dataset_id: str | None = Field(default=None, index=True)
    status: str = "draft"
    settings_json: str = "{}"
    warnings_json: str = "[]"
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class DataImportRecord(SQLModel, table=True):
    __tablename__ = "data_imports_v2"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str | None = Field(default=None, index=True)
    status: str = "inspected"
    source_directory: str
    file_names_json: str
    inspection_json: str
    mapping_json: str | None = None
    canonical_path: str | None = None
    summary_json: str | None = None
    checksum: str | None = None
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class ModelExperimentRecord(SQLModel, table=True):
    __tablename__ = "model_experiments_v2"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str | None = Field(default=None, index=True)
    dataset_id: str = Field(index=True)
    model_name: str
    task_type: str
    status: str = "created"
    config_json: str
    result_json: str | None = None
    artifact_path: str | None = None
    code_version: str
    created_at: datetime = Field(default_factory=now)
    completed_at: datetime | None = None


class ChannelExperimentRecord(SQLModel, table=True):
    __tablename__ = "channel_experiments_v2"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str | None = Field(default=None, index=True)
    dataset_id: str = Field(index=True)
    method: str
    status: str = "created"
    config_json: str
    result_json: str | None = None
    code_version: str
    created_at: datetime = Field(default_factory=now)
    completed_at: datetime | None = None


class VerificationReportRecord(SQLModel, table=True):
    __tablename__ = "verification_reports_v2"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str | None = Field(default=None, index=True)
    model_experiment_id: str = Field(index=True)
    status: str = "created"
    report_json: str | None = None
    code_version: str
    created_at: datetime = Field(default_factory=now)
    completed_at: datetime | None = None


class InferenceRecord(SQLModel, table=True):
    __tablename__ = "inference_runs_v2"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str | None = Field(default=None, index=True)
    model_experiment_id: str = Field(index=True)
    status: str = "created"
    input_manifest_json: str
    result_json: str | None = None
    predictions_path: str | None = None
    created_at: datetime = Field(default_factory=now)
    completed_at: datetime | None = None


class GptUsageRecord(SQLModel, table=True):
    __tablename__ = "gpt_usage_v2"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str | None = Field(default=None, index=True)
    purpose: str
    mode: str
    model: str
    response_id: str | None = None
    evidence_sha256: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float | None = None
    created_at: datetime = Field(default_factory=now)
