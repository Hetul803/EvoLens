"""Scientifically conservative metadata discovery for public spectral datasets."""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

SourceName = Literal["curated_registry", "datacite", "nasa_cmr"]
CommercialStatus = Literal["permitted", "prohibited", "unclear"]
RedistributionStatus = Literal["permitted", "restricted", "unclear"]


class DatasetSearchSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phenomenon: str = Field(min_length=1, max_length=300)
    target: str = Field(min_length=1, max_length=300)
    task_type: Literal["classification", "regression", "segmentation", "inference"]
    sensing_geometry: str = Field(min_length=1, max_length=500)
    sample_or_scene_unit: str = Field(min_length=1, max_length=300)
    required_wavelength_min_nm: float | None = Field(default=None, ge=100, le=25_000)
    required_wavelength_max_nm: float | None = Field(default=None, ge=100, le=25_000)
    ground_truth_requirement: str = Field(min_length=1, max_length=500)
    environment: str = Field(min_length=1, max_length=500)
    deployment_conditions: str = Field(min_length=1, max_length=500)
    grouping_needs: list[str] = Field(min_length=1, max_length=8)
    search_terms: list[str] = Field(min_length=1, max_length=12)
    unresolved_questions: list[str] = Field(default_factory=list, max_length=12)


class DatasetCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source: SourceName
    institution: str
    title: str
    persistent_identifier: str | None = None
    version: str | None = None
    retrieved_at: str
    landing_page: str | None = None
    download_url: str | None = None
    license: str | None = None
    license_url: str | None = None
    commercial_use_status: Literal["permitted", "prohibited", "unclear"] = "unclear"
    redistribution_status: Literal["permitted", "restricted", "unclear"] = "unclear"
    attribution: str | None = None
    description: str = ""
    subjects: list[str] = Field(default_factory=list)
    target_metadata: str | None = None
    supported_task_types: list[
        Literal["classification", "regression", "segmentation", "inference"]
    ] = Field(default_factory=list)
    sensing_geometry: str | None = None
    grouping_metadata: str | None = None
    wavelength_metadata: dict[str, Any] = Field(default_factory=dict)
    adapter_readiness: Literal[
        "supported",
        "guided_declarative_import",
        "metadata_only",
    ] = "metadata_only"
    states: dict[str, bool | None] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    compatibility: dict[str, float] = Field(default_factory=dict)
    compatibility_score: float = 0.0
    hard_rejections: list[str] = Field(default_factory=list)
    usable: bool = False


def _tokens(value: str) -> set[str]:
    return {
        item
        for item in re.findall(r"[a-z0-9]+", value.lower())
        if len(item) > 2
        and item
        not in {
            "and",
            "the",
            "for",
            "with",
            "from",
            "using",
            "data",
            "dataset",
        }
    }


def _text(candidate: DatasetCandidate) -> str:
    return " ".join(
        [
            candidate.title,
            candidate.description,
            *candidate.subjects,
            candidate.target_metadata or "",
            candidate.sensing_geometry or "",
            candidate.grouping_metadata or "",
        ]
    ).lower()


def _range_from_text(value: str) -> tuple[float, float] | None:
    matches = re.findall(
        r"(?<!\d)(\d{3,5}(?:\.\d+)?)\s*(?:nm|nanometers?)\s*(?:to|[-–—])\s*"
        r"(\d{3,5}(?:\.\d+)?)\s*(?:nm|nanometers?)?",
        value,
        flags=re.IGNORECASE,
    )
    ranges = [
        (min(float(left), float(right)), max(float(left), float(right)))
        for left, right in matches
        if 100 <= float(left) <= 25_000 and 100 <= float(right) <= 25_000
    ]
    if not ranges:
        return None
    return min(item[0] for item in ranges), max(item[1] for item in ranges)


def _license_status(name: str | None) -> tuple[CommercialStatus, RedistributionStatus]:
    normalized = (name or "").lower().replace("creative commons", "cc")
    if not normalized:
        return "unclear", "unclear"
    if "noncommercial" in normalized or "nc" in normalized:
        return "prohibited", "restricted"
    if any(token in normalized for token in ("cc0", "cc by", "public domain", "odc-by")):
        return "permitted", "permitted"
    return "unclear", "unclear"


