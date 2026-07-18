"""Typed spectral dataset loading, validation, and deterministic demo generation."""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd

DEFAULT_MAX_BYTES = 100 * 1024 * 1024
_WAVELENGTH_COLUMN = re.compile(
    r"^(?:wl|wave|wavelength|band)[_\- ]?([0-9]+(?:\.[0-9]+)?)$", re.IGNORECASE
)


class DatasetValidationError(ValueError):
    """Raised when spectral input cannot be used safely by EvoLens."""


@dataclass(frozen=True, slots=True)
class WavelengthMetadata:
    """Whether band coordinates are safe to label with a physical unit."""

    unit: str | None = None
    status: Literal["verified", "declared", "unverified", "index_only"] = "unverified"
    source: str = "unknown"

    @property
    def can_display_nm(self) -> bool:
        return self.unit == "nm" and self.status in {"verified", "declared"}

    def to_dict(self) -> dict[str, str | bool | None]:
        return {
            "unit": self.unit,
            "status": self.status,
            "source": self.source,
            "can_display_nm": self.can_display_nm,
        }


@dataclass(frozen=True, slots=True)
class SpectralDataset:
    """A validated, in-memory supervised spectral dataset."""

    X: np.ndarray
    wavelengths: np.ndarray
    y: np.ndarray
    groups: np.ndarray | None = None
    sample_ids: np.ndarray | None = None
    spatial_shape: tuple[int, int] | None = None
    cube: np.ndarray | None = None
    spatial_target: np.ndarray | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    wavelength_metadata: WavelengthMetadata = field(default_factory=WavelengthMetadata)
    source_path: str | None = None

    @property
    def n_samples(self) -> int:
        return int(self.X.shape[0])

    @property
    def n_bands(self) -> int:
        return int(self.X.shape[1])

    @property
    def n_targets(self) -> int:
        return 1 if self.y.ndim == 1 else int(self.y.shape[1])

    @property
    def dataset_id(self) -> str:
        """Content identity used in evaluation cache contexts."""

        digest = hashlib.sha256()
        for value in (self.X, self.wavelengths, self.y):
            array = np.ascontiguousarray(value)
            digest.update(str(array.shape).encode())
            digest.update(str(array.dtype).encode())
            digest.update(array.view(np.uint8).tobytes())
        if self.groups is not None:
            digest.update(np.asarray(self.groups).astype("U").tobytes())
        return digest.hexdigest()

    def summary(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "dataset_id": self.dataset_id,
            "samples": self.n_samples,
            "bands": self.n_bands,
            "targets": self.n_targets,
            "wavelength_min": float(self.wavelengths[0]),
            "wavelength_max": float(self.wavelengths[-1]),
            "wavelength_metadata": self.wavelength_metadata.to_dict(),
            "groups": int(np.unique(self.groups).size) if self.groups is not None else None,
            "has_spatial_cube": self.cube is not None,
        }
        if self.wavelength_metadata.can_display_nm:
            result["wavelength_min_nm"] = float(self.wavelengths[0])
            result["wavelength_max_nm"] = float(self.wavelengths[-1])
        return result


def _numeric(name: str, value: np.ndarray, ndim: tuple[int, ...]) -> np.ndarray:
    array = np.asarray(value)
    if array.ndim not in ndim:
        expected = " or ".join(str(item) for item in ndim)
        raise DatasetValidationError(f"{name} must have {expected} dimensions")
    if not np.issubdtype(array.dtype, np.number):
        raise DatasetValidationError(f"{name} must be numeric")
    result = np.asarray(array, dtype=np.float64)
    if not np.all(np.isfinite(result)):
        raise DatasetValidationError(f"{name} contains missing or non-finite values")
    return result


def _target(value: np.ndarray) -> np.ndarray:
    array = np.asarray(value)
    if array.ndim not in (1, 2):
        raise DatasetValidationError("y must have 1 or 2 dimensions")
    if np.issubdtype(array.dtype, np.number):
        result = np.asarray(array, dtype=np.float64)
        if not np.all(np.isfinite(result)):
            raise DatasetValidationError("y contains missing or non-finite values")
        return result
    if array.dtype.kind not in {"U", "S"}:
        raise DatasetValidationError("y must be numeric or a string label array")
    text_result = array.astype("U")
    if np.any(np.char.str_len(text_result) == 0):
        raise DatasetValidationError("y contains empty class labels")
    return text_result


