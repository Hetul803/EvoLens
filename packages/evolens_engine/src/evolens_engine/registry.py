"""Typed contracts for public and guided-import spectral datasets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator


class ExpectedDatasetFile(BaseModel):
    """One source file and any authoritative integrity metadata available for it."""

    model_config = ConfigDict(extra="allow")

    name: str = Field(min_length=1)
    bytes: int | None = Field(default=None, ge=1)
    md5: str | None = None
    etag_md5: str | None = None


class DatasetManifest(BaseModel):
    """Versioned dataset registry entry used by acquisition, API, and UI layers."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]+$")
    version: str
    display_name: str
    description: str
    domain: str
    task_type: Literal["regression", "classification"]
    target_names: list[str] = Field(min_length=1)
    source_organization: str
    official_source: str
    DOI_or_persistent_identifier: str
    citation: str
    license_name: str
    license_reference: str
    usage_restrictions: str
    commercial_use_status: str
    attribution_text: str
    download_method: str
    expected_files: list[ExpectedDatasetFile] = Field(min_length=1)
    expected_checksums: str
    compressed_size: str
    extracted_size: str
    spectral_format: str
    spatial_format: str
    number_of_bands: int = Field(ge=3)
    wavelength_metadata_type: Literal[
        "exact_per_band",
        "verified_sensor_calibration",
        "range_interpolated",
        "band_index_only",
        "unknown",
    ]
    wavelength_units: str
    calibrated_data_type: str
    labels_description: str
    grouping_strategy: str
    recommended_split_strategy: str
    preprocessing_version: str
    enabled: bool
    public_reference: bool = Field(
        validation_alias=AliasChoices("public_reference", "judge_showcase")
    )
    hardware_readiness_grade: Literal["A", "B", "C", "D"]

    @model_validator(mode="after")
    def rights_and_wavelengths_are_consistent(self) -> DatasetManifest:
        if self.license_name.lower() == "unclear" and self.download_method != "guided_user_import":
            raise ValueError("unclear-license datasets must use guided_user_import")
        if (
            self.wavelength_metadata_type == "band_index_only"
            and "index" not in self.wavelength_units
        ):
            raise ValueError("band-index datasets must declare band-index units")
        return self


def load_dataset_manifest(path: str | Path) -> DatasetManifest:
    """Load and validate one machine-readable registry manifest."""

    source = Path(path)
    try:
        raw: Any = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid dataset manifest: {source.name}") from error
    return DatasetManifest.model_validate(raw)
