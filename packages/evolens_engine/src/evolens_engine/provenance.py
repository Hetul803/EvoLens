"""Dataset and runtime provenance manifests."""

from __future__ import annotations

import hashlib
import importlib.metadata
import platform
import sys
from pathlib import Path
from typing import Any

from .datasets import SpectralDataset
from .splits import DataSplit
from .tasks import TaskSpec


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dataset_manifest(dataset: SpectralDataset) -> dict[str, Any]:
    source = Path(dataset.source_path) if dataset.source_path else None
    metadata = dataset.metadata
    return {
        "dataset_id": dataset.dataset_id,
        "source_filename": source.name if source else None,
        "source_file_sha256": file_sha256(source) if source and source.is_file() else None,
        "summary": dataset.summary(),
        "wavelength_metadata": dataset.wavelength_metadata.to_dict(),
        "declared_source": metadata.get("source"),
        "declared_license": metadata.get("license"),
        "declared_citation": metadata.get("citation"),
        "provenance_complete": bool(metadata.get("source") and metadata.get("license")),
        "private_data_included": False,
    }


def runtime_manifest() -> dict[str, Any]:
    packages = {}
    for name in ("numpy", "pandas", "scipy", "scikit-learn", "evolens"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = "workspace"
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "packages": packages,
    }


def split_manifest(split: DataSplit, task: TaskSpec) -> dict[str, Any]:
    return {
        **split.to_dict(),
        "task": task.to_dict(),
        "selection_policy": (
            "train fitting and validation selection only; test opened after selection"
        ),
    }
