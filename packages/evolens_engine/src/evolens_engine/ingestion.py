"""Safe inspection and canonicalization of tabular and hyperspectral inputs.

The importer deliberately separates inspection from mapping.  EvoLens can suggest an
axis layout, but ambiguous arrays are never silently transposed or treated as calibrated
wavelengths.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
import pandas as pd

from .datasets import DatasetValidationError, WavelengthMetadata, validate_dataset

SUPPORTED_SUFFIXES = {
    ".csv",
    ".tsv",
    ".npz",
    ".npy",
    ".hdr",
    ".img",
    ".dat",
    ".raw",
    ".h5",
    ".hdf5",
    ".nc",
    ".netcdf",
    ".mat",
    ".tif",
    ".tiff",
    ".zip",
}
_WAVELENGTH_NAME = re.compile(
    r"^(?:wl|wave|wavelength|band)[_\- ]?([0-9]+(?:\.[0-9]+)?)$", re.IGNORECASE
)


def _descriptor(name: str, array: np.ndarray, *, source: str) -> dict[str, Any]:
    value = np.asarray(array)
    return {
        "key": name,
        "source": source,
        "shape": list(value.shape),
        "dtype": str(value.dtype),
        "ndim": value.ndim,
        "numeric": bool(np.issubdtype(value.dtype, np.number)),
        "finite_preview": bool(
            not np.issubdtype(value.dtype, np.number)
            or np.all(np.isfinite(value.reshape(-1)[: min(value.size, 10_000)]))
        ),
    }


def _safe_arrays(values: Mapping[str, Any], source: str) -> dict[str, np.ndarray]:
    arrays: dict[str, np.ndarray] = {}
    for name, value in values.items():
        if str(name).startswith("__"):
            continue
        array = np.asarray(value)
        if array.ndim == 0 or array.dtype.kind in {"O", "V"}:
            continue
        arrays[f"{source}:{name}"] = array
    return arrays


def _hdf5_arrays(path: Path) -> dict[str, np.ndarray]:
    import h5py

    arrays: dict[str, np.ndarray] = {}
    with h5py.File(path, "r") as handle:

        def visit(name: str, value: Any) -> None:
            if (
                isinstance(value, h5py.Dataset)
                and 0 < value.ndim <= 4
                and (np.issubdtype(value.dtype, np.number) or value.dtype.kind in {"S", "U"})
            ):
                arrays[f"{path.name}:/{name}"] = np.asarray(value)

        handle.visititems(visit)
    return arrays


def _netcdf_arrays(path: Path) -> dict[str, np.ndarray]:
    import netCDF4

    arrays: dict[str, np.ndarray] = {}
    with netCDF4.Dataset(path, "r") as dataset:
        for name, variable in dataset.variables.items():
            if 0 < variable.ndim <= 4:
                raw = variable[:]
                value = (
                    np.asarray(np.ma.filled(raw, np.nan))
                    if np.ma.isMaskedArray(raw)
                    else np.asarray(raw)
                )
                arrays[f"{path.name}:/{name}"] = value
    return arrays


def _mat_arrays(path: Path) -> dict[str, np.ndarray]:
    from scipy.io import loadmat

    try:
        values = loadmat(path, simplify_cells=True)
    except NotImplementedError:
        return _hdf5_arrays(path)
    return _safe_arrays(values, path.name)


def _tiff_arrays(path: Path) -> dict[str, np.ndarray]:
    import tifffile

    return {f"{path.name}:image": np.asarray(tifffile.imread(path))}


def _zarr_arrays(path: Path) -> dict[str, np.ndarray]:
    import zarr

    store: Any = None
    try:
        if path.suffix.lower() == ".zip":
            store = zarr.storage.ZipStore(str(path), mode="r")
            root = zarr.open_group(store=store, mode="r")
        else:
            root = zarr.open_group(str(path), mode="r")
        arrays: dict[str, np.ndarray] = {}

        def visit(group: Any, prefix: str = "") -> None:
            for name, value in group.arrays():
                if 0 < value.ndim <= 4:
                    arrays[f"{path.name}:/{prefix}{name}"] = np.asarray(value)
            for name, child in group.groups():
                visit(child, f"{prefix}{name}/")

        visit(root)
        return arrays
    finally:
        if store is not None:
            store.close()


def _parse_envi_header(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    values: dict[str, Any] = {}
    current = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.upper() == "ENVI":
            continue
        current = f"{current} {line}".strip() if current else line
        if "{" in current and "}" not in current:
            continue
        if "=" not in current:
            current = ""
            continue
        key, value = current.split("=", 1)
        cleaned = value.strip().strip("{}").strip()
        if "," in cleaned:
            values[key.strip().lower()] = [item.strip() for item in cleaned.split(",")]
        else:
            values[key.strip().lower()] = cleaned
        current = ""
    return values


_ENVI_DTYPES: dict[int, str] = {
    1: "u1",
    2: "i2",
    3: "i4",
    4: "f4",
    5: "f8",
    6: "c8",
    9: "c16",
    12: "u2",
    13: "u4",
    14: "i8",
    15: "u8",
}


def _envi_arrays(header_path: Path, paths: Sequence[Path]) -> dict[str, np.ndarray]:
    metadata = _parse_envi_header(header_path)
    try:
        lines = int(metadata["lines"])
        samples = int(metadata["samples"])
        bands = int(metadata["bands"])
        dtype_code = int(metadata["data type"])
    except (KeyError, TypeError, ValueError) as error:
        raise DatasetValidationError(
            "ENVI header is missing valid lines/samples/bands/data type"
        ) from error
    dtype_name = _ENVI_DTYPES.get(dtype_code)
    if dtype_name is None:
        raise DatasetValidationError(f"unsupported ENVI data type: {dtype_code}")
    byte_order = str(metadata.get("byte order", "0"))
    dtype = np.dtype(("<" if byte_order == "0" else ">") + dtype_name)
    named = metadata.get("data file")
    binary: Path | None = None
    if isinstance(named, str):
        proposed = header_path.parent / named
        if proposed.is_file():
            binary = proposed
    if binary is None:
        binary = next(
            (
                item
                for item in paths
                if item.stem == header_path.stem and item.suffix.lower() in {".img", ".dat", ".raw"}
            ),
            None,
        )
    if binary is None:
        raise DatasetValidationError("ENVI header requires its paired .img, .dat, or .raw file")
    expected = lines * samples * bands
    values = np.fromfile(binary, dtype=dtype, count=expected)
    if values.size != expected:
        raise DatasetValidationError("ENVI binary size does not match its header")
    interleave = str(metadata.get("interleave", "bsq")).lower()
    if interleave == "bsq":
        cube = values.reshape(bands, lines, samples).transpose(1, 2, 0)
    elif interleave == "bil":
        cube = values.reshape(lines, bands, samples).transpose(0, 2, 1)
    elif interleave == "bip":
        cube = values.reshape(lines, samples, bands)
    else:
        raise DatasetValidationError(f"unsupported ENVI interleave: {interleave}")
    arrays: dict[str, np.ndarray] = {f"{header_path.name}:cube": cube}
    wavelength = metadata.get("wavelength")
    if isinstance(wavelength, list):
        with suppress(ValueError):
            arrays[f"{header_path.name}:wavelength"] = np.asarray(wavelength, dtype=float)
    return arrays


def load_input_arrays(paths: Sequence[str | Path]) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Load safe numeric arrays and table metadata without pickle or code execution."""

    checked = [Path(path).resolve() for path in paths]
    if not checked:
        raise DatasetValidationError("at least one input file is required")
    arrays: dict[str, np.ndarray] = {}
    tables: dict[str, Any] = {}
    handled_envi: set[Path] = set()
    for path in checked:
        if not path.is_file():
            raise DatasetValidationError(f"input file is unavailable: {path.name}")
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise DatasetValidationError(f"unsupported input format: {path.name}")
        if suffix in {".csv", ".tsv"}:
            frame = pd.read_csv(path, sep="\t" if suffix == ".tsv" else ",")
            tables[path.name] = frame
        elif suffix == ".npz":
            with np.load(path, allow_pickle=False) as values:
                arrays.update(
                    _safe_arrays({name: values[name] for name in values.files}, path.name)
                )
        elif suffix == ".npy":
            arrays[f"{path.name}:array"] = np.load(path, allow_pickle=False)
        elif suffix == ".hdr":
            arrays.update(_envi_arrays(path, checked))
            handled_envi.add(path)
        elif suffix in {".img", ".dat", ".raw"}:
            if not any(
                item.stem == path.stem and item.suffix.lower() == ".hdr" for item in checked
            ):
                raise DatasetValidationError("raw ENVI binaries must be uploaded with their .hdr")
        elif suffix in {".h5", ".hdf5"}:
            arrays.update(_hdf5_arrays(path))
        elif suffix in {".nc", ".netcdf"}:
            arrays.update(_netcdf_arrays(path))
        elif suffix == ".mat":
            arrays.update(_mat_arrays(path))
        elif suffix in {".tif", ".tiff"}:
            arrays.update(_tiff_arrays(path))
        elif suffix == ".zip":
            arrays.update(_zarr_arrays(path))
    if not arrays and not tables:
        raise DatasetValidationError("no supported arrays or tables were found")
    return arrays, tables


