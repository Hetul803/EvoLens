import { expect, test, type Page, type Route } from "@playwright/test";

const project = {
  id: "project-connected-001",
  name: "Coastal water classifier",
  objective: "Classify water, land, and cloud while holding acquisition scenes together.",
  mode: "simple",
  task_type: "classification",
  dataset_id: "hypso1-sea-land-cloud",
  status: "complete",
  settings: {
    selected_sensor_design_id: "design-004",
    selected_model_id: "model-eye-004",
    selected_verification_id: "verification-004",
    latest_inference_id: "inference-004",
    selected_export_id: "export-004",
  },
  warnings: ["Physical validation has not been performed."],
  archived: false,
  current_stage: "complete",
  recommended_next_action: { label: "Review and export evidence", href: "/export" },
  updated_at: "2026-07-18T12:00:00Z",
};

const sensor = {
  id: "design-004",
  project_id: project.id,
  dataset_id: project.dataset_id,
  dataset_version_id: "dataset-sha",
  preprocessing_version_id: "prep-sha",
  split_version_id: "split-sha",
  method: "sequential_forward",
  status: "completed",
  relationship_status: "linked",
  transformed_input_checksum: "compact-sha",
  result: {
    channels: [
      { center: 448, fwhm: 24, exposure: 1 },
      { center: 537, fwhm: 30, exposure: 1 },
      { center: 668, fwhm: 32, exposure: 1 },
      { center: 742, fwhm: 38, exposure: 1 },
    ],
    validation_score: 0.9344,
    validation_metrics: { balanced_accuracy: 0.9344 },
    test_metrics: null,
    split: { strategy: "group_stratified", group_aware: true },
    seed: 5602,
  },
  created_at: "2026-07-18T12:00:00Z",
};

const modelResult = {
  selected_model: "extra_trees_classifier",
  selection_statement: "Selected on grouped validation, frozen, then tested once.",
  validation_primary: 0.9344,
  test_primary: 0.7639,
  validation_metrics: { balanced_accuracy: 0.9344 },
  test_metrics: { balanced_accuracy: 0.7639 },
  source_bands: 112,
  input_dimensionality: 4,
  model_size_bytes: 48320,
  trials: [{ model_name: "extra_trees_classifier", validation_primary: 0.9344, training_seconds: 1.2, model_size_bytes: 48320 }],
};

const model = {
  id: "model-eye-004",
  project_id: project.id,
  dataset_id: project.dataset_id,
  dataset_version_id: "dataset-sha",
  preprocessing_version_id: "prep-sha",
  split_version_id: "split-sha",
  model_name: "extra_trees_classifier",
  status: "completed",
  input_mode: "selected_virtual_sensor",
  sensor_design_id: sensor.id,
  relationship_status: "linked",
  transformed_input_checksum: "compact-sha",
  reference_model_id: "model-full-004",
  result: modelResult,
  artifact_available: true,
  created_at: "2026-07-18T12:02:00Z",
};

const verificationReport = {
  id: "verification-004",
  status: "completed",
  report_card: { leakage: "pass", duplicates: "pass", robustness: "fragile", physical_validation: "not evaluated" },
  leakage_checks: { status: "pass", index_overlap: false, group_overlap: {}, statement: "No train, validation, or held-out group overlap was measured." },
  duplicate_check: { status: "pass", cross_partition_duplicates: { train_test: 0 }, within_dataset_duplicate_rows: 0 },
  shuffled_label_test: { status: "pass", score: 0.35, chance_reference: 0.333, statement: "Shuffled labels remained near chance." },
  repeated_seed_stability: { scores: [0.76, 0.77, 0.75], mean: 0.76, standard_deviation: 0.01 },
  statistical_evidence: { held_out_bootstrap_95_percent_ci: { lower: 0.72, median: 0.764, upper: 0.80 }, effect_vs_chance: 0.43, validation_test_gap: 0.1705 },
  validation_metrics: { balanced_accuracy: 0.9344 },
  test_metrics: { balanced_accuracy: 0.7639 },
  robustness: [{ stress: "wavelength_drift", primary_score: 0.69, degradation: 0.0739 }],
  calibration: { expected_calibration_error: 0.08 },
  physical_validation: false,
};

const assessment = {
  policy_version: "evolens-result-status/v1",
  status: "Fragile",
  reasons: ["Held-out performance is below measured spectral baselines.", "The validation-to-test gap is substantial."],
  physical_validation: false,
  recommended_action: "Further design work recommended",
};

const inferenceResult = {
  id: "inference-004",
  download_url: "/lab/inference/inference-004/download",
  task_type: "classification",
  model_name: "extra_trees_classifier",
  samples: 2,
  sensor_design_id: sensor.id,
  input_mode: "selected_virtual_sensor",
  prediction_checksum: "prediction-sha",
  compatibility: { status: "exact_grid", interpolated: false, maximum_shift: 0, sensor_transform_applied: true, selected_channels: 4 },
  rows: [{ sample_id: "new-1", prediction: "water", confidence: 0.86 }, { sample_id: "new-2", prediction: "cloud", confidence: 0.79 }],
  ood: { method: "spectral_distance", threshold: 2.4, flagged: 0, statement: "No practical OOD indicators were raised." },
  warnings: [],
};

