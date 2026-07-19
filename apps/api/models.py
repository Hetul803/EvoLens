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
    """Durable project container for the connected scientific evidence chain."""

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
    archived: bool = False
    deleted_at: datetime | None = None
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
    dataset_version_id: str | None = Field(default=None, index=True)
    preprocessing_version_id: str | None = Field(default=None, index=True)
    split_version_id: str | None = Field(default=None, index=True)
    input_mode: str = Field(default="legacy_unlinked", index=True)
    sensor_design_id: str | None = Field(default=None, index=True)
    response_curve_json: str | None = None
    transformed_input_checksum: str | None = None
    relationship_status: str = Field(default="legacy_unlinked", index=True)
    seed_json: str = "{}"
    reference_model_id: str | None = Field(default=None, index=True)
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
    dataset_version_id: str | None = Field(default=None, index=True)
    preprocessing_version_id: str | None = Field(default=None, index=True)
    split_version_id: str | None = Field(default=None, index=True)
    response_curve_json: str | None = None
    transformed_input_checksum: str | None = None
    relationship_status: str = Field(default="legacy_unlinked", index=True)
    assessment_json: str | None = None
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
    dataset_version_id: str | None = Field(default=None, index=True)
    preprocessing_version_id: str | None = Field(default=None, index=True)
    split_version_id: str | None = Field(default=None, index=True)
    sensor_design_id: str | None = Field(default=None, index=True)
    input_mode: str = Field(default="legacy_unlinked", index=True)
    relationship_status: str = Field(default="legacy_unlinked", index=True)
    assessment_json: str | None = None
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
    dataset_version_id: str | None = Field(default=None, index=True)
    preprocessing_version_id: str | None = Field(default=None, index=True)
    split_version_id: str | None = Field(default=None, index=True)
    sensor_design_id: str | None = Field(default=None, index=True)
    input_mode: str = Field(default="legacy_unlinked", index=True)
    relationship_status: str = Field(default="legacy_unlinked", index=True)
    compatibility_json: str | None = None
    prediction_checksum: str | None = None
    created_at: datetime = Field(default_factory=now)
    completed_at: datetime | None = None


class ProjectExportRecord(SQLModel, table=True):
    """Immutable project evidence-chain export."""

    __tablename__ = "project_exports_v3"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str = Field(index=True)
    dataset_version_id: str = Field(index=True)
    preprocessing_version_id: str = Field(index=True)
    split_version_id: str = Field(index=True)
    sensor_design_id: str | None = Field(default=None, index=True)
    model_experiment_id: str = Field(index=True)
    verification_report_id: str = Field(index=True)
    inference_result_id: str | None = Field(default=None, index=True)
    status: str = Field(default="created", index=True)
    manifest_json: str
    artifact_path: str | None = None
    artifact_checksum: str | None = None
    code_version: str
    created_at: datetime = Field(default_factory=now)
    completed_at: datetime | None = None


class ChannelCountRecommendationRecord(SQLModel, table=True):
    """Immutable matched-validation K search and deterministic recommendation."""

    __tablename__ = "channel_count_recommendations_v3"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str = Field(index=True)
    dataset_id: str = Field(index=True)
    dataset_version_id: str = Field(index=True)
    status: str = Field(default="created", index=True)
    config_json: str
    result_json: str | None = None
    selected_k: int | None = None
    selected_design_id: str | None = Field(default=None, index=True)
    code_version: str
    created_at: datetime = Field(default_factory=now)
    completed_at: datetime | None = None


class JobRecord(SQLModel, table=True):
    """Durable state for local scientific computation."""

    __tablename__ = "jobs_v3"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str | None = Field(default=None, index=True)
    job_type: str = Field(index=True)
    status: str = Field(default="queued", index=True)
    progress: float = 0.0
    stage: str = "queued"
    configuration_json: str = "{}"
    artifact_ids_json: str = "[]"
    log_json: str = "[]"
    error_json: str | None = None
    cancellation_requested: bool = False
    recovery_status: str = "not_required"
    deduplication_key: str | None = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=now)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime = Field(default_factory=now)


class ProjectActivityRecord(SQLModel, table=True):
    """Append-only project version history and activity feed."""

    __tablename__ = "project_activity_v3"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str = Field(index=True)
    event_type: str = Field(index=True)
    entity_type: str
    entity_id: str | None = Field(default=None, index=True)
    payload_json: str = "{}"
    created_at: datetime = Field(default_factory=now)


class ProjectProposalRecord(SQLModel, table=True):
    """GPT-authored proposal kept structurally separate from measured evidence."""

    __tablename__ = "project_proposals_v3"

    id: str = Field(default_factory=identifier, primary_key=True)
    project_id: str = Field(index=True)
    purpose: str
    status: str = "proposed"
    context_checksum: str
    proposal_json: str
    approval_json: str = "{}"
    resulting_job_id: str | None = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=now)


class SchemaMigrationRecord(SQLModel, table=True):
    """Applied additive local schema migrations."""

    __tablename__ = "schema_migrations"

    version: str = Field(primary_key=True)
    description: str
    applied_at: datetime = Field(default_factory=now)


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