def _suggest_axes(shape: Sequence[int]) -> tuple[list[str] | None, bool]:
    if len(shape) == 2:
        if shape[0] >= 18 and 3 <= shape[1] <= 10_000:
            return ["samples", "bands"], False
        if shape[1] >= 18 and 3 <= shape[0] <= 10_000:
            return ["bands", "samples"], False
        return None, True
    if len(shape) == 3:
        smallest = int(np.argmin(np.asarray(shape)))
        if (
            shape[smallest] >= 3
            and shape[smallest] <= 4_096
            and list(shape).count(shape[smallest]) == 1
        ):
            axes = ["rows", "columns", "bands"]
            axes[smallest], axes[2] = axes[2], axes[smallest]
            return axes, False
        return None, True
    return None, True


def inspect_inputs(paths: Sequence[str | Path]) -> dict[str, Any]:
    arrays, tables = load_input_arrays(paths)
    descriptors: list[dict[str, Any]] = []
    ambiguity = False
    for key, array in arrays.items():
        descriptor = _descriptor(key, array, source=key.split(":", 1)[0])
        axes, ambiguous = _suggest_axes(descriptor["shape"])
        descriptor["suggested_axes"] = axes
        descriptor["axis_mapping_ambiguous"] = ambiguous
        descriptor["preview"] = np.asarray(array).reshape(-1)[:8].tolist()
        descriptors.append(descriptor)
        if array.ndim in {2, 3}:
            ambiguity = ambiguity or ambiguous
    table_descriptors = []
    for name, frame in tables.items():
        detected = []
        for column in frame.columns:
            match = _WAVELENGTH_NAME.match(str(column))
            if match and pd.api.types.is_numeric_dtype(frame[column]):
                detected.append({"column": str(column), "wavelength": float(match.group(1))})
        table_descriptors.append(
            {
                "source": name,
                "rows": int(frame.shape[0]),
                "columns": [str(column) for column in frame.columns],
                "dtypes": {str(column): str(frame[column].dtype) for column in frame.columns},
                "detected_spectral_columns": detected,
                "preview": frame.head(5).where(pd.notna(frame), None).to_dict(orient="records"),
            }
        )
    warnings = [
        "Wavelengths must be mapped or explicitly accepted as band indices before training.",
        "Calibration, radiometric correction, and reflectance provenance are not inferred "
        "from file shape.",
    ]
    if ambiguity:
        warnings.insert(
            0, "At least one array has an ambiguous axis order; explicit mapping is required."
        )
    return {
        "supported": True,
        "files": [Path(path).name for path in paths],
        "arrays": descriptors,
        "tables": table_descriptors,
        "requires_mapping": True,
        "ambiguous_axes": ambiguity,
        "warnings": warnings,
    }


