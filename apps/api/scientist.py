"""Task-aware, schema-constrained GPT-5.6 experimental scientist."""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Literal

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, model_validator

from apps.api.schemas import ScientistEvidenceRequest

ExperimentType = Literal[
    "wavelength_window_search",
    "bandwidth_sweep",
    "channel_count_comparison",
    "noise_stress_test",
    "channel_ablation",
    "reseed_validation",
    "local_refinement",
    "baseline_comparison",
    "class_failure_analysis",
    "group_holdout_validation",
    "spatial_holdout_validation",
    "target_range_analysis",
    "cross_dataset_transfer_probe",
]


class ProposedExperiment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    experiment_type: ExperimentType
    parameters: dict[str, Any]
    control: str = Field(min_length=1, max_length=1_000)
    expected_observation: str = Field(min_length=1, max_length=1_000)
    falsification_condition: str = Field(min_length=1, max_length=1_000)
    stop_condition: str = Field(min_length=1, max_length=1_000)

    @model_validator(mode="after")
    def no_executable_payload(self) -> ProposedExperiment:
        lowered = {key.lower() for key in self.parameters}
        forbidden = {"code", "shell", "command", "script", "python", "executable"}
        if lowered & forbidden:
            raise ValueError("experiment parameters cannot include executable content")
        return self


class ScientificProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypothesis: str = Field(min_length=1, max_length=2_000)
    evidence_used: list[str] = Field(min_length=1, max_length=20)
    uncertainty: str = Field(min_length=1, max_length=1_000)
    proposed_experiment: ProposedExperiment
    cautions: list[str] = Field(default_factory=list, max_length=20)
    explanation_for_human: str = Field(min_length=1, max_length=3_000)


class ProposalEnvelope(BaseModel):
    mode: Literal["live", "offline_sample"]
    label: str
    model: str
    response_id: str | None
    proposal: ScientificProposal
    validation: dict[str, Any]
    request_manifest: dict[str, Any]


class ScientificInterpretation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interpretation: str = Field(min_length=1, max_length=2_000)
    evidence_used: list[str] = Field(min_length=1, max_length=20)
    uncertainty: str = Field(min_length=1, max_length=1_000)
    next_step: str = Field(min_length=1, max_length=1_000)


PARAMETER_ALLOWLIST: dict[str, set[str]] = {
    "wavelength_window_search": {"center", "half_width", "steps", "generations", "population"},
    "bandwidth_sweep": {"channel_index", "fwhm_values", "seeds"},
    "channel_count_comparison": {"channel_counts", "seeds"},
    "noise_stress_test": {"noise_levels", "seeds"},
    "channel_ablation": {"channel_indices", "retrain"},
    "reseed_validation": {"seeds"},
    "local_refinement": {"radius", "steps", "generations", "population"},
    "baseline_comparison": {"baselines", "random_repeats"},
    "class_failure_analysis": {"class_labels", "minimum_samples"},
    "group_holdout_validation": {"group_count", "seeds"},
    "spatial_holdout_validation": {"block_size", "seeds"},
    "target_range_analysis": {"quantiles", "minimum_samples"},
    "cross_dataset_transfer_probe": {"target_dataset_id", "maximum_samples"},
}
DETERMINISTIC_EXECUTORS = {"channel_ablation", "target_range_analysis"}


