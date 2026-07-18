"""Public request schemas for the EvoLens laboratory API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TaskType = Literal["regression", "classification"]


class TaskSpecRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_type: TaskType
    target: str = Field(min_length=1, max_length=120)
    target_labels: list[str] = Field(default_factory=list, max_length=100)
    primary_metric: str
    secondary_metrics: list[str] = Field(default_factory=list, max_length=20)
    split_strategy: Literal[
        "grouped_train_validation_test",
        "group_stratified",
        "scene_held_out",
        "spatial_block",
        "connected_region",
        "stratified",
        "random_warned_fallback",
    ]
    group_column: str | None = None
    class_weighting: Literal["balanced", "none"] = "balanced"
    estimator_family: Literal["linear", "nonlinear"] = "linear"
    preprocessing: list[str] = Field(default_factory=list, max_length=20)


class RunConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    task: TaskSpecRequest
    fixed_k: int | None = Field(default=4, ge=1, le=12)
    variable_k_min: int | None = Field(default=None, ge=1, le=12)
    variable_k_max: int | None = Field(default=None, ge=1, le=12)
    population_size: int = Field(default=12, ge=4, le=100)
    generations: int = Field(default=5, ge=1, le=50)
    seed: int = Field(default=5600, ge=0, le=2**31 - 1)
    noise_level: float = Field(default=0.02, ge=0, le=0.5)
    fwhm_min: float = Field(default=8.0, gt=0, le=200)
    fwhm_max: float = Field(default=45.0, gt=0, le=300)
    min_channel_separation: float = Field(default=8.0, ge=0, le=300)
    max_pairwise_overlap: float = Field(default=0.7, ge=0, le=1)
    estimator: Literal[
        "ridge", "extra_trees_regressor", "logistic_regression", "extra_trees_classifier"
    ] = "ridge"
    objective_priorities: dict[str, float] = Field(
        default_factory=lambda: {
            "validation_performance": 1.0,
            "noise_robustness": 0.5,
            "overlap": 0.2,
            "manufacturability": 0.2,
        }
    )

    @model_validator(mode="after")
    def valid_channel_mode(self) -> RunConfigRequest:
        variable = self.variable_k_min is not None or self.variable_k_max is not None
        if variable:
            if self.variable_k_min is None or self.variable_k_max is None:
                raise ValueError("variable K requires both minimum and maximum")
            if self.variable_k_min > self.variable_k_max:
                raise ValueError("variable K minimum cannot exceed maximum")
        if self.fwhm_min > self.fwhm_max:
            raise ValueError("minimum FWHM cannot exceed maximum FWHM")
        task_estimators = {
            "regression": {"ridge", "extra_trees_regressor"},
            "classification": {"logistic_regression", "extra_trees_classifier"},
        }
        if self.estimator not in task_estimators[self.task.task_type]:
            raise ValueError("estimator does not match task type")
        return self


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2_000)


class ScientistEvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    task_type: TaskType
    dataset_id: str
    sample_count: int = Field(ge=1)
    group_count: int | None = Field(default=None, ge=1)
    wavelength_min: float | None = None
    wavelength_max: float | None = None
    metric_units: Literal["nm", "band_index"] = "nm"
    run_configuration: dict[str, Any] = Field(default_factory=dict)
    aggregate_metrics: dict[str, Any] = Field(default_factory=dict)
    pareto_candidates: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    robustness_summary: dict[str, Any] = Field(default_factory=dict)
    ablation_results: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    failure_slices: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    explicit_private_summary_approval: bool = False

    @model_validator(mode="after")
    def compact_only(self) -> ScientistEvidenceRequest:
        serialized = self.model_dump_json()
        if len(serialized.encode()) > 64_000:
            raise ValueError("scientist evidence exceeds the 64 KB compact-summary limit")
        lowered = serialized.lower()
        forbidden = ('"raw_spectra"', '"raw_rows"', '"x"', '"target_records"')
        if any(token in lowered for token in forbidden):
            raise ValueError("raw spectra or target records are not valid scientist evidence")
        return self


class RobustnessRequest(BaseModel):
    genome_hash: str
    noise_levels: list[float] = Field(default=[0.01, 0.03, 0.05], max_length=10)
    drift_nm: list[float] = Field(default=[1.0, 3.0, 5.0], max_length=10)
    width_perturbation: float = Field(default=0.1, ge=0, le=0.5)
    include_dropout: bool = True
    include_quantization: bool = True