def score_candidate(candidate: DatasetCandidate, spec: DatasetSearchSpec) -> DatasetCandidate:
    """Apply inspectable compatibility components and conservative hard rejections."""

    text = _text(candidate)
    target_tokens = _tokens(f"{spec.phenomenon} {spec.target}")
    target_overlap = len(target_tokens & _tokens(text)) / max(len(target_tokens), 1)
    geometry_tokens = _tokens(spec.sensing_geometry)
    geometry_overlap = len(geometry_tokens & _tokens(text)) / max(len(geometry_tokens), 1)
    grouping_tokens = set().union(*(_tokens(item) for item in spec.grouping_needs))
    grouping_overlap = len(grouping_tokens & _tokens(text)) / max(len(grouping_tokens), 1)
    ground_truth_tokens = _tokens(spec.ground_truth_requirement)
    ground_truth_overlap = len(ground_truth_tokens & _tokens(text)) / max(
        len(ground_truth_tokens), 1
    )
    task_type_score = (
        1.0
        if spec.task_type in candidate.supported_task_types
        else 0.0
        if candidate.supported_task_types
        else 0.25
    )
    described_range = candidate.wavelength_metadata.get("range_nm")
    if not described_range:
        parsed = _range_from_text(text)
        if parsed:
            described_range = list(parsed)
            candidate.wavelength_metadata = {
                "status": "described_in_repository_metadata",
                "range_nm": described_range,
                "machine_readable_coordinates_verified": False,
            }
    required_min = spec.required_wavelength_min_nm
    required_max = spec.required_wavelength_max_nm
    wavelength_score = 0.0
    if described_range:
        wavelength_score = 1.0
        if required_min is not None and float(described_range[0]) > required_min:
            wavelength_score = 0.0
        if required_max is not None and float(described_range[1]) < required_max:
            wavelength_score = 0.0
    license_score = (
        1.0 if candidate.license and candidate.redistribution_status != "unclear" else 0.0
    )
    adapter_score = {
        "supported": 1.0,
        "guided_declarative_import": 0.55,
        "metadata_only": 0.15,
    }[candidate.adapter_readiness]
    candidate.compatibility = {
        "target_and_label": round(target_overlap, 4),
        "task_type": task_type_score,
        "sensing_geometry": round(geometry_overlap, 4),
        "wavelength_coverage": wavelength_score,
        "ground_truth": round(ground_truth_overlap, 4),
        "group_structure": round(grouping_overlap, 4),
        "license_and_rights": license_score,
        "adapter_readiness": adapter_score,
    }
    weights = {
        "target_and_label": 0.22,
        "task_type": 0.08,
        "sensing_geometry": 0.11,
        "wavelength_coverage": 0.17,
        "ground_truth": 0.15,
        "group_structure": 0.11,
        "license_and_rights": 0.11,
        "adapter_readiness": 0.05,
    }
    candidate.compatibility_score = round(
        sum(candidate.compatibility[key] * weight for key, weight in weights.items()), 4
    )
    rejections: list[str] = []
    if not candidate.persistent_identifier:
        rejections.append("Persistent provenance is unresolved.")
    if not candidate.license or candidate.redistribution_status == "unclear":
        rejections.append("License or redistribution rights are unresolved.")
    deployment = spec.deployment_conditions.lower()
    commercial_required = bool(re.search(r"\bcommercial\b", deployment)) and not bool(
        re.search(r"\bnon[- ]?commercial\b", deployment)
    )
    if commercial_required and candidate.commercial_use_status != "permitted":
        rejections.append(
            "Commercial use is required, but the repository metadata does not establish "
            "permission for commercial use."
        )
    if not described_range:
        rejections.append("Meaningful wavelength-range metadata is not present.")
    elif wavelength_score == 0:
        rejections.append("Reported wavelength coverage does not satisfy the search requirement.")
    if candidate.supported_task_types and task_type_score == 0:
        rejections.append(
            "Requested task type is incompatible with the dataset's recorded task type."
        )
    if target_overlap < 0.15:
        rejections.append("Target or label compatibility is not established by the metadata.")
    if geometry_overlap < 0.2:
        rejections.append("Sensing geometry compatibility is not established.")
    if ground_truth_overlap < 0.2:
        rejections.append("Independent ground-truth suitability is not established.")
    if grouping_overlap == 0:
        rejections.append("Defensible group, site, or scene structure is not established.")
    candidate.hard_rejections = rejections
    candidate.usable = not rejections and candidate.adapter_readiness != "metadata_only"
    candidate.states = {
        **candidate.states,
        "discoverable": True,
        "redistributable": candidate.redistribution_status == "permitted",
        "usable": candidate.usable,
    }
    return candidate