def validate_dataset(
    X: np.ndarray,
    wavelengths: np.ndarray,
    y: np.ndarray,
    *,
    groups: np.ndarray | None = None,
    sample_ids: np.ndarray | None = None,
    spatial_shape: tuple[int, int] | np.ndarray | None = None,
    cube: np.ndarray | None = None,
    spatial_target: np.ndarray | None = None,
    metadata: dict[str, Any] | None = None,
    wavelength_metadata: WavelengthMetadata | None = None,
    source_path: str | None = None,
    min_samples: int = 18,
    min_groups: int = 3,
) -> SpectralDataset:
    """Validate arrays and return an immutable typed dataset.

    Group IDs are intentionally allowed to be strings. Targets may be one- or
    two-dimensional, though the first product evaluator supports one target.
    """

    features = _numeric("X", X, (2,))
    waves = _numeric("wavelengths", wavelengths, (1,))
    target = _target(y)
    if features.shape[0] < min_samples:
        raise DatasetValidationError(f"at least {min_samples} samples are required")
    if features.shape[1] < 3:
        raise DatasetValidationError("at least 3 spectral bands are required")
    if waves.size != features.shape[1]:
        raise DatasetValidationError("wavelengths length must match X band dimension")
    if target.shape[0] != features.shape[0]:
        raise DatasetValidationError("y sample dimension must match X")
    if target.ndim == 2 and target.shape[1] < 1:
        raise DatasetValidationError("y must contain at least one target")
    if np.any(np.diff(waves) <= 0):
        raise DatasetValidationError("wavelengths must be strictly increasing and unique")
    if np.issubdtype(target.dtype, np.number):
        variances = np.var(target, axis=0)
        if np.any(variances <= np.finfo(np.float64).eps):
            raise DatasetValidationError("every target must have non-zero variance")
    elif np.unique(target).size < 2:
        raise DatasetValidationError("classification targets require at least two classes")

    checked_groups: np.ndarray | None = None
    if groups is not None:
        checked_groups = np.asarray(groups)
        if checked_groups.ndim != 1 or checked_groups.shape[0] != features.shape[0]:
            raise DatasetValidationError("groups must be one-dimensional with one ID per sample")
        if pd.isna(checked_groups).any():
            raise DatasetValidationError("groups contains missing values")
        if np.unique(checked_groups).size < min_groups:
            raise DatasetValidationError(f"at least {min_groups} distinct groups are required")

    checked_ids: np.ndarray | None = None
    if sample_ids is not None:
        checked_ids = np.asarray(sample_ids).astype("U")
        if checked_ids.ndim != 1 or checked_ids.shape[0] != features.shape[0]:
            raise DatasetValidationError("sample_ids must contain one ID per sample")
        if np.unique(checked_ids).size != checked_ids.size:
            raise DatasetValidationError("sample_ids must be unique")

    checked_shape: tuple[int, int] | None = None
    if spatial_shape is not None:
        shape_values = np.asarray(spatial_shape, dtype=np.int64).ravel()
        if shape_values.size != 2 or np.any(shape_values <= 0):
            raise DatasetValidationError("spatial_shape must contain two positive integers")
        checked_shape = (int(shape_values[0]), int(shape_values[1]))

    checked_cube: np.ndarray | None = None
    if cube is not None:
        checked_cube = _numeric("cube", cube, (3,))
        if checked_cube.shape[-1] != waves.size:
            raise DatasetValidationError("cube last dimension must match wavelength count")
        if checked_shape is not None and checked_cube.shape[:2] != checked_shape:
            raise DatasetValidationError("cube spatial dimensions do not match spatial_shape")
        if checked_shape is None:
            checked_shape = (int(checked_cube.shape[0]), int(checked_cube.shape[1]))

    checked_spatial_target: np.ndarray | None = None
    if spatial_target is not None:
        checked_spatial_target = _target(spatial_target)
        if checked_spatial_target.ndim != 2:
            raise DatasetValidationError("spatial_target must be a two-dimensional label map")
        if checked_shape is None or checked_spatial_target.shape != checked_shape:
            raise DatasetValidationError("spatial_target must match the cube spatial dimensions")

    return SpectralDataset(
        X=features,
        wavelengths=waves,
        y=target,
        groups=checked_groups,
        sample_ids=checked_ids,
        spatial_shape=checked_shape,
        cube=checked_cube,
        spatial_target=checked_spatial_target,
        metadata=dict(metadata or {}),
        wavelength_metadata=wavelength_metadata or WavelengthMetadata(),
        source_path=source_path,
    )


