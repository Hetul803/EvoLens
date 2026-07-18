from __future__ import annotations

from pathlib import Path

import h5py
import netCDF4
import numpy as np
import pytest
import tifffile
import torch
import zarr
from evolens_engine.channel_discovery import run_channel_discovery
from evolens_engine.datasets import DatasetValidationError, load_dataset
from evolens_engine.inference import align_wavelengths, predict_bundle
from evolens_engine.ingestion import inspect_inputs, materialize_training_dataset
from evolens_engine.modeling import (
    ComputeBudget,
    GaussianChannelLayer,
    SpectralCNN1D,
    SpectralCubeCNN3D,
    SpectralMLP,
    SpectralPatchCNN2D,
    automatic_model_comparison,
    model_registry_manifest,
    train_model,
)
from evolens_engine.verification import verify_model
from scipy.io import savemat


def _arrays(seed: int = 17) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    groups = np.repeat(np.arange(10), 6)
    wavelengths = np.linspace(450.0, 900.0, 12)
    X = rng.normal(size=(groups.size, wavelengths.size))
    y = np.where(X[:, 3] + 0.8 * X[:, 8] > 0, "target", "other")
    return X, wavelengths, y, groups


def _canonical(tmp_path: Path) -> Path:
    X, wavelengths, y, groups = _arrays()
    source = tmp_path / "spectra.npz"
    np.savez_compressed(source, spectra=X, waves=wavelengths, labels=y, scenes=groups)
    destination = tmp_path / "canonical.npz"
    summary = materialize_training_dataset(
        [source],
        {
            "array_key": "spectra.npz:spectra",
            "axis_order": ["samples", "bands"],
            "wavelength_array": "spectra.npz:waves",
            "target_array": "spectra.npz:labels",
            "group_array": "spectra.npz:scenes",
            "task_type": "classification",
            "wavelength_unit": "nm",
        },
        destination,
    )
    assert summary["samples"] == 60
    return destination


def test_inspection_supports_all_documented_scientific_containers(tmp_path: Path) -> None:
    matrix = np.arange(100, dtype=np.float32).reshape(20, 5)
    files: list[Path] = []

    npy = tmp_path / "matrix.npy"
    np.save(npy, matrix)
    files.append(npy)

    hdf = tmp_path / "matrix.h5"
    with h5py.File(hdf, "w") as handle:
        handle["spectra"] = matrix
    files.append(hdf)

    netcdf = tmp_path / "matrix.nc"
    with netCDF4.Dataset(netcdf, "w") as handle:
        handle.createDimension("sample", 20)
        handle.createDimension("band", 5)
        handle.createVariable("spectra", "f4", ("sample", "band"))[:] = matrix
    files.append(netcdf)

    mat = tmp_path / "matrix.mat"
    savemat(mat, {"spectra": matrix})
    files.append(mat)

    tiff = tmp_path / "cube.tiff"
    tifffile.imwrite(tiff, matrix.reshape(4, 5, 5), photometric="minisblack")
    files.append(tiff)

    zarr_zip = tmp_path / "matrix.zip"
    store = zarr.storage.ZipStore(str(zarr_zip), mode="w")
    root = zarr.group(store=store)
    root.create_array("spectra", data=matrix)
    store.close()
    files.append(zarr_zip)

    header = tmp_path / "scene.hdr"
    image = tmp_path / "scene.img"
    cube = np.arange(4 * 5 * 5, dtype="<f4").reshape(4, 5, 5)
    cube.tofile(image)
    header.write_text(
        "ENVI\n"
        "samples = 5\nlines = 4\nbands = 5\n"
        "data type = 4\ninterleave = bip\nbyte order = 0\n"
        "wavelength = {450, 500, 550, 600, 650}\n",
        encoding="utf-8",
    )
    files.extend([header, image])

    inspection = inspect_inputs(files)
    sources = {item["source"] for item in inspection["arrays"]}
    assert {"matrix.npy", "matrix.h5", "matrix.nc", "matrix.mat", "cube.tiff"} <= sources
    assert {"matrix.zip", "scene.hdr"} <= sources
    assert inspection["requires_mapping"] is True
    assert any("Calibration" in warning for warning in inspection["warnings"])


def test_table_mapping_is_explicit_and_preserves_wavelength_provenance(tmp_path: Path) -> None:
    X, wavelengths, y, groups = _arrays()
    table = tmp_path / "spectra.tsv"
    columns = ["sample_id", "target", "scene", *[f"wl_{value:g}" for value in wavelengths]]
    rows = []
    for index in range(X.shape[0]):
        rows.append([f"s-{index}", y[index], groups[index], *X[index]])
    text = "\t".join(columns) + "\n" + "\n".join("\t".join(map(str, row)) for row in rows)
    table.write_text(text, encoding="utf-8")

    inspection = inspect_inputs([table])
    assert len(inspection["tables"][0]["detected_spectral_columns"]) == X.shape[1]
    output = tmp_path / "mapped.npz"
    materialize_training_dataset(
        [table],
        {
            "table": table.name,
            "spectral_columns": columns[3:],
            "target_column": "target",
            "group_column": "scene",
            "sample_id_column": "sample_id",
            "task_type": "classification",
            "wavelength_unit": "nm",
        },
        output,
    )
    loaded = load_dataset(output)
    assert loaded.wavelength_metadata.can_display_nm
    assert loaded.groups is not None and np.unique(loaded.groups).size == 10
    assert loaded.sample_ids is not None and loaded.sample_ids[0] == "s-0"