def _resolve_array(arrays: Mapping[str, np.ndarray], key: str | None, label: str) -> np.ndarray:
    if not key or key not in arrays:
        raise DatasetValidationError(f"{label} array must be selected explicitly")
    return np.asarray(arrays[key])


def _ordered_cube(array: np.ndarray, axes: Sequence[str]) -> np.ndarray:
    if array.ndim != 3 or sorted(axes) != ["bands", "columns", "rows"]:
        raise DatasetValidationError("cube axis order must contain rows, columns, and bands once")
    order = [axes.index("rows"), axes.index("columns"), axes.index("bands")]
    return np.transpose(array, order)


def _table_materialization(
    frame: pd.DataFrame, spec: Mapping[str, Any]
) -> tuple[
    np.ndarray,
    np.ndarray,
    np.ndarray | None,
    np.ndarray | None,
    np.ndarray | None,
]:
    columns = [str(item) for item in spec.get("spectral_columns", [])]
    if not columns:
        detected = []
        for column in frame.columns:
            if _WAVELENGTH_NAME.match(str(column)) and pd.api.types.is_numeric_dtype(frame[column]):
                detected.append(str(column))
        columns = detected
    if len(columns) < 3 or any(column not in frame for column in columns):
        raise DatasetValidationError("select at least three numeric spectral columns")
    X = frame[columns].to_numpy(dtype=float)
    inline = spec.get("wavelengths")
    if inline is not None:
        wavelengths = np.asarray(inline, dtype=float)
    else:
        parsed = [_WAVELENGTH_NAME.match(column) for column in columns]
        if all(match is not None for match in parsed):
            wavelengths = np.asarray(
                [float(match.group(1)) for match in parsed if match], dtype=float
            )
        elif bool(spec.get("allow_index_wavelengths")):
            wavelengths = np.arange(len(columns), dtype=float)
        else:
            raise DatasetValidationError(
                "table wavelengths are ambiguous; map them or accept band indices"
            )
    target_column = str(spec.get("target_column", ""))
    y = frame[target_column].to_numpy() if target_column in frame else None
    group_column = str(spec.get("group_column", ""))
    groups = frame[group_column].to_numpy() if group_column in frame else None
    sample_column = str(spec.get("sample_id_column", ""))
    sample_ids = frame[sample_column].to_numpy() if sample_column in frame else None
    return X, wavelengths, y, groups, sample_ids


