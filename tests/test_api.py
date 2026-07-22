from __future__ import annotations

import io
import json
import time
import zipfile
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from apps.api import main
from apps.api.main import app
from apps.api.schemas import ScientistEvidenceRequest
from apps.api.scientist import create_proposal

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as value:
        yield value


def test_health_and_real_registry(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["product"] == "EvoLens"

    response = client.get("/datasets")
    assert response.status_code == 200
    records = {item["id"]: item for item in response.json()}
    assert records["hypso1-sea-land-cloud"]["samples"] == 8_400
    assert records["hypso1-sea-land-cloud"]["license"] == "CC BY-NC-SA 4.0"
    assert records["ossl-icraf-isric-visnir"]["samples"] == 1_979
    assert "selected ICRAF.ISRIC" in records["ossl-icraf-isric-visnir"]["license"]

    comparison = client.get("/references/comparison")
    assert comparison.status_code == 200
    items = comparison.json()["items"]
    assert len(items) == 2
    assert {item["dataset"]["task_type"] for item in items} == {
        "classification",
        "regression",
    }
    assert len({item["candidate"]["genome_hash"] for item in items}) == 2


@pytest.mark.parametrize("dataset_id", ["hypso1", "ossl"])
def test_precomputed_reference_is_measured_and_persisted(
    client: TestClient, dataset_id: str
) -> None:
    response = client.post("/references/initialize", json={"dataset_id": dataset_id})
    assert response.status_code == 200
    payload = response.json()
    assert payload["candidates"]
    assert payload["candidates"][0]["selected"] is True
    assert payload["candidates"][0]["test_metrics"]
    assert "Precomputed measured public reference" in payload["artifact_label"]
    persisted = client.get(f"/runs/{payload['run']['id']}")
    assert persisted.status_code == 200
    assert persisted.json()["status"] == "completed"


def test_background_run_lifecycle_uses_engine_result(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifact = json.loads((ROOT / "data/showcases/hypso1-sea-land-cloud-showcase.json").read_text())
    monkeypatch.setattr(main, "run_evolution", lambda *args, **kwargs: artifact)
    created = client.post(
        "/runs",
        json={
            "dataset_id": "hypso1",
            "config": {
                "channels": 4,
                "population": 4,
                "generations": 1,
                "seed": 901,
                "estimator": "extra_trees",
            },
        },
    )
    assert created.status_code == 201
    run_id = created.json()["id"]
    assert client.post(f"/runs/{run_id}/start").status_code == 202
    for _ in range(100):
        result = client.get(f"/runs/{run_id}").json()
        if result["status"] in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.01)
    assert result["status"] == "completed"
    assert result["candidates"][0]["test_metrics"]


def test_private_upload_runs_exact_file_and_requires_gpt_consent(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    rng = np.random.default_rng(56)
    buffer = io.BytesIO()
    np.savez_compressed(
        buffer,
        X=rng.normal(size=(50, 12)).astype(np.float32),
        wavelengths=np.linspace(450, 950, 12),
        y=np.linspace(0.2, 4.8, 50),
        groups=np.repeat(np.arange(10), 5),
        sample_ids=np.asarray([f"sample-{index}" for index in range(50)]),
        metadata=np.asarray(json.dumps({"wavelength_unit": "nm", "wavelength_status": "declared"})),
    )
    uploaded = client.post(
        "/datasets/upload",
        files={"file": ("private-soil.npz", buffer.getvalue(), "application/octet-stream")},
        data={"target_column": "target", "group_column": "group_id"},
    )
    assert uploaded.status_code == 201
    dataset = uploaded.json()
    assert dataset["kind"] == "uploaded"
    assert dataset["task_type"] == "regression"
    assert dataset["samples"] == 50
    assert dataset["groups"] == 10

    artifact = json.loads(
        (ROOT / "data/showcases/ossl-icraf-isric-visnir-showcase.json").read_text()
    )
    called: dict[str, object] = {}

    def run_uploaded(path: str, config: dict[str, object], **_: object) -> dict[str, object]:
        called["path"] = path
        called["config"] = config
        return artifact

    monkeypatch.setattr(main, "run_evolution", run_uploaded)
    created = client.post(
        "/runs",
        json={
            "dataset_id": dataset["id"],
            "config": {"channels": 3, "population": 4, "generations": 1, "seed": 56},
        },
    )
    assert created.status_code == 201
    run_id = created.json()["id"]
    assert client.post(f"/runs/{run_id}/start").status_code == 202
    for _ in range(100):
        result = client.get(f"/runs/{run_id}").json()
        if result["status"] in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.01)
    assert result["status"] == "completed"
    assert str(called["path"]).endswith(f"{dataset['id']}.npz")
    run_config = called["config"]
    assert isinstance(run_config, dict)
    assert run_config["task"]["task_type"] == "regression"
    assert run_config["split"]["strategy"] == "group_stratified"

    denied = client.post("/scientist/proposals", json={"run_id": run_id, "evidence": {}})
    assert denied.status_code == 409
    approved = client.post(
        "/scientist/proposals",
        json={
            "run_id": run_id,
            "evidence": {"explicit_private_summary_approval": True},
        },
    )
    assert approved.status_code == 201


def test_offline_scientist_approval_execution_and_export(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    reference = client.post("/references/initialize", json={"dataset_id": "hypso1"}).json()
    run_id = reference["run"]["id"]
    proposed = client.post("/scientist/proposals", json={"run_id": run_id, "evidence": {}})
    assert proposed.status_code == 201
    proposal = proposed.json()
    assert proposal["label"] == "Sample scientist report — live GPT-5.6 disabled"
    assert proposal["validation"]["approved"] is True

    proposal_id = proposal["id"]
    approved = client.post(f"/scientist/proposals/{proposal_id}/approve")
    assert approved.status_code == 200
    executed = client.post(f"/scientist/proposals/{proposal_id}/execute")
    assert executed.status_code == 200
    assert executed.json()["result"]["held_out_test_used"] is False
    assert executed.json()["result"]["measurements"]
    assert executed.json()["interpretation"].startswith(
        "Sample post-experiment interpretation — live GPT-5.6 disabled"
    )

    exported = client.post(f"/runs/{run_id}/export")
    assert exported.status_code == 201
    downloaded = client.get(exported.json()["download_url"])
    assert downloaded.status_code == 200
    with zipfile.ZipFile(io.BytesIO(downloaded.content)) as archive:
        assert {
            "sensor_spec.json",
            "task_spec.json",
            "dataset_manifest.json",
            "metrics_validation.json",
            "metrics_test.json",
            "deployment_profile.json",
            "run_manifest.json",
            "limitations.md",
        }.issubset(archive.namelist())
        assert len(archive.namelist()) == 20
        manifest = json.loads(archive.read("run_manifest.json"))
        assert manifest["run_id"] == run_id
        assert manifest["dataset"]["provenance_complete"] is True
        assert manifest["dataset"]["declared_source"]
        assert manifest["dataset"]["declared_citation"]


def test_scientist_schema_rejects_raw_payload() -> None:
    with pytest.raises(ValueError, match="raw spectra"):
        ScientistEvidenceRequest(
            run_id="run",
            task_type="regression",
            dataset_id="dataset",
            sample_count=20,
            aggregate_metrics={"raw_spectra": [[1.0, 2.0]]},
        )


def test_offline_proposal_is_model_authored_label_not_measurement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    evidence = ScientistEvidenceRequest(
        run_id="run",
        task_type="regression",
        dataset_id="dataset",
        sample_count=200,
        group_count=50,
    )
    envelope = create_proposal(evidence)
    assert envelope.mode == "offline_sample"
    assert envelope.label == "Sample scientist report — live GPT-5.6 disabled"
    assert envelope.validation["approved"] is True
