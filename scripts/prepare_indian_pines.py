"""Validate a user-supplied Indian Pines pair into an index-only spatial derivative."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from evolens_engine.datasets import WavelengthMetadata, save_npz, validate_dataset
from scipy.io import loadmat

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "indian-pines"
OUTPUT = ROOT / "data" / "processed" / "indian-pines-v1.npz"
MANIFEST_OUTPUT = ROOT / "data" / "processed" / "indian-pines-v1.preprocessing.json"
MAX_SOURCE_BYTES = 1024 * 1024 * 1024
SEED = 5603


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def git_revision() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=False, capture_output=True, text=True
    )
    return result.stdout.strip() or "uncommitted"


def _source(path: Path, *, ndim: int, preferred: tuple[str, ...]) -> np.ndarray:
    if not path.is_file() or path.suffix.lower() != ".mat":
        raise FileNotFoundError(f"Guided import requires the MATLAB file: {path}")
    if path.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError(f"Indian Pines source exceeds {MAX_SOURCE_BYTES} bytes: {path.name}")
    values = loadmat(path, simplify_cells=False)
    for key in preferred:
        value = values.get(key)
        if (
            isinstance(value, np.ndarray)
            and value.ndim == ndim
            and np.issubdtype(value.dtype, np.number)
        ):
            return value
    candidates = [
        value
        for key, value in values.items()
        if not key.startswith("__")
        and isinstance(value, np.ndarray)
        and value.ndim == ndim
        and np.issubdtype(value.dtype, np.number)
    ]
    if len(candidates) != 1:
        raise ValueError(f"Could not identify one {ndim}D numeric array in {path.name}")
    return candidates[0]


def prepare(
    *,
    raw_dir: Path = RAW,
    output: Path = OUTPUT,
    manifest_output: Path = MANIFEST_OUTPUT,
    spatial_block: tuple[int, int] = (12, 12),
) -> dict[str, object]:
    cube_path = raw_dir / "Indian_pines_corrected.mat"
    labels_path = raw_dir / "Indian_pines_gt.mat"
    cube = np.asarray(
        _source(cube_path, ndim=3, preferred=("indian_pines_corrected", "Indian_pines")),
        dtype=np.float64,
    )
    labels = np.asarray(
        _source(labels_path, ndim=2, preferred=("indian_pines_gt", "Indian_pines_gt")),
        dtype=np.int64,
    )
    if cube.shape[:2] != labels.shape:
        raise ValueError("Indian Pines cube and label map spatial dimensions do not match")
    if not np.isfinite(cube).all() or not np.isfinite(labels).all():
        raise ValueError("Indian Pines source contains missing or non-finite values")
    if np.any(labels < 0):
        raise ValueError("Indian Pines labels cannot be negative")
    labeled = labels > 0
    if np.unique(labels[labeled]).size < 2:
        raise ValueError("Indian Pines guided import requires at least two labeled classes")

    rows, columns = np.indices(labels.shape)
    block_h, block_w = spatial_block
    if block_h <= 0 or block_w <= 0:
        raise ValueError("spatial block dimensions must be positive")
    blocks_per_row = int(np.ceil(labels.shape[1] / block_w))
    block_ids = (rows // block_h) * blocks_per_row + columns // block_w
    sample_rows, sample_columns = np.nonzero(labeled)
    sample_ids = np.asarray(
        [
            f"row-{row:03d}-col-{column:03d}"
            for row, column in zip(sample_rows, sample_columns, strict=True)
        ],
        dtype="U32",
    )
    raw_files = {
        path.name: {"sha256": digest(path), "bytes": path.stat().st_size}
        for path in (cube_path, labels_path)
    }
    metadata = {
        "dataset_id": "indian-pines",
        "dataset_version": "1992-aviris",
        "task_type": "classification",
        "target": "land-cover class",
        "target_labels": [str(value) for value in np.unique(labels[labeled]).tolist()],
        "wavelength_metadata_type": "band_index_only",
        "wavelength_status": "index_only",
        "group_column": "spatial_block_id",
        "spatial_block_shape": [block_h, block_w],
        "split_strategy": "group_stratified",
        "preprocessing_version": "evolens-indian-pines-v1",
        "seed": SEED,
        "source": ("https://www.ehu.eus/ccwintco/index.php/Hyperspectral_Remote_Sensing_Scenes"),
        "license": "unclear — guided local import only",
        "citation": (
            "Indian Pines AVIRIS benchmark; retain the citation supplied with the "
            "user's legally obtained source copy."
        ),
        "background_label": 0,
        "hardware_readiness_grade": "D",
        "raw_files": raw_files,
    }
    dataset = validate_dataset(
        cube[labeled],
        np.arange(1, cube.shape[2] + 1, dtype=np.float64),
        labels[labeled],
        groups=block_ids[labeled],
        sample_ids=sample_ids,
        spatial_shape=labels.shape,
        cube=cube,
        spatial_target=labels,
        metadata=metadata,
        wavelength_metadata=WavelengthMetadata(
            unit=None, status="index_only", source="indian_pines_band_order"
        ),
        source_path=str(cube_path),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    save_npz(dataset, output)
    preprocessing: dict[str, object] = {
        **metadata,
        "created_at": datetime.now(UTC).isoformat(),
        "code_commit": git_revision(),
        "raw_files": raw_files,
        "selection": {
            "background_excluded_from_supervised_samples": True,
            "background_preserved_in_spatial_artifacts": True,
            "sample_count": dataset.n_samples,
            "class_count": int(np.unique(dataset.y).size),
            "group_count": int(np.unique(dataset.groups).size),
            "band_count": dataset.n_bands,
            "spatial_shape": list(labels.shape),
        },
        "output": {"path": str(output), "sha256": digest(output)},
    }
    manifest_output.parent.mkdir(parents=True, exist_ok=True)
    manifest_output.write_text(json.dumps(preprocessing, indent=2) + "\n", encoding="utf-8")
    return preprocessing


if __name__ == "__main__":
    print(json.dumps(prepare()["selection"], indent=2))