const aggregate = {
  ...project,
  data_readiness: { ready: true, dataset: { id: project.dataset_id, name: "HYPSO-1", status: "ready" } },
  selected_sensor_design: sensor,
  selected_model: model,
  selected_verification: { id: verificationReport.id, status: "completed", assessment, report: verificationReport },
  latest_inference: { id: inferenceResult.id, status: "completed", result: inferenceResult, prediction_checksum: "prediction-sha" },
  selected_export: { id: "export-004", status: "completed", artifact_checksum: "export-sha" },
  versions: {
    sensor_designs: [sensor],
    models: [model],
    verification_reports: [{ id: verificationReport.id, status: "completed" }],
    inference_runs: [{ id: inferenceResult.id, status: "completed" }],
    exports: [{ id: "export-004", status: "completed" }],
    channel_count_recommendations: [],
    gpt_proposals: [],
  },
  legacy_unlinked: { sensor_designs: [], models: [], verification_reports: [], inference_runs: [], exports: [] },
  recent_activity: [{ id: "activity-1", event_type: "export_completed", created_at: "2026-07-18T12:10:00Z" }],
  jobs: [{ id: "job-1", job_type: "export", status: "completed", progress: 1, stage: "completed" }],
};

const datasets = [
  {
    id: "hypso1-sea-land-cloud",
    name: "HYPSO-1 sea / land / cloud",
    description: "Prepared public orbital scene classification reference.",
    task_type: "classification",
    target: "sea / land / cloud",
    license: "CC BY-NC-SA 4.0",
    commercial_use_status: "prohibited",
    installed: true,
    number_of_bands: 120,
    samples: 8400,
    bands: 112,
    wavelength_min: 400,
    wavelength_max: 800,
    availability: { status: "ready", ready: true, explanation: "The prepared dataset is available and validated." },
  },
  {
    id: "unavailable-reference",
    name: "Unavailable public reference",
    description: "A registry record whose local derivative is absent.",
    task_type: "regression",
    target: "laboratory target",
    license: "CC BY 4.0",
    commercial_use_status: "permitted",
    installed: false,
    number_of_bands: 250,
    availability: { status: "unavailable", ready: false, explanation: "The local dataset artifact is unavailable. Restore or prepare it before running this reference experiment.", recovery_action: "make dataset-prepare DATASET=unavailable-reference" },
  },
];

const capabilities = {
  formats: [],
  models: [{ id: "extra_trees_classifier", family: "tree_ensemble", task: "classification" }],
  channel_methods: [{ id: "sequential_forward", family: "classical", implementation: "trusted engine" }],
  tasks: ["classification", "regression"],
  gpt: { mode: "offline_sample", model: "gpt-5.6-sol", key_exposed_to_frontend: false, pricing_rates_configured: false, budget: {} },
};

const visualEvidence = {
  schema: "evolens.visual-evidence/v1",
  project_id: project.id,
  task_type: "classification",
  dataset_version_id: "dataset-sha",
  split_version_id: "split-sha",
  sensor_design_id: sensor.id,
  selected_eye_model_id: model.id,
  full_spectrum_reference_model_id: "model-full-004",
  wavelengths: [440, 500, 560, 620, 680, 740],
  channels: sensor.result.channels,
  representative_spectra: [{ sample_index: 1, split: "held_out_test", group: "scene-8", target: "water", spectrum: [0.2, 0.3, 0.5, 0.35, 0.18, 0.1] }],
  held_out_rows: [{ sample_index: 1, group: "scene-8", actual: "water", selected_eye_prediction: "water", full_spectrum_prediction: "water", selected_eye_error: false, full_spectrum_error: false, uncertainty_indicator: 0.14, ood_indicator: false }],
  robustness: verificationReport.robustness,
  calibration: verificationReport.calibration,
  channel_ablation: { status: "unavailable", explanation: "Run a linked channel-ablation experiment to add this evidence." },
  evidence_checksum: "visual-evidence-sha",
  physical_validation: false,
};

const reference = {
  dataset: { name: "HYPSO-1", samples: 8400, bands: 112 },
  candidate: { genome: { channel_count: 4 }, validation_metrics: { balanced_accuracy: 0.9344 }, test_metrics: { balanced_accuracy: 0.7639 } },
  assessment,
  artifact_sha256: "reference-artifact-sha",
  physical_validation: false,
};