def _rights(attributes: dict[str, Any]) -> tuple[str | None, str | None]:
    rights = attributes.get("rightsList") or []
    if not rights:
        return None, None
    first = rights[0] if isinstance(rights[0], dict) else {}
    return first.get("rights") or first.get("rightsIdentifier"), first.get("rightsUri")


def search_datacite(spec: DatasetSearchSpec, limit: int = 8) -> list[DatasetCandidate]:
    query = " ".join(spec.search_terms[:8])
    user_agent = os.getenv(
        "EVOLENS_DATASET_SCOUT_USER_AGENT",
        "EvoLens/0.1 (local scientific dataset discovery)",
    )
    response = httpx.get(
        "https://api.datacite.org/dois",
        params={
            "query": query,
            "resource-type-id": "dataset",
            "page[size]": min(limit, 25),
            "sort": "relevance",
        },
        headers={"Accept": "application/vnd.api+json", "User-Agent": user_agent},
        timeout=12.0,
        follow_redirects=True,
    )
    response.raise_for_status()
    retrieved = datetime.now(UTC).isoformat()
    candidates: list[DatasetCandidate] = []
    for item in response.json().get("data", []):
        attributes = item.get("attributes", {})
        titles = attributes.get("titles") or []
        title = titles[0].get("title") if titles and isinstance(titles[0], dict) else item["id"]
        descriptions = attributes.get("descriptions") or []
        description = " ".join(
            entry.get("description", "") for entry in descriptions if isinstance(entry, dict)
        )[:8_000]
        subjects = [
            entry.get("subject", "")
            for entry in attributes.get("subjects") or []
            if isinstance(entry, dict) and entry.get("subject")
        ][:30]
        license_name, license_url = _rights(attributes)
        commercial, redistribution = _license_status(license_name)
        url = attributes.get("url")
        candidate = DatasetCandidate(
            id=f"datacite:{item['id']}",
            source="datacite",
            institution=str(attributes.get("publisher") or "Repository not reported"),
            title=str(title),
            persistent_identifier=f"doi:{item['id']}",
            version=attributes.get("version"),
            retrieved_at=retrieved,
            landing_page=url or f"https://doi.org/{item['id']}",
            license=license_name,
            license_url=license_url,
            commercial_use_status=commercial,
            redistribution_status=redistribution,
            attribution=str(attributes.get("creators") or "Creators in DataCite record"),
            description=description,
            subjects=subjects,
            adapter_readiness=("guided_declarative_import" if url else "metadata_only"),
            states={"downloadable": bool(url)},
            limitations=[
                "Repository metadata is discovery evidence, not an end-to-end adapter.",
                "Machine-readable wavelengths and labels require file inspection.",
            ],
        )
        candidates.append(score_candidate(candidate, spec))
    return candidates