def materialize_training_dataset(
    paths: Sequence[str | Path], spec: Mapping[str, Any], output_path: str | Path
) -> dict[str, Any]:
    """Apply an approved mapping and persist one canonical, pickle-free NPZ."""

    arrays, tables = load_input_arrays(paths)
    cube: np.ndarray | None = None
    spatial_target: np.ndarray | None = None
    sample_ids: np.ndarray | None = None
    table_name = spec.get("table")
    if isinstance(table_name, str):
        if table_name not in tables:
            raise DatasetValidationError("selected table is unavailable")
        X, wavelengths, y, groups, sample_ids = _table_materialization(tables[table_name], spec)
    else:
        source = _resolve_array(arrays, str(spec.get("array_key", "")), "spectral")
        axes = [str(item) for item in spec.get("axis_order", [])]
        if source.ndim == 2:
            if axes == ["samples", "bands"]:
                X = np.asarray(source, dtype=float)
            elif axes == ["bands", "samples"]:
                X = np.asarray(source.T, dtype=float)
            else:
                raise DatasetValidationError("2D axis order must be samples,bands or bands,samples")
        elif source.ndim == 3:
            cube = np.asarray(_ordered_cube(source, axes), dtype=float)
            X = cube.reshape(-1, cube.shape[-1])
        else:
            raise DatasetValidationError("spectral input must be a 2D matrix or 3D cube")
        wavelength_key = spec.get("wavelength_array")
        if isinstance(wavelength_key, str) and wavelength_key:
            wavelengths = np.asarray(
                _resolve_array(arrays, wavelength_key, "wavelength"), dtype=float
            ).ravel()
        elif spec.get("wavelengths") is not None:
            wavelengths = np.asarray(spec["wavelengths"], dtype=float).ravel()
        elif bool(spec.get("allow_index_wavelengths")):
            wavelengths = np.arange(X.shape[1], dtype=float)
        else:
            raise DatasetValidationError(
                "wavelength metadata is required or band indices must be approved"
            )
        target_key = spec.get("target_array")
        y = (
            np.asarray(arrays[target_key])
            if isinstance(target_key, str) and target_key in arrays
            else None
        )
        if y is not None and y.ndim == 2 and cube is not None and y.shape == cube.shape[:2]:
            spatial_target = y.copy()
            y = y.reshape(-1)
        elif y is not None:
            y = y.reshape(-1)
        group_key = spec.get("group_array")
        groups = (
            np.asarray(arrays[group_key]).reshape(-1)
            if isinstance(group_key, str) and group_key in arrays
            else None
        )
    if y is None:
        raise DatasetValidationError(
            "a target column or target array is required for model training"
        )
    ignored = np.asarray(list(spec.get("ignored_labels", [])), dtype=str)
    if ignored.size:
        mask = ~np.isin(np.asarray(y).astype(str), ignored)
        X, y = X[mask], np.asarray(y)[mask]
        if groups is not None:
            groups = np.asarray(groups)[mask]
        if sample_ids is not None:
            sample_ids = np.asarray(sample_ids)[mask]
    if groups is None and cube is not None:
        rows, columns = cube.shape[:2]
        row_index, column_index = np.indices((rows, columns))
        block_height = max(1, int(spec.get("spatial_block_height", 8)))
        block_width = max(1, int(spec.get("spatial_block_width", 8)))
        groups = (
            (row_index // block_height) * int(np.ceil(columns / block_width))
            + column_index // block_width
        ).reshape(-1)
        if ignored.size:
            groups = groups[mask]
    order = np.argsort(wavelengths)
    wavelengths = wavelengths[order]
    X = X[:, order]
    if cube is not None:
        cube = cube[..., order]
    task_type = str(spec.get("task_type", "classification"))
    if task_type == "regression":
        try:
            y = np.asarray(y, dtype=float)
        except (TypeError, ValueError) as error:
            raise DatasetValidationError("regression targets must be numeric") from error
    else:
        y = np.asarray(y).astype("U")
    wavelength_unit = str(spec.get("wavelength_unit", "band_index"))
    wavelength_status: Literal["declared", "index_only"] = (
        "declared" if wavelength_unit == "nm" else "index_only"
    )
    metadata = {
        "format": "canonical-evolens-npz-v2",
        "mapping": dict(spec),
        "source_files": [Path(path).name for path in paths],
        "task_type": task_type,
        "split_recommendation": "spatial_block"
        if cube is not None
        else "group"
        if groups is not None
        else "random_warned_fallback",
        "wavelength_unit": "nm" if wavelength_unit == "nm" else None,
        "wavelength_status": wavelength_status,
        "wavelength_source": "user-approved import mapping",
    }
    dataset = validate_dataset(
        X,
        wavelengths,
        y,
        groups=groups,
        sample_ids=sample_ids,
        spatial_shape=(cast(tuple[int, int], cube.shape[:2]) if cube is not None else None),
        cube=cube,
        spatial_target=spatial_target,
        metadata=metadata,
        wavelength_metadata=WavelengthMetadata(
            unit="nm" if wavelength_unit == "nm" else None,
            status=wavelength_status,
            source="user-approved import mapping",
        ),
        source_path=str(output_path),
    )
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "X": dataset.X,
        "wavelengths": dataset.wavelengths,
        "y": dataset.y,
        "metadata": np.asarray(__import__("json").dumps(metadata, sort_keys=True)),
    }
    if dataset.groups is not None:
        payload["groups"] = dataset.groups
    if dataset.sample_ids is not None:
        payload["sample_ids"] = dataset.sample_ids
    if dataset.cube is not None:
        payload["cube"] = dataset.cube
        payload["spatial_shape"] = np.asarray(dataset.spatial_shape)
    if dataset.spatial_target is not None:
        payload["spatial_target"] = dataset.spatial_target
    np.savez_compressed(destination, **payload)
    summary = dataset.summary()
    unique, counts = np.unique(dataset.y, return_counts=True)
    summary.update(
        {
            "task_type": task_type,
            "target_distribution": [
                {"value": str(value), "count": int(count)}
                for value, count in zip(unique, counts, strict=True)
            ][:50],
            "mapping": dict(spec),
            "canonical_path": str(destination),
            "warnings": (
                []
                if dataset.wavelength_metadata.can_display_nm
                else [
                    "Band coordinates are index-only; exact physical wavelengths are not claimed."
                ]
            ),
        }
    )
    return summary