def validate_proposal(
    proposal: ScientificProposal, evidence: ScientistEvidenceRequest
) -> dict[str, Any]:
    experiment = proposal.proposed_experiment
    parameters = experiment.parameters
    unknown = set(parameters) - PARAMETER_ALLOWLIST[experiment.experiment_type]
    reasons: list[str] = []
    if unknown:
        reasons.append(f"unknown parameters: {', '.join(sorted(unknown))}")
    serialized = json.dumps(parameters)
    if len(serialized.encode()) > 8_000:
        reasons.append("parameter payload exceeds 8 KB")
    for name in ("generations", "population", "seeds", "steps", "random_repeats"):
        value = parameters.get(name)
        values = value if isinstance(value, list) else [value] if value is not None else []
        limits = {
            "generations": 50,
            "population": 100,
            "seeds": 10,
            "steps": 50,
            "random_repeats": 50,
        }
        if any(not isinstance(item, int) or item < 1 or item > limits[name] for item in values):
            reasons.append(f"{name} is outside the compute allowlist")
    if "noise_levels" in parameters and any(
        not isinstance(value, (int, float)) or value < 0 or value > 0.5
        for value in parameters["noise_levels"]
    ):
        reasons.append("noise levels must be within [0, 0.5]")
    if (
        "center" in parameters
        and evidence.wavelength_min is not None
        and evidence.wavelength_max is not None
    ):
        center = parameters["center"]
        if (
            not isinstance(center, (int, float))
            or not evidence.wavelength_min <= center <= evidence.wavelength_max
        ):
            reasons.append("wavelength center is outside the measured dataset range")
    task_specific = {
        "classification": {"class_failure_analysis", "spatial_holdout_validation"},
        "regression": {"target_range_analysis"},
    }
    opposite = "classification" if evidence.task_type == "regression" else "regression"
    if experiment.experiment_type in task_specific[opposite]:
        reasons.append("experiment type does not match the measured task")
    if experiment.experiment_type not in DETERMINISTIC_EXECUTORS:
        reasons.append("no deterministic prototype executor is registered for this experiment")
    if "channel_indices" in parameters and any(
        not isinstance(index, int) or index < 0 or index >= 12
        for index in parameters["channel_indices"]
    ):
        reasons.append("channel indices must be integers within [0, 11]")
    if "retrain" in parameters and not isinstance(parameters["retrain"], bool):
        reasons.append("retrain must be a boolean")
    if "quantiles" in parameters:
        quantiles = parameters["quantiles"]
        if (
            not isinstance(quantiles, list)
            or len(quantiles) < 3
            or any(
                not isinstance(value, (int, float)) or not 0 <= value <= 1 for value in quantiles
            )
            or quantiles != sorted(set(quantiles))
            or quantiles[0] != 0
            or quantiles[-1] != 1
        ):
            reasons.append("quantiles must be unique, increasing, and cover [0, 1]")
    minimum_samples = parameters.get("minimum_samples")
    if minimum_samples is not None and (
        not isinstance(minimum_samples, int) or not 5 <= minimum_samples <= 10_000
    ):
        reasons.append("minimum_samples must be within [5, 10000]")
    return {"approved": not reasons, "reasons": reasons, "validator": "evolens-allowlist-v1"}


def offline_proposal(evidence: ScientistEvidenceRequest) -> ScientificProposal:
    if evidence.task_type == "classification":
        channel_count = int(
            evidence.pareto_candidates[0].get("channel_count", 4)
            if evidence.pareto_candidates
            else 4
        )
        experiment = ProposedExperiment(
            experiment_type="channel_ablation",
            parameters={"channel_indices": list(range(channel_count)), "retrain": True},
            control="The selected evolved eye evaluated on the unchanged validation scenes.",
            expected_observation=(
                "At least one channel may contribute disproportionately to macro F1 "
                "on the weakest class."
            ),
            falsification_condition=(
                "All ablations remain within the recorded seed variation of the control."
            ),
            stop_condition=(
                "Stop after every channel has been disabled once on the identical split."
            ),
        )
        hypothesis = (
            "One channel may be carrying most of the evidence for the weakest sea–land–cloud class."
        )
        evidence_used = [
            "validation confusion matrix",
            "per-class metrics",
            "recorded ablation summary",
        ]
    else:
        experiment = ProposedExperiment(
            experiment_type="target_range_analysis",
            parameters={"quantiles": [0.0, 0.25, 0.5, 0.75, 1.0], "minimum_samples": 30},
            control="The selected evolved eye evaluated on the unchanged grouped validation split.",
            expected_observation=(
                "Residual magnitude may differ across measured organic-carbon ranges."
            ),
            falsification_condition=(
                "Every target range has overlapping error intervals and similar normalized error."
            ),
            stop_condition=(
                "Stop after the fixed validation predictions are summarized once by "
                "target quantile."
            ),
        )
        hypothesis = (
            "The compact soil eye may be less reliable at the sparsely represented ends "
            "of the target range."
        )
        evidence_used = [
            "validation residual summary",
            "target distribution",
            "source-group counts",
        ]
    return ScientificProposal(
        hypothesis=hypothesis,
        evidence_used=evidence_used,
        uncertainty=(
            "This is a prerecorded interface sample and has not inspected the current run "
            "through a live model call."
        ),
        proposed_experiment=experiment,
        cautions=[
            "Only deterministic execution can produce a measured result.",
            "Validation evidence must not be promoted to held-out test evidence.",
        ],
        explanation_for_human=(
            "Approve only after checking the evidence package and bounded parameters. "
            "EvoLens, not the language model, will execute and score the experiment."
        ),
    )


