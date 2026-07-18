"""Safe declarative Algorithm Forge schemas and trusted pipeline compiler."""

from __future__ import annotations

from typing import Any, Literal

from evolens_engine.modeling import ComputeBudget, train_model
from pydantic import BaseModel, ConfigDict, Field, model_validator

PreprocessingName = Literal["snv", "smoothing", "derivative", "scaling"]
BlockType = Literal[
    "pca",
    "pls",
    "gaussian_channels",
    "conv1d",
    "conv2d",
    "conv3d",
    "pooling",
    "residual",
    "attention",
    "mlp",
]


class AlgorithmBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: BlockType
    width: int = Field(default=32, ge=2, le=256)
    depth: int = Field(default=1, ge=1, le=6)
    kernel_size: int = Field(default=3, ge=1, le=15)
    channels: int | None = Field(default=None, ge=1, le=12)


class AlgorithmSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    task_type: Literal["classification", "regression"]
    preprocessing: list[PreprocessingName] = Field(default_factory=list, max_length=6)
    blocks: list[AlgorithmBlock] = Field(min_length=1, max_length=12)
    loss: Literal["cross_entropy", "mse", "huber"]
    optimizer: Literal["adamw", "sgd"] = "adamw"
    scheduler: Literal["reduce_on_plateau", "cosine", "none"] = "reduce_on_plateau"
    uncertainty_ensemble: int = Field(default=1, ge=1, le=5)
    epochs: int = Field(default=20, ge=1, le=100)
    batch_size: int = Field(default=64, ge=8, le=512)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)

    @model_validator(mode="after")
    def task_contract(self) -> AlgorithmSpec:
        if self.task_type == "classification" and self.loss != "cross_entropy":
            raise ValueError("classification AlgorithmSpec requires cross_entropy")
        if self.task_type == "regression" and self.loss == "cross_entropy":
            raise ValueError("regression AlgorithmSpec cannot use cross_entropy")
        spatial = {block.type for block in self.blocks} & {"conv2d", "conv3d"}
        if len(spatial) > 1:
            raise ValueError("one AlgorithmSpec cannot mix 2D and 3D spatial convolutions")
        return self


class ResearchDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=160)
    algorithm_description: str = Field(min_length=1, max_length=8_000)
    pseudocode: str = Field(min_length=1, max_length=8_000)
    mathematical_objective: str = Field(min_length=1, max_length=5_000)
    expected_benefits: list[str] = Field(default_factory=list, max_length=20)
    falsification_tests: list[str] = Field(min_length=1, max_length=20)
    proposed_unit_tests: list[str] = Field(min_length=1, max_length=30)
    source_code_draft: str = Field(default="", max_length=30_000)
    label: Literal[
        "Research implementation draft\nHuman review and sandbox validation required"
    ] = "Research implementation draft\nHuman review and sandbox validation required"
    executable: Literal[False] = False


def compile_algorithm(spec: AlgorithmSpec) -> dict[str, Any]:
    """Resolve a spec to trusted internal components without dynamic imports or eval."""

    block_types = [block.type for block in spec.blocks]
    estimated_units = sum(block.width * block.depth for block in spec.blocks)
    if estimated_units > 1_536:
        raise ValueError("AlgorithmSpec exceeds the trusted resource envelope")
    if "conv3d" in block_types:
        model_name = "cnn3d_cube"
    elif "conv2d" in block_types:
        model_name = "cnn2d_patch"
    elif "conv1d" in block_types:
        model_name = "cnn1d"
    elif "gaussian_channels" in block_types:
        model_name = "differentiable_gaussian"
    elif any(block in block_types for block in ("mlp", "attention", "residual")):
        model_name = "mlp"
    elif "pls" in block_types and spec.task_type == "regression":
        model_name = "pls"
    else:
        model_name = "logistic_regression" if spec.task_type == "classification" else "ridge"
    gaussian = next((block for block in spec.blocks if block.type == "gaussian_channels"), None)
    return {
        "status": "validated",
        "model_name": model_name,
        "preprocessing": list(dict.fromkeys(spec.preprocessing)),
        "differentiable_channels": gaussian.channels if gaussian else None,
        "estimated_units": estimated_units,
        "resource_limits": {
            "epochs": spec.epochs,
            "batch_size": spec.batch_size,
            "ensemble_members": spec.uncertainty_ensemble,
        },
        "safety": {
            "trusted_components_only": True,
            "arbitrary_code_execution": False,
            "shell_execution": False,
            "dynamic_imports": False,
        },
    }


def execute_algorithm(spec: AlgorithmSpec, dataset_path: str, output_path: str) -> dict[str, Any]:
    compiled = compile_algorithm(spec)
    result = train_model(
        dataset_path,
        compiled["model_name"],
        spec.task_type,
        seed=spec.seed,
        preprocessing=compiled["preprocessing"],
        budget=ComputeBudget(
            epochs=spec.epochs,
            patience=min(5, spec.epochs),
            batch_size=spec.batch_size,
        ),
        output_path=output_path,
        differentiable_channels=compiled["differentiable_channels"],
    )
    return {"spec": spec.model_dump(mode="json"), "compiled": compiled, "result": result}


def validate_research_draft(draft: ResearchDraft) -> dict[str, Any]:
    return {
        "status": "stored_not_executed",
        "label": draft.label,
        "executable": False,
        "review_required": True,
        "source_bytes": len(draft.source_code_draft.encode()),
    }
