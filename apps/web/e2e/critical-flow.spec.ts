import { expect, test } from "@playwright/test";

const measuredArtifact = {
  dataset: {
    id: "hypso1",
    name: "HYPSO-1 public evaluation subset",
    task_type: "classification",
    samples: 320,
    bands: 120,
    groups: 8,
    wavelength_min: 400,
    wavelength_max: 800,
    target: "sea_land_cloud",
    provenance: "Pinned HYPSO-1 public manifest",
  },
  run: {
    id: "test-run-public-artifact",
    artifact_label: "Real public · reproducible test fixture",
    generations: [
      { generation: 0, evaluated: 12, best_score: 0.61, metric_name: "Balanced accuracy", robustness: 0.58, pareto_size: 3, event: "Measured generation 0" },
      { generation: 1, evaluated: 24, best_score: 0.72, metric_name: "Balanced accuracy", robustness: 0.68, pareto_size: 4, event: "Measured generation 1" },
    ],
  },
  candidates: [{
    id: "ORBITAL-TEST-01",
    rank: 1,
    genome_hash: "test-fixture-hash",
    channels: [
      { id: "C1", center_nm: 448, fwhm_nm: 24 },
      { id: "C2", center_nm: 537, fwhm_nm: 30 },
      { id: "C3", center_nm: 668, fwhm_nm: 32 },
      { id: "C4", center_nm: 742, fwhm_nm: 38 },
    ],
    validation_metrics: { balanced_accuracy: 0.72, f1_macro: 0.70, robustness: 0.68 },
    overlap: 0.04,
    manufacturing_penalty: 0.06,
  }],
  baselines: [{ name: "Full spectrum", balanced_accuracy: 0.74, detail: "Identical group split" }],
  spatial: {},
  artifact_label: "Real public · reproducible test fixture",
};

test("opens a public gallery artifact and inspects the measured candidate", async ({ page }) => {
  await page.route("http://127.0.0.1:8000/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/health") return route.fulfill({ json: { status: "ok" } });
    if (path === "/demo/initialize") return route.fulfill({ json: measuredArtifact });
    return route.fulfill({ status: 404, json: { detail: "Not mocked" } });
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "AI that evolves new eyes." })).toBeVisible();
  await expect(page.getByText("One spectrum does not fit every task.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Orbital Eye", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Soil Eye", exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Variable K" }).click();
  await expect(page.getByLabel("Minimum K")).toBeVisible();
  await page.getByRole("button", { name: "Run Winning Demo" }).click();

  await expect(page).toHaveURL(/\/arena$/);
  await expect(page.getByRole("heading", { name: "Watch candidate eyes compete." })).toBeVisible();
  await expect(page.getByText("ORBITAL-TEST-01").first()).toBeVisible();

  await page.getByRole("link", { name: /Inspect winner/ }).click();
  await expect(page).toHaveURL(/\/candidate$/);
  await expect(page.getByText("test-fixture-hash").first()).toBeVisible();
  await expect(page.getByText("Balanced accuracy", { exact: true })).toBeVisible();
});
