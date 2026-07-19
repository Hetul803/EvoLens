from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session

from apps.api import dataset_scout
from apps.api.database import engine, initialize_database
from apps.api.dataset_scout import DatasetCandidate, DatasetSearchSpec, score_candidate
from apps.api.lab import _start_job
from apps.api.main import app
from apps.api.models import DatasetRecord, JobRecord


def _search_spec(*, deployment: str = "noncommercial research") -> DatasetSearchSpec:
    return DatasetSearchSpec(
        phenomenon="harmful algal bloom chlorophyll classification",
        target="harmful algal bloom class",
        task_type="classification",
        sensing_geometry="boat mounted water surface imaging spectrometer",
        sample_or_scene_unit="lake acquisition",
        required_wavelength_min_nm=400,
        required_wavelength_max_nm=800,
        ground_truth_requirement="paired field labels for every water acquisition",
        environment="freshwater lake field conditions",
        deployment_conditions=deployment,
        grouping_needs=["lake", "acquisition"],
        search_terms=["harmful algal bloom", "hyperspectral", "water"],
    )


def _candidate(candidate_id: str = "fixture") -> DatasetCandidate:
    return DatasetCandidate(
        id=candidate_id,
        source="curated_registry",
        institution="Fixture repository",
        title="Harmful algal bloom hyperspectral water acquisitions",
        persistent_identifier="doi:10.0000/fixture",
        retrieved_at=datetime.now(UTC).isoformat(),
        landing_page="https://example.test/fixture",
        download_url="https://example.test/fixture/data",
        license="CC BY-NC 4.0",
        commercial_use_status="prohibited",
        redistribution_status="restricted",
        description=(
            "Boat mounted imaging spectrometer measurements from freshwater lake field "
            "conditions with paired harmful algal bloom class field labels for every water "
            "acquisition and grouping by lake acquisition."
        ),
        wavelength_metadata={
            "range_nm": [400, 800],
            "machine_readable_coordinates_verified": True,
        },
        supported_task_types=["classification"],
        adapter_readiness="supported",
        states={"downloadable": True},
    )


def test_dataset_scout_keeps_rights_as_a_hard_scientific_constraint() -> None:
    research = score_candidate(_candidate("research"), _search_spec())
    assert all("Commercial use" not in reason for reason in research.hard_rejections)

    commercial = score_candidate(
        _candidate("commercial"),
        _search_spec(deployment="commercial environmental monitoring product"),
    )
    assert commercial.usable is False
    assert any("Commercial use is required" in reason for reason in commercial.hard_rejections)
    assert commercial.states["discoverable"] is True
    assert commercial.states["redistributable"] is False


def test_dataset_scout_rejects_task_and_domain_false_positives() -> None:
    soil = _candidate("soil-regression").model_copy(
        update={
            "title": "Global soil spectral reflectance library",
            "description": (
                "VisNIR soil spectra with organic carbon reference measurements grouped "
                "by sampling site."
            ),
            "target_metadata": "soil organic carbon",
            "sensing_geometry": "laboratory soil spectra",
            "grouping_metadata": "sampling site",
            "supported_task_types": ["regression"],
        }
    )

    result = score_candidate(soil, _search_spec(deployment="commercial monitoring product"))

    assert result.usable is False
    assert any("Requested task type is incompatible" in reason for reason in result.hard_rejections)
    assert any("Target or label compatibility" in reason for reason in result.hard_rejections)
    assert any("Sensing geometry compatibility" in reason for reason in result.hard_rejections)


def test_dataset_scout_isolates_authoritative_source_failures(monkeypatch) -> None:
    survivor = score_candidate(_candidate("survivor"), _search_spec())

    def fail_datacite(spec: DatasetSearchSpec, limit: int = 8) -> list[DatasetCandidate]:
        del spec, limit
        raise ValueError("fixture source unavailable")

    def return_cmr(spec: DatasetSearchSpec, limit: int = 8) -> list[DatasetCandidate]:
        del spec, limit
        return [survivor]

    monkeypatch.setattr(dataset_scout, "search_datacite", fail_datacite)
    monkeypatch.setattr(dataset_scout, "search_nasa_cmr", return_cmr)
    results, errors = dataset_scout.search_authoritative_sources(_search_spec())
    assert [item.id for item in results] == ["survivor"]
    assert errors == [{"source": "datacite", "error": "fixture source unavailable"}]