def _path_guard(path: str | Path, suffix: str, max_bytes: int) -> Path:
    checked = Path(path).expanduser().resolve()
    if not checked.is_file():
        raise DatasetValidationError(f"dataset file does not exist: {checked.name}")
    if checked.suffix.lower() != suffix:
        raise DatasetValidationError(f"expected a {suffix} file")
    if checked.stat().st_size > max_bytes:
        raise DatasetValidationError(f"dataset exceeds the {max_bytes} byte size limit")
    return checked


def _decode_metadata(raw: np.ndarray | None) -> dict[str, Any]:
    if raw is None:
        return {}
    array = np.asarray(raw)
    if array.size != 1:
        raise DatasetValidationError("metadata must be a single JSON string")
    try:
        parsed = json.loads(str(array.reshape(-1)[0]))
    except (json.JSONDecodeError, TypeError) as error:
        raise DatasetValidationError("metadata must be valid JSON") from error
    if not isinstance(parsed, dict):
        raise DatasetValidationError("metadata JSON must contain an object")
    return parsed


def load_npz(path: str | Path, *, max_bytes: int = DEFAULT_MAX_BYTES) -> SpectralDataset:
    """Load the documented NPZ format without enabling object deserialization."""

    checked = _path_guard(path, ".npz", max_bytes)
    try:
        with zipfile.ZipFile(checked) as archive:
            if sum(member.file_size for member in archive.infolist()) > max_bytes:
                raise DatasetValidationError(
                    f"uncompressed NPZ content exceeds the {max_bytes} byte size limit"
                )
    except zipfile.BadZipFile as error:
        raise DatasetValidationError("NPZ is not a valid zip container") from error
    try:
        with np.load(checked, allow_pickle=False) as values:
            missing = {"X", "wavelengths", "y"}.difference(values.files)
            if missing:
                raise DatasetValidationError(f"NPZ is missing required arrays: {sorted(missing)}")
            kwargs = {name: values[name] for name in values.files}
    except (OSError, ValueError) as error:
        raise DatasetValidationError("NPZ could not be read safely") from error
    metadata = _decode_metadata(kwargs.pop("metadata", None))
    wavelength_unit = metadata.get("wavelength_unit")
    if wavelength_unit is None:
        wavelength_unit = metadata.get("wavelength_units")
    wavelength_status = metadata.get("wavelength_status", "unverified")
    metadata_type = metadata.get("wavelength_metadata_type")
    if wavelength_status == "unverified" and metadata_type in {
        "verified_sensor_calibration",
        "exact_per_band",
    }:
        wavelength_status = "verified"
    if wavelength_status not in {"verified", "declared", "unverified", "index_only"}:
        raise DatasetValidationError("metadata wavelength_status is invalid")
    supported = {
        "X",
        "wavelengths",
        "y",
        "groups",
        "sample_ids",
        "spatial_shape",
        "cube",
        "spatial_target",
        "spatial_y",
    }
    unknown = set(kwargs).difference(supported)
    if unknown:
        metadata["ignored_arrays"] = sorted(unknown)
    return validate_dataset(
        kwargs["X"],
        kwargs["wavelengths"],
        kwargs["y"],
        groups=kwargs.get("groups"),
        sample_ids=kwargs.get("sample_ids"),
        spatial_shape=kwargs.get("spatial_shape"),
        cube=kwargs.get("cube"),
        spatial_target=kwargs.get("spatial_target", kwargs.get("spatial_y")),
        metadata=metadata,
        wavelength_metadata=WavelengthMetadata(
            unit=str(wavelength_unit) if wavelength_unit else None,
            status=wavelength_status,
            source="npz_metadata" if wavelength_unit else "npz_unspecified",
        ),
        source_path=str(checked),
    )


