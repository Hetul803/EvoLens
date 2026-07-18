from __future__ import annotations

import json

from fastapi.testclient import TestClient

from apps.api.lab import _merge_project_settings
from apps.api.main import app
from apps.api.models import LabProjectRecord


def test_project_workflow_pointers_merge_without_discarding_settings() -> None:
    project = LabProjectRecord(
        name="Pointer persistence",
        objective="Keep workflow context across routes.",
        settings_json='{"interface_density":"compact"}',
    )

    _merge_project_settings(project, selected_model_experiment_id="model-123")
    _merge_project_settings(project, selected_verification_report_id="report-456")

    assert json.loads(project.settings_json) == {
        "interface_density": "compact",
        "selected_model_experiment_id": "model-123",
        "selected_verification_report_id": "report-456",
    }


def test_complete_lab_capabilities_projects_and_offline_gpt(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with TestClient(app) as client:
        capabilities = client.get("/lab/capabilities")
        assert capabilities.status_code == 200
        payload = capabilities.json()
        assert len(payload["formats"]) >= 8
        assert payload["gpt"]["mode"] == "offline_sample"
        assert payload["gpt"]["model"] == "gpt-5.6-sol"
        assert payload["gpt"]["key_exposed_to_frontend"] is False

        created = client.post(
            "/lab/projects",
            json={
                "name": "API lifecycle test",
                "objective": "Classify a paired spectral target with scene isolation.",
                "mode": "expert",
                "task_type": "classification",
            },
        )
        assert created.status_code == 201
        project_id = created.json()["id"]
        fetched = client.get(f"/lab/projects/{project_id}")
        assert fetched.status_code == 200
        assert fetched.json()["gpt_budget"]["require_approval_before_followup"] is True

        status = client.get("/lab/gpt/status", params={"project_id": project_id})
        assert status.json()["api_key_exposed_to_frontend"] is False
        assert "Offline sample" in status.json()["label"]
        connection = client.post("/lab/gpt/connection-test")
        assert connection.status_code == 409


def test_forge_executes_only_trusted_specs_and_never_research_source() -> None:
    with TestClient(app) as client:
        validated = client.post(
            "/lab/forge/validate",
            json={
                "name": "small spectral network",
                "task_type": "classification",
                "preprocessing": ["snv"],
                "blocks": [{"type": "conv1d", "width": 16}],
                "loss": "cross_entropy",
                "epochs": 2,
                "batch_size": 16,
            },
        )
        assert validated.status_code == 200
        compiled = validated.json()["compiled"]
        assert compiled["model_name"] == "cnn1d"
        assert compiled["safety"] == {
            "trusted_components_only": True,
            "arbitrary_code_execution": False,
            "shell_execution": False,
            "dynamic_imports": False,
        }

        draft = client.post(
            "/lab/forge/research-draft",
            json={
                "title": "Non-executable idea",
                "algorithm_description": "A draft architecture outside the trusted registry.",
                "pseudocode": "propose(); do_not_execute()",
                "mathematical_objective": "minimize validation loss",
                "falsification_tests": ["shuffled-label control"],
                "proposed_unit_tests": ["shape test"],
                "source_code_draft": "raise RuntimeError('this must never run')",
            },
        )
        assert draft.status_code == 200
        assert draft.json()["status"] == "stored_not_executed"
        assert draft.json()["executable"] is False
        assert draft.json()["review_required"] is True