def search_nasa_cmr(spec: DatasetSearchSpec, limit: int = 8) -> list[DatasetCandidate]:
    query = " ".join(spec.search_terms[:8])
    response = httpx.get(
        "https://cmr.earthdata.nasa.gov/search/collections.umm_json",
        params={"keyword": query, "page_size": min(limit, 25), "has_granules": "true"},
        headers={
            "Accept": "application/vnd.nasa.cmr.umm_results+json",
            "Client-Id": "EvoLens-Dataset-Scout",
        },
        timeout=12.0,
        follow_redirects=True,
    )
    response.raise_for_status()
    retrieved = datetime.now(UTC).isoformat()
    candidates: list[DatasetCandidate] = []
    for item in response.json().get("items", []):
        meta = item.get("meta", {})
        umm = item.get("umm", {})
        organizations = umm.get("DataCenters") or []
        institution = (
            organizations[0].get("LongName") or organizations[0].get("ShortName")
            if organizations and isinstance(organizations[0], dict)
            else "NASA Earthdata provider"
        )
        doi = (umm.get("DOI") or {}).get("DOI")
        related = umm.get("RelatedUrls") or []
        landing = next(
            (entry.get("URL") for entry in related if isinstance(entry, dict) and entry.get("URL")),
            None,
        )
        use_constraints = umm.get("UseConstraints") or {}
        license_name = use_constraints.get("Description")
        license_url = (use_constraints.get("LicenseURL") or {}).get("Linkage")
        commercial, redistribution = _license_status(license_name)
        instruments: list[str] = []
        for platform in umm.get("Platforms") or []:
            instruments.extend(
                item.get("ShortName", "")
                for item in platform.get("Instruments") or []
                if isinstance(item, dict)
            )
        science_keywords = [
            " ".join(
                str(entry.get(key, ""))
                for key in ("Category", "Topic", "Term", "VariableLevel1")
                if entry.get(key)
            )
            for entry in umm.get("ScienceKeywords") or []
            if isinstance(entry, dict)
        ]
        concept_id = meta.get("concept-id") or umm.get("ShortName")
        candidate = DatasetCandidate(
            id=f"nasa-cmr:{concept_id}",
            source="nasa_cmr",
            institution=str(institution),
            title=str(umm.get("EntryTitle") or umm.get("ShortName") or concept_id),
            persistent_identifier=f"doi:{doi}" if doi else f"cmr:{concept_id}",
            version=umm.get("Version"),
            retrieved_at=retrieved,
            landing_page=landing,
            download_url=landing,
            license=license_name,
            license_url=license_url,
            commercial_use_status=commercial,
            redistribution_status=redistribution,
            attribution=str(institution),
            description=str(umm.get("Abstract") or "")[:8_000],
            subjects=[*science_keywords[:25], *instruments[:10]],
            sensing_geometry="; ".join(instruments) or None,
            adapter_readiness=("guided_declarative_import" if landing else "metadata_only"),
            states={"downloadable": bool(landing)},
            limitations=[
                "CMR collection discovery does not prove that every granule is directly "
                "downloadable.",
                "Collection files require declarative inspection before EvoLens can use them.",
            ],
        )
        candidates.append(score_candidate(candidate, spec))
    return candidates


def search_authoritative_sources(
    spec: DatasetSearchSpec,
    *,
    limit_per_source: int = 8,
) -> tuple[list[DatasetCandidate], list[dict[str, str]]]:
    results: list[DatasetCandidate] = []
    errors: list[dict[str, str]] = []
    sources = (("datacite", search_datacite), ("nasa_cmr", search_nasa_cmr))
    for name, search in sources:
        try:
            results.extend(search(spec, limit=limit_per_source))
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            errors.append({"source": name, "error": str(error)[:500]})
    results.sort(key=lambda item: (-item.compatibility_score, item.title.lower(), item.id))
    return results, errors


def data_collection_plan(spec: DatasetSearchSpec) -> dict[str, Any]:
    return {
        "schema": "evolens.data-collection-plan/v1",
        "status": "proposed_not_measured",
        "scientific_goal": f"{spec.phenomenon}: {spec.target}",
        "required_measurements": [
            "Calibrated spectra or hyperspectral cubes with immutable wavelength coordinates",
            spec.ground_truth_requirement,
            f"Repeated samples grouped by {', '.join(spec.grouping_needs)}",
        ],
        "sampling": [
            f"Represent the intended {spec.environment} environment and deployment variability.",
            "Prespecify class balance or target-range coverage before collection.",
            "Reserve untouched sites, scenes, subjects, batches, or acquisitions for "
            "final testing.",
        ],
        "instrument_metadata": [
            "Wavelength centers, spectral resolution, FWHM, radiometric calibration, and units",
            f"Sensing geometry: {spec.sensing_geometry}",
            "Illumination, distance, field of view, calibration panel, and acquisition time",
        ],
        "validation": [
            "Group-aware train/validation/test isolation",
            "Duplicate and leakage audit",
            "Noise, wavelength drift, calibration, and domain-shift checks",
        ],
        "warning": (
            "This plan does not establish detectability or invent sensor channels. Channel "
            "search begins only after compatible paired measurements and ground truth exist."
        ),
    }
