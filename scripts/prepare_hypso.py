"""Prepare a checksummed, calibrated, scene-held-out HYPSO-1 showcase derivative."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from evolens_engine.datasets import save_npz_payload

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "hypso1"
OUTPUT = ROOT / "data" / "showcases" / "hypso1-sea-land-cloud-v1.npz"
MANIFEST_OUTPUT = ROOT / "data" / "showcases" / "hypso1-sea-land-cloud-v1.preprocessing.json"
SEED = 5601
REMOVED_BANDS = [0, 1, 2, 3, 106, 107, 108, 109]
SCENE_SPLITS = {
    "bangladesh_2022-10-26T04-02-56Z": "train",
    "gobabeb_2022-09-18T08-49-33Z": "train",
    "incheon_2022-08-27T01-50-09Z": "train",
    "erie_2022-08-27T16-05-37Z": "validation",
    "venice_2022-09-21T09-30-26Z": "test",
}


def digest(path: Path, algorithm: str = "sha256") -> str:
    hasher = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def git_revision() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=False, capture_output=True, text=True
    )
    return result.stdout.strip() or "uncommitted"


def prepare(max_per_class_per_scene: int = 600) -> dict[str, object]:
    try:
        from hypso import Hypso1
    except ImportError as exc:
        raise RuntimeError("Install the data extra first: pip install -e '.[data]'") from exc

    rng = np.random.default_rng(SEED)
    all_X: list[np.ndarray] = []
    all_y: list[np.ndarray] = []
    all_groups: list[np.ndarray] = []
    all_sample_ids: list[np.ndarray] = []
    raw_manifest: dict[str, object] = {}
    class_counts: dict[str, dict[str, int]] = {}
    wavelengths: np.ndarray | None = None
    spatial_cube: np.ndarray | None = None
    spatial_y: np.ndarray | None = None
    spatial_scene = "venice_2022-09-21T09-30-26Z"

    for scene, split in SCENE_SPLITS.items():
        cube_path = RAW / f"{scene}-l1a.nc"
        label_path = RAW / f"{scene}-slc-labels.bin"
        if not cube_path.exists() or not label_path.exists():
            raise FileNotFoundError(f"Fetch HYPSO-1 before preparing: missing {scene}")

        capture = Hypso1(cube_path, verbose=False)
        capture.generate_l1b_cube(coeff_type="moved")
        cube = np.asarray(capture.l1b_cube, dtype=np.float32)
        labels = np.fromfile(label_path, dtype=np.uint8).reshape(capture.spatial_dimensions)
        current_wavelengths = np.asarray(capture.wavelengths, dtype=np.float64)
        keep = np.array([i for i in range(current_wavelengths.size) if i not in REMOVED_BANDS])
        cube = cube[:, :, keep]
        current_wavelengths = current_wavelengths[keep]
        if wavelengths is None:
            wavelengths = current_wavelengths
        elif not np.allclose(wavelengths, current_wavelengths, rtol=0, atol=1e-8):
            raise ValueError(
                "Selected HYPSO scenes do not share the same calibrated wavelength grid"
            )

        flat_cube = cube.reshape(-1, cube.shape[-1])
        flat_labels = labels.reshape(-1)
        chosen: list[np.ndarray] = []
        counts: dict[str, int] = {}
        for label, name in enumerate(("sea", "land", "cloud")):
            valid = np.flatnonzero((flat_labels == label) & np.isfinite(flat_cube).all(axis=1))
            if valid.size:
                indices = rng.choice(
                    valid, size=min(max_per_class_per_scene, valid.size), replace=False
                )
                chosen.append(np.sort(indices))
                counts[name] = int(indices.size)
            else:
                counts[name] = 0
        selected = np.concatenate(chosen)
        selected.sort()
        rows, columns = np.unravel_index(selected, capture.spatial_dimensions)
        all_X.append(flat_cube[selected])
        all_y.append(flat_labels[selected])
        all_groups.append(np.repeat(scene, selected.size))
        all_sample_ids.append(
            np.array([f"{scene}:{r}:{c}" for r, c in zip(rows, columns, strict=True)])
        )
        class_counts[scene] = counts

        if scene == spatial_scene:
            spatial_cube = cube[::20, ::20]
            spatial_y = labels[::20, ::20]

        raw_manifest[cube_path.name] = {
            "sha256": digest(cube_path),
            "bytes": cube_path.stat().st_size,
            "split": split,
        }
        raw_manifest[label_path.name] = {
            "sha256": digest(label_path),
            "bytes": label_path.stat().st_size,
            "split": split,
        }

    assert wavelengths is not None and spatial_cube is not None and spatial_y is not None
    X = np.concatenate(all_X).astype(np.float32)
    y = np.concatenate(all_y).astype(np.uint8)
    groups = np.concatenate(all_groups)
    sample_ids = np.concatenate(all_sample_ids)
    if not np.isfinite(X).all():
        raise ValueError("HYPSO derivative contains non-finite radiance")

    metadata = {
        "dataset_id": "hypso1-sea-land-cloud",
        "dataset_version": "1.0",
        "task_type": "classification",
        "target": "sea_land_cloud",
        "target_labels": ["sea", "land", "cloud"],
        "wavelength_metadata_type": "verified_sensor_calibration",
        "wavelength_units": "nm",
        "group_column": "capture_id",
        "split_strategy": "scene_held_out",
        "scene_splits": SCENE_SPLITS,
        "preprocessing_version": "evolens-hypso1-v1",
        "seed": SEED,
        "source": (
            "https://dataverse.no/dataset.xhtml?persistentId=doi:10.18710/ZR0MVS&version=1.0"
        ),
        "license": "CC BY-NC-SA 4.0",
        "citation": (
            "Alvarez Justo, Jon (2026). HYPSO-1 Sea-Land-Cloud Labeled Dataset. "
            "DataverseNO, V1. https://doi.org/10.18710/ZR0MVS"
        ),
        "source_doi": "10.18710/ZR0MVS",
        "raw_files": raw_manifest,
        "calibration": {"hypso": "26.5.1", "coeff_type": "moved"},
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    save_npz_payload(
        {
            "X": X,
            "wavelengths": wavelengths,
            "y": y,
            "groups": groups,
            "sample_ids": sample_ids,
            "cube": spatial_cube,
            "spatial_shape": np.asarray(spatial_y.shape),
            "spatial_y": spatial_y,
            "metadata": json.dumps(metadata, sort_keys=True),
        },
        OUTPUT,
    )
    preprocessing = {
        **metadata,
        "created_at": datetime.now(UTC).isoformat(),
        "code_commit": git_revision(),
        "hypso_package_version": importlib.metadata.version("hypso"),
        "hypso1_calibration_package_version": importlib.metadata.version("hypso1-calibration"),
        "raw_files": raw_manifest,
        "selection": {
            "scene_count": len(SCENE_SPLITS),
            "sample_count": int(y.size),
            "class_counts_by_scene": class_counts,
            "maximum_per_class_per_scene": max_per_class_per_scene,
            "band_count": int(wavelengths.size),
            "removed_band_indices": REMOVED_BANDS,
            "removed_band_reason": (
                "Dataset authors' documented model preprocessing excludes edge bands "
                "0–3 and 106–109."
            ),
            "wavelength_min_nm": float(wavelengths.min()),
            "wavelength_max_nm": float(wavelengths.max()),
            "spatial_scene": spatial_scene,
            "spatial_stride": 20,
        },
        "output": {"path": str(OUTPUT.relative_to(ROOT)), "sha256": digest(OUTPUT)},
    }
    MANIFEST_OUTPUT.write_text(json.dumps(preprocessing, indent=2) + "\n")
    return preprocessing


if __name__ == "__main__":
    result = prepare()
    print(json.dumps(result["selection"], indent=2))