def create_proposal(evidence: ScientistEvidenceRequest) -> ProposalEnvelope:
    model = os.getenv("OPENAI_MODEL", "gpt-5.6-sol")
    compact = evidence.model_dump(mode="json")
    serialized_evidence = json.dumps(compact, separators=(",", ":"), sort_keys=True)
    request_manifest = {
        "dataset_id": evidence.dataset_id,
        "task_type": evidence.task_type,
        "sample_count": evidence.sample_count,
        "group_count": evidence.group_count,
        "evidence_sha256": hashlib.sha256(serialized_evidence.encode()).hexdigest(),
        "evidence_bytes": len(serialized_evidence.encode()),
        "private_summary_approved": evidence.explicit_private_summary_approval,
        "raw_data_sent": False,
    }
    if not os.getenv("OPENAI_API_KEY"):
        proposal = offline_proposal(evidence)
        return ProposalEnvelope(
            mode="offline_sample",
            label="Sample scientist report — live GPT-5.6 disabled",
            model=model,
            response_id=None,
            proposal=proposal,
            validation=validate_proposal(proposal, evidence),
            request_manifest=request_manifest,
        )

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=45.0)
    response = client.responses.parse(
        model=model,
        instructions=(
            "You are the EvoLens experimental scientist. Use only the supplied measured "
            "aggregate evidence. Propose one bounded, falsifiable allowlisted experiment. "
            "Never invent metrics, request raw data, promote validation evidence to test "
            "evidence, or include code/shell commands. State uncertainty."
        ),
        input=serialized_evidence,
        text_format=ScientificProposal,
        max_output_tokens=2_500,
        store=True,
    )
    parsed = response.output_parsed
    if parsed is None:
        raise ValueError("GPT-5.6 returned no parsed scientific proposal")
    return ProposalEnvelope(
        mode="live",
        label="Live GPT-5.6 scientist proposal — not an experimental result",
        model=response.model,
        response_id=response.id,
        proposal=parsed,
        validation=validate_proposal(parsed, evidence),
        request_manifest=request_manifest,
    )


def interpret_result(proposal: ScientificProposal, measured: dict[str, Any]) -> dict[str, Any]:
    """Interpret a compact deterministic result without creating any measurement."""

    model = os.getenv("OPENAI_MODEL", "gpt-5.6-sol")
    compact = {
        "hypothesis": proposal.hypothesis,
        "experiment": proposal.proposed_experiment.model_dump(mode="json"),
        "measured_result": measured,
    }
    serialized = json.dumps(compact, separators=(",", ":"), sort_keys=True)
    if len(serialized.encode()) > 64_000:
        raise ValueError("scientist interpretation evidence exceeds 64 KB")
    if not os.getenv("OPENAI_API_KEY"):
        measurements = list(measured.get("measurements", []))
        if measured.get("experiment_type") == "channel_ablation" and measurements:
            strongest = min(measurements, key=lambda item: float(item["absolute_change"]))
            observation = (
                f"channel {int(strongest['channel_index']) + 1} produced the largest "
                f"measured primary-score change ({float(strongest['absolute_change']):+.3f})"
            )
        elif measurements:
            eligible = [item for item in measurements if item.get("rmse") is not None]
            strongest = max(eligible, key=lambda item: float(item["rmse"])) if eligible else None
            observation = (
                f"the highest measured range RMSE was {float(strongest['rmse']):.3f}"
                if strongest
                else "the declared sample floor prevented a range comparison"
            )
        else:
            observation = "the deterministic executor returned no measured conditions"
        interpretation = ScientificInterpretation(
            interpretation=(
                "Sample post-experiment interpretation — live GPT-5.6 disabled. "
                f"On the unchanged validation split, {observation}."
            ),
            evidence_used=[
                "deterministic control metrics",
                "allowlisted experiment measurements",
            ],
            uncertainty=(
                "This prerecorded interpretation template did not make a model call and "
                "does not generalize beyond the recorded split."
            ),
            next_step=(
                "Review the measured conditions and repeat with a prespecified seed only "
                "if that follow-up is approved."
            ),
        )
        return {
            "mode": "offline_sample",
            "model": model,
            "response_id": None,
            **interpretation.model_dump(mode="json"),
        }

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=45.0)
    response = client.responses.parse(
        model=model,
        instructions=(
            "Interpret only the supplied deterministic measurement. Distinguish measured "
            "evidence from inference, state uncertainty, and do not invent or alter metrics."
        ),
        input=serialized,
        text_format=ScientificInterpretation,
        max_output_tokens=2_000,
        store=True,
    )
    parsed = response.output_parsed
    if parsed is None:
        raise ValueError("GPT-5.6 returned no parsed result interpretation")
    return {
        "mode": "live",
        "model": response.model,
        "response_id": response.id,
        **parsed.model_dump(mode="json"),
    }