def _wavelength_columns(frame: pd.DataFrame) -> tuple[list[str], np.ndarray]:
    parsed: list[tuple[float, str]] = []
    for column in frame.columns:
        match = _WAVELENGTH_COLUMN.match(str(column).strip())
        if match:
            parsed.append((float(match.group(1)), str(column)))
    if not parsed:
        raise DatasetValidationError(
            "CSV has no wavelength columns; use names such as wl_450 or wavelength_450.5"
        )
    parsed.sort()
    return [column for _, column in parsed], np.asarray([wave for wave, _ in parsed])


def load_csv(
    path: str | Path,
    *,
    target_column: str,
    group_column: str | None = None,
    sample_id_column: str | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> SpectralDataset:
    """Load spectral columns named ``wl_<nm>``/``wavelength_<nm>`` from CSV."""

    checked = _path_guard(path, ".csv", max_bytes)
    try:
        frame = pd.read_csv(checked)
    except (OSError, pd.errors.ParserError) as error:
        raise DatasetValidationError("CSV could not be parsed") from error
    required = [target_column]
    if group_column:
        required.append(group_column)
    if sample_id_column:
        required.append(sample_id_column)
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise DatasetValidationError(f"CSV is missing columns: {missing}")
    feature_columns, wavelengths = _wavelength_columns(frame)
    try:
        X = frame[feature_columns].apply(pd.to_numeric, errors="raise").to_numpy()
        target_series = frame[target_column]
        y = (
            pd.to_numeric(target_series, errors="raise").to_numpy()
            if pd.api.types.is_numeric_dtype(target_series)
            else target_series.astype("string").to_numpy(dtype="U")
        )
    except (TypeError, ValueError) as error:
        raise DatasetValidationError(
            "spectral features must be numeric and target must be valid"
        ) from error
    return validate_dataset(
        X,
        wavelengths,
        y,
        groups=frame[group_column].to_numpy() if group_column else None,
        sample_ids=frame[sample_id_column].to_numpy() if sample_id_column else None,
        metadata={"format": "csv", "target_column": target_column},
        wavelength_metadata=WavelengthMetadata(
            unit="nm", status="declared", source="csv_wavelength_column_convention"
        ),
        source_path=str(checked),
    )


def load_dataset(
    path: str | Path,
    *,
    target_column: str = "target",
    group_column: str | None = "group_id",
    sample_id_column: str | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> SpectralDataset:
    suffix = Path(path).suffix.lower()
    if suffix == ".npz":
        return load_npz(path, max_bytes=max_bytes)
    if suffix == ".csv":
        return load_csv(
            path,
            target_column=target_column,
            group_column=group_column,
            sample_id_column=sample_id_column,
            max_bytes=max_bytes,
        )
    raise DatasetValidationError("only .npz and .csv spectral datasets are supported")


def save_npz_payload(payload: dict[str, Any], path: str | Path) -> Path:
    """Write a deterministic compressed NPZ with fixed entry order and timestamps."""

    destination = Path(path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w") as archive:
        for name in sorted(payload):
            buffer = io.BytesIO()
            np.save(buffer, np.asarray(payload[name]), allow_pickle=False)
            info = zipfile.ZipInfo(f"{name}.npy", date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, buffer.getvalue(), compress_type=zipfile.ZIP_DEFLATED)
    return destination


def save_npz(dataset: SpectralDataset, path: str | Path) -> Path:
    destination = Path(path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    stored_metadata = dict(dataset.metadata)
    stored_metadata["wavelength_unit"] = dataset.wavelength_metadata.unit
    stored_metadata["wavelength_status"] = dataset.wavelength_metadata.status
    payload: dict[str, Any] = {
        "X": dataset.X.astype(np.float32),
        "wavelengths": dataset.wavelengths.astype(np.float64),
        "y": dataset.y.astype(np.float32),
        "metadata": np.asarray(json.dumps(stored_metadata, sort_keys=True)),
    }
    for name in ("groups", "sample_ids", "spatial_shape", "cube", "spatial_target"):
        value = getattr(dataset, name)
        if value is not None:
            payload[name] = np.asarray(value)
    return save_npz_payload(payload, destination)
