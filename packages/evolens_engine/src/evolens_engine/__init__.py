"""Deterministic, leakage-aware scientific core for EvoLens."""

from .datasets import (
    DatasetValidationError,
    SpectralDataset,
    WavelengthMetadata,
    load_csv,
    load_dataset,
    load_npz,
    validate_dataset,
)
from .demo import export_candidate, initialize_demo, load_demo_artifact, run_evolution
from .genome import Channel, Genome
from .tasks import TaskSpec

__version__ = "0.1.0"

__all__ = [
    "Channel",
    "DatasetValidationError",
    "Genome",
    "SpectralDataset",
    "TaskSpec",
    "WavelengthMetadata",
    "export_candidate",
    "initialize_demo",
    "load_csv",
    "load_dataset",
    "load_demo_artifact",
    "load_npz",
    "run_evolution",
    "validate_dataset",
]