def test_local_settings_request_ids_and_offline_scientist_are_truthful(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with TestClient(app) as client:
        settings = client.get("/lab/settings/local", headers={"X-Request-ID": "evl-test-id"})
        assert settings.status_code == 200
        assert settings.headers["X-Request-ID"] == "evl-test-id"
        payload = settings.json()
        assert payload["privacy"]["raw_private_data_sent_to_openai_by_default"] is False
        assert payload["binding"]["security_boundary"] == "local_loopback"
        assert payload["locations"]["database_location"].endswith("evolens-test.db")

        project = client.post(
            "/lab/projects",
            json={
                "name": "Scientist fixture",
                "objective": "Classify a grouped spectral target without inventing evidence.",
                "task_type": "classification",
            },
        )
        assert project.status_code == 201
        project_id = project.json()["id"]
        response = client.post(
            f"/lab/projects/{project_id}/scientist/responses",
            json={"purpose": "explain_page", "current_page": "project_overview"},
        )
        assert response.status_code == 201, response.text
        answer = response.json()
        assert answer["mode"] == "offline_sample"
        assert answer["status"] == "explained"
        assert answer["context_manifest"]["raw_data_sent"] is False
        assert answer["answer"]["response_kind"] == "explanation"
        assert answer["validation"]["approved"] is False


def test_dataset_scout_returns_a_collection_plan_instead_of_channels(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with TestClient(app) as client:
        specification = client.post(
            "/lab/dataset-scout/specifications",
            json={
                "scientific_goal": (
                    "Detect harmful algal blooms from a small boat using paired field labels."
                )
            },
        )
        assert specification.status_code == 201, specification.text
        payload = specification.json()
        assert payload["mode"] == "offline_sample"
        assert payload["raw_data_sent"] is False
        search = client.post(
            "/lab/dataset-scout/searches",
            json={
                "specification": payload["specification"],
                "include_external_sources": False,
            },
        )
        assert search.status_code == 200, search.text
        results = search.json()
        assert results["safety"]["automatic_download"] is False
        assert results["safety"]["automatic_gallery_addition"] is False
        if results["usable_candidate_count"] == 0:
            plan = results["data_collection_plan"]
            assert plan["status"] == "proposed_not_measured"
            assert "does not establish detectability" in plan["warning"]


def test_project_actions_preserve_evidence_integrity() -> None:
    with TestClient(app) as client:
        created = client.post(
            "/lab/projects",
            json={
                "name": "Project actions fixture",
                "objective": "Keep project controls recoverable.",
                "task_type": "regression",
            },
        )
        project_id = created.json()["id"]
        renamed = client.patch(
            f"/lab/projects/{project_id}", json={"name": "Renamed local project"}
        )
        assert renamed.status_code == 200
        assert renamed.json()["name"] == "Renamed local project"

        duplicated = client.post(f"/lab/projects/{project_id}/duplicate")
        assert duplicated.status_code == 201
        copy = duplicated.json()
        assert copy["name"] == "Renamed local project copy"
        assert copy["selected_sensor_design"] is None
        assert copy["selected_model"] is None
        assert "Scientific results were not copied" in copy["warnings"][0]

        archived = client.post(f"/lab/projects/{project_id}/archive")
        assert archived.json()["archived"] is True
        restored = client.post(f"/lab/projects/{project_id}/restore")
        assert restored.json()["archived"] is False
        assert client.delete(f"/lab/projects/{project_id}").status_code == 409
        deleted = client.delete(f"/lab/projects/{project_id}?confirm=true")
        assert deleted.json() == {"id": project_id, "deleted": True, "recoverable": True}
        assert client.get(f"/lab/projects/{project_id}").status_code == 404
        assert client.get(f"/lab/projects/{copy['id']}").status_code == 200


def test_jobs_deduplicate_cancel_retry_and_recover_after_restart() -> None:
    configuration = {"dataset_id": "fixture", "channels": 4, "seed": 5602}
    with Session(engine) as session:
        running = _start_job(
            session,
            project_id=None,
            job_type="sensor_design",
            configuration=configuration,
        )
        running_id = running.id
        with pytest.raises(HTTPException, match="equivalent job is already active"):
            _start_job(
                session,
                project_id=None,
                job_type="sensor_design",
                configuration=configuration,
            )
        queued = JobRecord(
            job_type="model_training",
            status="queued",
            stage="queued",
            configuration_json=json.dumps({"model_name": "ridge"}),
            deduplication_key="queued-retry-fixture",
        )
        session.add(queued)
        session.commit()
        session.refresh(queued)
        queued_id = queued.id

    with TestClient(app) as client:
        cancelled = client.post(f"/lab/jobs/{queued_id}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"
        retry = client.post(f"/lab/jobs/{queued_id}/retry")
        assert retry.status_code == 200
        assert retry.json()["endpoint"] == "/lab/models/train"
        assert retry.json()["creates_new_immutable_artifacts"] is True

    initialize_database()
    with Session(engine) as session:
        recovered = session.get(JobRecord, running_id)
        assert recovered is not None
        assert recovered.status == "failed"
        assert recovered.stage == "interrupted"
        assert recovered.recovery_status == "retry_required"


def test_dataset_list_isolates_missing_corrupt_and_checksum_mismatch(
    tmp_path: Path,
) -> None:
    valid_path = tmp_path / "valid.npz"
    np.savez_compressed(
        valid_path,
        X=np.random.default_rng(5602).normal(size=(24, 4)).astype(np.float32),
        wavelengths=np.array([450.0, 550.0, 650.0, 750.0]),
        y=np.tile([0, 1], 12),
        groups=np.repeat(np.arange(12), 2),
        metadata=json.dumps(
            {
                "dataset_id": "availability-fixture",
                "wavelength_units": "nm",
                "wavelength_metadata_type": "verified_fixture",
            }
        ),
    )
    corrupt_path = tmp_path / "corrupt.npz"
    corrupt_path.write_bytes(b"not a scientific container")
    manifest = json.dumps(
        {
            "task_type": "classification",
            "target_names": ["a", "b"],
            "license_name": "test-only",
            "official_source": "test fixture",
        }
    )
    with Session(engine) as session:
        session.add_all(
            [
                DatasetRecord(
                    id="missing-artifact-fixture",
                    version="1",
                    display_name="Missing fixture",
                    manifest_json=manifest,
                    installed=True,
                    processed_path=str(tmp_path / "missing.npz"),
                ),
                DatasetRecord(
                    id="corrupt-artifact-fixture",
                    version="1",
                    display_name="Corrupt fixture",
                    manifest_json=manifest,
                    installed=True,
                    processed_path=str(corrupt_path),
                ),
                DatasetRecord(
                    id="checksum-artifact-fixture",
                    version="1",
                    display_name="Checksum fixture",
                    manifest_json=manifest,
                    installed=True,
                    processed_path=str(valid_path),
                    checksum="0" * 64,
                ),
            ]
        )
        session.commit()

    with TestClient(app) as client:
        response = client.get("/datasets")
        assert response.status_code == 200
        records = {item["id"]: item for item in response.json()}
        assert records["missing-artifact-fixture"]["availability"]["status"] == "unavailable"
        assert records["corrupt-artifact-fixture"]["availability"]["status"] == "corrupt"
        assert records["checksum-artifact-fixture"]["availability"]["status"] == "checksum_mismatch"
        assert records["hypso1-sea-land-cloud"]["availability"]["status"] == "ready"


def test_openapi_exposes_production_routes_and_patch_cors() -> None:
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        assert "/references/initialize" in schema["paths"]
        assert "/references/comparison" in schema["paths"]
        assert "/demo/initialize" not in schema["paths"]
        assert "/showcases/comparison" not in schema["paths"]
        assert "patch" in schema["paths"]["/lab/projects/{project_id}"]
        preflight = client.options(
            "/lab/projects/example",
            headers={
                "Origin": "http://127.0.0.1:3000",
                "Access-Control-Request-Method": "PATCH",
            },
        )
        assert preflight.status_code == 200
        assert "PATCH" in preflight.headers["access-control-allow-methods"]
        simple = client.get("/health", headers={"Origin": "http://127.0.0.1:3000"})
        assert simple.headers["access-control-expose-headers"] == "X-Request-ID"