def compatible_inference_matrix(
    paths: Sequence[str | Path], spec: Mapping[str, Any]
) -> tuple[np.ndarray, np.ndarray, tuple[int, int] | None]:
    """Map prediction-only input without requiring a target."""

    arrays, tables = load_input_arrays(paths)
    table_name = spec.get("table")
    spatial_shape: tuple[int, int] | None = None
    if isinstance(table_name, str):
        if table_name not in tables:
            raise DatasetValidationError("selected table is unavailable")
        frame = tables[table_name]
        columns = [str(item) for item in spec.get("spectral_columns", [])]
        if len(columns) < 3 or any(column not in frame for column in columns):
            raise DatasetValidationError("prediction table requires selected spectral columns")
        X = frame[columns].to_numpy(dtype=float)
        parsed = [_WAVELENGTH_NAME.match(column) for column in columns]
        if spec.get("wavelengths") is not None:
            wavelengths = np.asarray(spec["wavelengths"], dtype=float)
        elif all(match is not None for match in parsed):
            wavelengths = np.asarray(
                [float(match.group(1)) for match in parsed if match], dtype=float
            )
        else:
            raise DatasetValidationError("prediction wavelengths must be supplied")
    else:
        source = _resolve_array(arrays, str(spec.get("array_key", "")), "spectral")
        axes = [str(item) for item in spec.get("axis_order", [])]
        if source.ndim == 2:
            X = (
                source
                if axes == ["samples", "bands"]
                else source.T
                if axes == ["bands", "samples"]
                else None
            )
            if X is None:
                raise DatasetValidationError("prediction matrix axis order is ambiguous")
        elif source.ndim == 3:
            cube = _ordered_cube(source, axes)
            spatial_shape = (int(cube.shape[0]), int(cube.shape[1]))
            X = cube.reshape(-1, cube.shape[-1])
        else:
            raise DatasetValidationError("prediction input must be a matrix or cube")
        wavelength_key = spec.get("wavelength_array")
        if isinstance(wavelength_key, str) and wavelength_key in arrays:
            wavelengths = np.asarray(arrays[wavelength_key], dtype=float).ravel()
        elif spec.get("wavelengths") is not None:
            wavelengths = np.asarray(spec["wavelengths"], dtype=float).ravel()
        else:
            raise DatasetValidationError("prediction wavelengths must be supplied")
    X = np.asarray(X, dtype=float)
    if X.ndim != 2 or wavelengths.size != X.shape[1] or not np.all(np.isfinite(X)):
        raise DatasetValidationError("prediction matrix and wavelength dimensions are incompatible")
    order = np.argsort(wavelengths)
    return X[:, order], wavelengths[order], spatial_shape


def supported_format_manifest() -> list[dict[str, Any]]:
    return [
        {"format": "CSV / TSV", "suffixes": [".csv", ".tsv"], "axes": "rows × spectral columns"},
        {"format": "NumPy", "suffixes": [".npz", ".npy"], "axes": "mapped explicitly"},
        {
            "format": "ENVI",
            "suffixes": [".hdr", ".img", ".dat", ".raw"],
            "axes": "header-defined cube",
        },
        {"format": "HDF5", "suffixes": [".h5", ".hdf5"], "axes": "dataset selected explicitly"},
        {
            "format": "NetCDF",
            "suffixes": [".nc", ".netcdf"],
            "axes": "variable selected explicitly",
        },
        {"format": "MAT", "suffixes": [".mat"], "axes": "array selected explicitly"},
        {"format": "GeoTIFF / TIFF", "suffixes": [".tif", ".tiff"], "axes": "mapped explicitly"},
        {"format": "Zarr ZipStore", "suffixes": [".zip"], "axes": "array selected explicitly"},
    ]
