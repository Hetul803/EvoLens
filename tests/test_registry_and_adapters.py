from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from evolens_engine.datasets import load_dataset
from evolens_engine.registry import DatasetManifest, load_dataset_manifest
from evolens_engine.splits import make_split
from evolens_engine.tasks import TaskSpec
from pydantic import ValidationError
from scipy.io import savemat

from scripts.prepare_indian_pines import prepare

ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_every_dataset_manifest_satisfies_typed_contract() -> None:
    manifests = [
        load_dataset_manifest(path)
        for path in sorted((ROOT / "datasets" / "manifests").glob("*.json"))
    ]
    assert {item.id for item in manifests} == {
        "hypso1-sea-land-cloud",
        "indian-pines",
        "ossl-icraf-isric-visnir",
    }
    index_only = next(item for item in manifests if item.id == "indian-pines")
    assert index_only.wavelength_metadata_type == "band_index_only"
    assert index_only.hardware_readiness_grade == "D"
    assert index_only.download_method == "guided_user_import"


def test_manifest_rejects_unknown_wavelength_semantics() -> None:
    raw = json.loads(
        (ROOT / "datasets" / "manifests" / "indian_pines_guided_import.json").read_text()
    )
    raw["wavelength_metadata_type"] = "invented_exact_centers"
    with pytest.raises(ValidationError):
        DatasetManifest.model_validate(raw)


def test_indian_pines_guided_adapter_is_spatial_grouped_and_reproducible(
    tmp_path: Path,
) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    rng = np.random.default_rng(5603)
    cube = rng.normal(size=(24, 24, 8)).astype(np.float32)
    labels = np.zeros((24, 24), dtype=np.uint8)
    labels[2:12, 2:12] = 1
    labels[2:12, 12:22] = 2
    labels[12:22, 2:12] = 3
    labels[12:22, 12:22] = 4
    savemat(raw / "Indian_pines_corrected.mat", {"indian_pines_corrected": cube})
    savemat(raw / "Indian_pines_gt.mat", {"indian_pines_gt": labels})
    output = tmp_path / "processed" / "indian-pines-v1.npz"
    sidecar = tmp_path / "processed" / "indian-pines-v1.preprocessing.json"

    first = prepare(
        raw_dir=raw,
        output=output,
        manifest_output=sidecar,
        spatial_block=(6, 6),
    )
    first_hash = _sha256(output)
    second = prepare(
        raw_dir=raw,
        output=output,
        manifest_output=sidecar,
        spatial_block=(6, 6),
    )
    assert first_hash == _sha256(output)
    assert first["output"]["sha256"] == second["output"]["sha256"]

    dataset = load_dataset(output)
    assert dataset.n_samples == 400
    assert dataset.n_bands == 8
    assert 0 not in np.unique(dataset.y)
    assert dataset.spatial_target is not None and 0 in np.unique(dataset.spatial_target)
    assert dataset.wavelength_metadata.status == "index_only"
    assert dataset.wavelength_metadata.can_display_nm is False
    split = make_split(
        dataset,
        strategy="group_stratified",
        seed=5603,
        task=TaskSpec("classification"),
    )
    split.validate(dataset)
    assert split.group_aware is True
