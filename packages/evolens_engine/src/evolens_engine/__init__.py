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
from .deployment import DeploymentProfile, HardwareProfileProvider, measure_deployment_profile
from .genome import Channel, Genome
from .registry import DatasetManifest, load_dataset_manifest
from .tasks import TaskSpec

__version__ = "0.1.0"

__all__ = [
    "Channel",
    "DatasetValidationError",
    "DatasetManifest",
    "DeploymentProfile",
    "Genome",
    "HardwareProfileProvider",
    "SpectralDataset",
    "TaskSpec",
    "WavelengthMetadata",
    "export_candidate",
    "initialize_demo",
    "load_csv",
    "load_dataset",
    "load_dataset_manifest",
    "load_demo_artifact",
    "load_npz",
    "measure_deployment_profile",
    "run_evolution",
    "validate_dataset",
]
