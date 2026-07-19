"""Prepare the real OSSL ICRAF–ISRIC VisNIR showcase derivative."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from evolens_engine.datasets import save_npz_payload

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "ossl"
OUTPUT = ROOT / "data" / "showcases" / "ossl-icraf-isric-visnir-v1.npz"
MANIFEST_OUTPUT = ROOT / "data" / "showcases" / "ossl-icraf-isric-visnir-v1.preprocessing.json"
SOURCE_CODE = "ICRAF.ISRIC"
TARGET = "oc_usda.c729_w.pct"
SEED = 5602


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


def prepare() -> dict[str, object]:
    visnir_path = RAW / "ossl_visnir_L0_v1.2.csv.gz"
    lab_path = RAW / "ossl_soillab_L1_v1.2.csv.gz"
    site_path = RAW / "ossl_soilsite_L0_v1.2.csv.gz"
    for path in (visnir_path, lab_path, site_path):
        if not path.exists():
            raise FileNotFoundError(f"Fetch OSSL before preparing: missing {path}")

    lab = pd.read_csv(
        lab_path,
        usecols=["dataset.code_ascii_txt", "id.layer_uuid_txt", TARGET],
    )
    lab = lab.loc[lab["dataset.code_ascii_txt"].eq(SOURCE_CODE)].dropna(subset=[TARGET])

    site_columns = [
        "dataset.code_ascii_txt",
        "id.layer_uuid_txt",
        "id.dataset.site_ascii_txt",
        "id.layer_local_c",
        "dataset.doi_idf_url",
        "dataset.license.title_ascii_txt",
        "dataset.license.address_idn_url",
    ]
    site = pd.read_csv(site_path, usecols=site_columns, low_memory=False)
    site = site.loc[site["dataset.code_ascii_txt"].eq(SOURCE_CODE)]

    selected_chunks: list[pd.DataFrame] = []
    for chunk in pd.read_csv(visnir_path, chunksize=5_000, low_memory=False):
        selected = chunk.loc[chunk["dataset.code_ascii_txt"].eq(SOURCE_CODE)]
        if not selected.empty:
            selected_chunks.append(selected)
    spectra = pd.concat(selected_chunks, ignore_index=True)
    band_columns = [column for column in spectra if column.startswith("scan_visnir.")]
    wavelengths = np.array([float(column.split(".")[1].split("_")[0]) for column in band_columns])

    joined = spectra.merge(lab, on=["dataset.code_ascii_txt", "id.layer_uuid_txt"], how="inner")
    joined = joined.merge(site, on=["dataset.code_ascii_txt", "id.layer_uuid_txt"], how="inner")
    joined = joined.dropna(subset=["id.dataset.site_ascii_txt", TARGET])
    complete = joined[band_columns].notna().all(axis=1)
    joined = joined.loc[complete].sort_values(["id.dataset.site_ascii_txt", "id.layer_uuid_txt"])

    # Keep source diversity while bounding reference-build compute: at most three layers per site.
    joined = joined.groupby("id.dataset.site_ascii_txt", sort=True, group_keys=False).head(3)
    if len(joined) < 300 or joined["id.dataset.site_ascii_txt"].nunique() < 30:
        raise ValueError("OSSL derivative has insufficient complete samples or source groups")

    X = joined[band_columns].to_numpy(dtype=np.float32)
    y = joined[TARGET].to_numpy(dtype=np.float64)
    groups = np.asarray(joined["id.dataset.site_ascii_txt"].astype(str).tolist(), dtype=np.str_)
    sample_ids = np.asarray(joined["id.layer_uuid_txt"].astype(str).tolist(), dtype=np.str_)
    if not np.isfinite(X).all() or not np.isfinite(y).all():
        raise ValueError("OSSL derivative contains non-finite measurements")

    raw_files = {
        path.name: {"sha256": digest(path), "bytes": path.stat().st_size}
        for path in (visnir_path, lab_path, site_path)
    }
    metadata = {
        "dataset_id": "ossl-icraf-isric-visnir",
        "dataset_version": "1.2",
        "source_component": SOURCE_CODE,
        "task_type": "regression",
        "target": TARGET,
        "target_display": "soil organic carbon (weight percent)",
        "wavelength_metadata_type": "exact_per_band",
        "wavelength_units": "nm",
        "group_column": "id.dataset.site_ascii_txt",
        "split_strategy": "grouped_train_validation_test",
        "preprocessing_version": "evolens-ossl-icraf-isric-visnir-v1",
        "seed": SEED,
        "source": "https://docs.soilspectroscopy.org/db-access.html",
        "license": "CC BY 4.0 (selected ICRAF.ISRIC source component)",
        "citation": (
            "Safanelli, J. L. et al. (2025). Open Soil Spectral Library (OSSL): "
            "Building reproducible soil calibration models through open development "
            "and community engagement. PLOS ONE 20(1): e0296545. "
            "https://doi.org/10.1371/journal.pone.0296545"
        ),
        "source_doi": "10.34725/DVN/MFHA9C",
        "ossl_citation_doi": "10.1371/journal.pone.0296545",
        "raw_files": raw_files,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    save_npz_payload(
        {
            "X": X,
            "wavelengths": wavelengths,
            "y": y,
            "groups": groups,
            "sample_ids": sample_ids,
            "metadata": json.dumps(metadata, sort_keys=True),
        },
        OUTPUT,
    )
    preprocessing = {
        **metadata,
        "created_at": datetime.now(UTC).isoformat(),
        "code_commit": git_revision(),
        "raw_files": raw_files,
        "selection": {
            "complete_target_and_spectra": True,
            "maximum_layers_per_source_site": 3,
            "sample_count": int(len(y)),
            "group_count": int(np.unique(groups).size),
            "band_count": int(wavelengths.size),
            "wavelength_min_nm": float(wavelengths.min()),
            "wavelength_max_nm": float(wavelengths.max()),
            "target_min": float(y.min()),
            "target_max": float(y.max()),
        },
        "output": {"path": str(OUTPUT.relative_to(ROOT)), "sha256": digest(OUTPUT)},
    }
    MANIFEST_OUTPUT.write_text(json.dumps(preprocessing, indent=2) + "\n")
    return preprocessing


if __name__ == "__main__":
    result = prepare()
    print(json.dumps(result["selection"], indent=2))