def test_cube_mapping_creates_spatial_groups_and_targets(tmp_path: Path) -> None:
    rng = np.random.default_rng(44)
    cube = rng.normal(size=(8, 9, 10))
    target = np.where(cube[..., 2] > 0, "bright", "dark")
    source = tmp_path / "cube.npz"
    np.savez(source, cube=cube, target=target, waves=np.linspace(500, 800, 10))
    output = tmp_path / "mapped-cube.npz"
    summary = materialize_training_dataset(
        [source],
        {
            "array_key": "cube.npz:cube",
            "axis_order": ["rows", "columns", "bands"],
            "wavelength_array": "cube.npz:waves",
            "target_array": "cube.npz:target",
            "task_type": "classification",
            "wavelength_unit": "nm",
            "spatial_block_height": 2,
            "spatial_block_width": 3,
        },
        output,
    )
    loaded = load_dataset(output)
    assert summary["has_spatial_cube"] is True
    assert loaded.cube is not None and loaded.cube.shape == cube.shape
    assert loaded.spatial_target is not None and loaded.spatial_target.shape == target.shape
    assert loaded.groups is not None and np.unique(loaded.groups).size == 12


def test_registry_neural_shapes_and_gaussian_constraints() -> None:
    names = {item["id"] for item in model_registry_manifest()}
    assert {
        "majority",
        "logistic_regression",
        "linear_svm",
        "kernel_svm",
        "random_forest_classifier",
        "extra_trees_classifier",
        "hist_gradient_boosting_classifier",
        "calibrated_linear_svm",
        "ridge",
        "elastic_net",
        "pls",
        "svr",
        "random_forest_regressor",
        "extra_trees_regressor",
        "hist_gradient_boosting_regressor",
        "mlp",
        "cnn1d",
        "cnn2d_patch",
        "cnn3d_cube",
    } <= names
    bands = 12
    assert SpectralMLP(bands, 3)(torch.ones(2, bands)).shape == (2, 3)
    assert SpectralCNN1D(3)(torch.ones(2, bands)).shape == (2, 3)
    assert SpectralPatchCNN2D(bands, 3)(torch.ones(2, bands, 5, 5)).shape == (2, 3)
    assert SpectralCubeCNN3D(3)(torch.ones(2, 1, bands, 5, 5)).shape == (2, 3)

    layer = GaussianChannelLayer(
        np.linspace(450, 900, bands),
        4,
        fwhm_min=10,
        fwhm_max=60,
        minimum_separation=15,
        forbidden_regions=[(700, 720)],
    )
    channels = layer.manifest()
    centers = np.asarray([item["center"] for item in channels])
    assert np.all(np.diff(centers) >= 15 - 1e-5)
    assert all(10 <= item["fwhm"] <= 60 for item in channels)
    assert torch.isfinite(layer.constraint_penalty())
    assert layer(torch.ones(3, bands)).shape == (3, 4)


def test_validation_only_model_comparison_then_fixed_test_and_inference(tmp_path: Path) -> None:
    dataset_path = _canonical(tmp_path)
    artifact = tmp_path / "selected.joblib"
    result = automatic_model_comparison(
        dataset_path,
        "classification",
        seed=23,
        include_neural=False,
        budget=ComputeBudget(epochs=2, patience=1, maximum_trials=2),
        output_path=artifact,
    )
    assert all("test_metrics" not in trial for trial in result["trials"])
    assert result["final"]["test_metrics"] is not None
    assert result["final"]["selection_statement"].startswith(
        "The model was fixed before the test split"
    )

    dataset = load_dataset(dataset_path)
    prediction = predict_bundle(artifact, dataset.X[:4], dataset.wavelengths)
    assert prediction["samples"] == 4
    assert prediction["compatibility"]["status"] == "exact"
    assert all("uncertainty_indicator" in row for row in prediction["rows"])

    shifted = dataset.wavelengths + 0.25
    with pytest.raises(DatasetValidationError, match="approval"):
        align_wavelengths(dataset.X[:2], shifted, dataset.wavelengths, approve_interpolation=False)
    with pytest.raises(DatasetValidationError, match="extrapolation"):
        align_wavelengths(dataset.X[:2], shifted, dataset.wavelengths, approve_interpolation=True)


@pytest.mark.parametrize(
    "method",
    [
        "sequential_forward",
        "sequential_backward",
        "mutual_information",
        "sparse_linear",
        "pls_vip",
        "permutation_importance",
        "recursive_feature_elimination",
        "random_search",
        "bayesian_gaussian",
        "differentiable_gaussian",
    ],
)
def test_channel_discovery_methods_do_not_open_test(tmp_path: Path, method: str) -> None:
    dataset_path = _canonical(tmp_path)
    result = run_channel_discovery(
        dataset_path,
        method,  # type: ignore[arg-type]
        "classification",
        channels=3,
        seed=9,
        trials=5,
        budget=ComputeBudget(epochs=2, patience=1, batch_size=32, maximum_trials=3),
    )
    assert len(result["channels"]) == 3
    assert result["test_metrics"] is None
    assert result["selection_split"] == "validation"


def test_verification_reuses_training_seed_and_challenges_claims(tmp_path: Path) -> None:
    dataset_path = _canonical(tmp_path)
    artifact = tmp_path / "model.joblib"
    trained = train_model(
        dataset_path,
        "logistic_regression",
        "classification",
        seed=31,
        preprocessing=["scaling"],
        output_path=artifact,
    )
    report = verify_model(
        dataset_path,
        artifact,
        "classification",
        seed=31,
        repeated_seeds=2,
    )
    assert report["split"]["selection_context_id"] == trained["split"]["selection_context_id"]
    assert report["leakage_checks"]["status"] == "pass"
    assert len(report["robustness"]) == 6
    assert report["test_opened_post_selection"] is True
    assert report["physical_validation"] is False
