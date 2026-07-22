"""Deployment-boundary tests for the anonymous hosted reference."""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api import main
from apps.api.runtime import RuntimeSettings
from apps.api.security import hosted_route_allowed

ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hosted_environment(monkeypatch: pytest.MonkeyPatch, data_dir: Path) -> None:
    monkeypatch.setenv("EVOLENS_DEPLOYMENT_MODE", "hosted_reference")
    monkeypatch.setenv("EVOLENS_DATA_DIR", str(data_dir))
    monkeypatch.setenv("PUBLIC_WEB_URL", "http://127.0.0.1:3000")
    monkeypatch.setenv("CORS_ORIGINS", "http://127.0.0.1:3000")
    monkeypatch.setenv("TRUSTED_HOSTS", "testserver,127.0.0.1")
    monkeypatch.setenv("EVOLENS_ALLOW_INSECURE_HOSTED_HTTP", "true")
    monkeypatch.setenv("EVOLENS_ENABLE_API_DOCS", "false")
    monkeypatch.setenv("GPT_MAX_CALLS_PER_SESSION", "1")
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def test_hosted_route_policy_is_fail_closed() -> None:
    assert hosted_route_allowed("GET", "/references/hypso1", docs_enabled=False)
    assert hosted_route_allowed("POST", "/hosted/scientist/reference", docs_enabled=False)
    assert not hosted_route_allowed("POST", "/lab/projects", docs_enabled=False)
    assert not hosted_route_allowed("GET", "/lab/settings/local", docs_enabled=False)
    assert not hosted_route_allowed("GET", "/docs", docs_enabled=False)
    assert hosted_route_allowed("GET", "/docs", docs_enabled=True)


def test_hosted_settings_reject_wildcards(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _hosted_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("CORS_ORIGINS", "*")
    with pytest.raises(RuntimeError, match="wildcard"):
        RuntimeSettings.from_env().validate()


def test_hosted_reference_is_immutable_bounded_and_exportable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _hosted_environment(monkeypatch, tmp_path)
    artifact = ROOT / "data/showcases/hypso1-sea-land-cloud-showcase.json"
    before = _sha256(artifact)
    with TestClient(main.app) as client:
        reference = client.get("/references/hypso1-sea-land-cloud")
        assert reference.status_code == 200
        assert reference.json()["physical_validation"] is False
        assert reference.headers["X-Content-Type-Options"] == "nosniff"

        mutation = client.post(
            "/lab/projects",
            json={"name": "not allowed", "objective": "mutate canonical evidence"},
        )
        assert mutation.status_code == 403
        assert client.get("/lab/settings/local").status_code == 403
        assert client.get("/docs").status_code == 403

        answer = client.post(
            "/hosted/scientist/reference",
            headers={"X-EvoLens-Session": "hosted-test-session"},
            json={
                "dataset_id": "hypso1-sea-land-cloud",
                "purpose": "explain_fragility",
            },
        )
        assert answer.status_code == 200
        assert answer.json()["mode"] == "offline_sample"
        assert "physical" in answer.json()["scientific_boundary"].lower()
        exhausted = client.post(
            "/hosted/scientist/reference",
            headers={"X-EvoLens-Session": "hosted-test-session"},
            json={
                "dataset_id": "hypso1-sea-land-cloud",
                "purpose": "explain_result",
            },
        )
        assert exhausted.status_code == 429

        exported = client.get("/hosted/references/hypso1-sea-land-cloud/export")
        assert exported.status_code == 200
        with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
            assert {"README.md", "dataset-manifest.json", "reference-result.json"}.issubset(
                archive.namelist()
            )

        oversized = client.post(
            "/hosted/scientist/reference",
            content=b"x" * (1024 * 1024 + 1),
            headers={"Content-Type": "application/json"},
        )
        assert oversized.status_code == 413
    assert _sha256(artifact) == before