async function mockApi(page: Page, options: { emptyProjects?: boolean } = {}) {
  let created = !options.emptyProjects;
  await page.route("http://127.0.0.1:8000/**", async (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/health") return route.fulfill({ json: { status: "ok" } });
    if (path === "/datasets") return route.fulfill({ json: datasets });
    if (path === "/lab/capabilities") return route.fulfill({ json: capabilities });
    if (path === "/lab/projects" && request.method() === "POST") {
      created = true;
      return route.fulfill({ status: 201, json: project });
    }
    if (path === "/lab/projects") return route.fulfill({ json: created ? [project] : [] });
    if (path === `/lab/projects/${project.id}/aggregate`) return route.fulfill({ json: aggregate });
    if (path === `/lab/projects/${project.id}`) return route.fulfill({ json: aggregate });
    if (path === `/lab/projects/${project.id}/visual-evidence`) return route.fulfill({ json: visualEvidence });
    if (path === "/references/hypso1-sea-land-cloud") return route.fulfill({ json: reference });
    if (path === `/lab/datasets/${project.dataset_id}/recommendation`) return route.fulfill({ json: { suggested_model: "extra_trees_classifier", reason: { samples: 8400, bands: 112, has_cube: true }, warning: "Compare against the full-spectrum reference.", neural_not_automatic: false } });
    if (path === "/lab/exports/export-004") return route.fulfill({ json: { id: "export-004", status: "completed", artifact_checksum: "export-sha", download_url: "/lab/exports/export-004/download", manifest: { ...aggregate, claims_boundary: "Candidate virtual sensor only; physical validation has not been performed." } } });
    return route.fulfill({ status: 404, headers: { "X-Request-ID": "evl-e2e-missing" }, json: { detail: `Not mocked: ${request.method()} ${path}` } });
  });
}

test("creates a project with a scientifically explicit objective", async ({ page }) => {
  await mockApi(page, { emptyProjects: true });
  await page.goto("/projects");
  await page.getByLabel("Name").fill(project.name);
  await page.getByLabel("Scientific objective").fill(project.objective);
  await page.getByLabel("Starter data").selectOption(project.dataset_id);
  await page.getByRole("button", { name: "Create and continue" }).click();
  await expect(page).toHaveURL(new RegExp(`/projects/${project.id}$`));
  await expect(page.getByRole("heading", { name: project.name })).toBeVisible();
  await expect(page.getByText("Review and export evidence").first()).toBeVisible();
});

test("rehydrates the connected selected-eye evidence chain across routes and refresh", async ({ page }) => {
  await mockApi(page);
  await page.addInitScript((value) => window.localStorage.setItem("evolens.project-context.v2", JSON.stringify(value)), { projectId: project.id, mode: "simple" });

  await page.goto(`/projects/${project.id}`);
  await expect(page.getByRole("heading", { name: project.name })).toBeVisible();
  await expect(page.getByText("Review and export evidence").first()).toBeVisible();

  await page.goto("/design");
  await expect(page.getByRole("heading", { name: "Design Lab" })).toBeVisible();
  await expect(page.getByText("0.9344").first()).toBeVisible();
  await expect(page.getByText("Test sealed")).toBeVisible();

  await page.goto("/models");
  await expect(page.getByText("Model trained on selected virtual sensor")).toBeVisible();
  await expect(page.getByText("0.7639").first()).toBeVisible();

  await page.goto("/verification");
  await expect(page.getByText("Fragile.")).toBeVisible();
  await expect(page.getByText("Further design work recommended")).toBeVisible();

  await page.goto("/vision");
  await expect(page.getByRole("heading", { name: "Visual Evidence", exact: true })).toBeVisible();
  await expect(page.getByText("visual-evidence-sha")).toBeVisible();
  await expect(page.getByText("Run a linked channel-ablation experiment to add this evidence.")).toBeVisible();

  await page.goto("/inference");
  await expect(page.getByText("4 selected channels applied")).toBeVisible();
  await expect(page.getByText("new-1")).toBeVisible();

  await page.goto("/export");
  await expect(page.getByRole("heading", { name: "Export the connected scientific chain." })).toBeVisible();
  await expect(page.getByText("Evidence package ready")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Evidence package ready")).toBeVisible();
  await expect(page.getByText("model-eye-004").first()).toBeVisible();
});

test("keeps one unavailable dataset isolated and supports mobile navigation", async ({ page }) => {
  await mockApi(page);
  await page.addInitScript((value) => window.localStorage.setItem("evolens.project-context.v2", JSON.stringify(value)), { projectId: project.id, mode: "simple" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/data");
  await expect(page.getByText("The prepared dataset is available and validated.")).toBeVisible();
  await expect(page.getByText("The local dataset artifact is unavailable. Restore or prepare it before running this reference experiment.")).toBeVisible();
  await expect(page.getByText("make dataset-prepare DATASET=unavailable-reference")).toBeVisible();

  await page.getByText("More", { exact: true }).click();
  await page.getByRole("link", { name: "Verification Lab" }).click();
  await expect(page).toHaveURL(/\/verification$/);
  await expect(page.getByRole("heading", { name: "Verification Lab" })).toBeVisible();
  await expect(page.locator(".mobile-nav")).toBeVisible();
});
