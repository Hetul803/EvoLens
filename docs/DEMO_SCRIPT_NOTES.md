# Demo script notes

## Demo principle

Every visible dataset, curve, metric, image, and ablation must resolve to a named
real-public-data run manifest. Do not use generated product data, a browser-only timer, or
hard-coded performance numbers. If no real artifact is ready, show the honest Dataset
Gallery/setup state rather than a substitute result.

## Recommended lane

Use the OSSL ICRAF–ISRIC VisNIR lane for a portable submission artifact because the selected
source component's site and scan license fields identify CC BY 4.0. Use HYPSO-1 when the classification
map and on-board/edge story are important and the noncommercial, attribution, and
ShareAlike conditions have been reviewed for the exact demonstration context.

Do not describe either result as performance on “all OSSL” or “all HYPSO-1.” The run uses
the manifest's filtered component or selected scenes.

## Preflight (before recording or judging)

From a fresh environment:

```bash
make install
make dataset-list
make dataset-fetch DATASET=ossl-icraf-isric-visnir
make dataset-prepare DATASET=ossl-icraf-isric-visnir
make showcase-build DATASET=ossl-icraf-isric-visnir
make check
make dev
```

For HYPSO-1, replace the ID with `hypso1-sea-land-cloud`. Fetch and showcase construction
are preparation steps, not part of the three-minute presentation. Record their exact
commands and outcomes in `BUILD_WEEK_LOG.md`.

Before the take:

- confirm the app and API health endpoints load;
- confirm the Dataset Gallery shows source/version, task, rights, grouping, and
  showcase-ready state;
- open the artifact's source and run manifests and verify their hashes/status;
- confirm every displayed metric equals its backend artifact value;
- complete one mini evolution and one ablation with the intended seed;
- test scientist fallback with no key and live mode only if a real key is available;
- create and inspect one export;
- close private files, terminals containing environment values, and unrelated tabs.

## Three-minute story

### 0:00–0:20 — The reference instrument

Open the Dataset Gallery.

Suggested narration:

> “This is a named public spectral reference, not generated demo data. EvoLens records its
> source, version, file hashes, task, license, and independent grouping unit before a run
> can become showcase evidence.”

For HYPSO-1, identify sea/land/cloud classification and complete-scene holdout. For OSSL,
identify ICRAF–ISRIC VisNIR organic-carbon regression and site/location grouping.

### 0:20–0:40 — Ask for a compact eye

Choose fixed K=4 and point out the allowed coordinate/FWHM limits. Say “candidate virtual
sensor,” not camera, manufactured sensor, or flight-ready payload. If the artifact is
precomputed, keep its **precomputed real-data run** label and manifest link visible.

### 0:40–1:00 — Evolution Arena

Launch the seeded mini evolution or replay persisted engine events from the prepared run.
Show generation count, evaluated candidates, validation objective, robustness, Pareto
front, and leading response curves.

Suggested narration:

> “Selection sees training and validation groups only. The held-out scenes or sites are
> inaccessible until a design is frozen.”

Never claim a target runtime unless it was measured on the current machine and recorded.

### 1:00–1:25 — Candidate Eye and baselines

Open a Pareto candidate. Show centers/FWHMs, overlap, validation metrics, and the test
section's finalization state. Compare full spectrum, evenly spaced K, repeated random K,
and evolved channels on one split. Use task-appropriate language:

- HYPSO-1: balanced accuracy, macro F1, per-class recall, confusion matrix;
- OSSL: R², RMSE, MAE, normalized RMSE, residual/target slices.

Do not call full spectrum an upper bound or choose a candidate from test results.

### 1:25–1:45 — See through the eye

For HYPSO-1, show a source preview/radiance rendering, predicted class map, supplied class
labels, and error map. Explain that any three-channel composite is false color unless its
mapping says otherwise. For OSSL, show measured versus predicted values and residual
slices; do not invent a spatial map for tabular soil samples.

### 1:45–2:05 — Ablation and robustness

Disable one channel and load the persisted backend ablation. Show original, perturbed,
absolute degradation, and the changed error/confusion or residual view.

Suggested narration:

> “This delta is another measured evaluation on the same isolated validation groups, not
> a visual estimate in the browser.”

### 2:05–2:35 — GPT-5.6 scientist

Show the compact evidence manifest, hypothesis, uncertainty, control, falsification, and
stop condition. Approve one allowlisted low-cost experiment. Keep these stages visible:

1. GPT-5.6 proposal;
2. EvoLens validation decision;
3. deterministic execution;
4. measured result;
5. grounded interpretation.

Point to the returned model/response ID in live mode. With no key, say the exact label
**Sample scientist report — live GPT-5.6 disabled** and do not imply a call occurred.

### 2:35–3:00 — Export and claim boundary

Export the candidate package and open its run/source manifests, limitations, response
curves, and attribution. Close with:

> “EvoLens has produced an auditable candidate virtual sensor on this exact public-data
> task. Physical design review, fabrication, calibration, and deployment validation are
> the next engineering stages.”

## Recovery plan

- **No network:** use a locally prepared, already verified artifact; explain that fetches
  are explicit. Do not bypass hashes or generate replacement data.
- **No OpenAI key:** use the labeled offline proposal state; the engine remains functional.
- **Live run is slow:** open the precomputed real-data artifact and its persisted progress
  events, then launch a smaller seeded run only if time permits.
- **Artifact mismatch:** stop and rebuild it. Never narrate stale metrics against a new
  source/preparation hash.
- **HYPSO rights uncertainty:** switch to the locally prepared OSSL ICRAF–ISRIC lane or show
  adapter/setup state; do not redistribute HYPSO content casually.

## Language to avoid

- “EvoLens built/manufactured a camera.”
- “The AI discovered the measured performance.”
- “This proves the design works in the real world.”
- “The dataset is ours” or “EvoLens labeled these scenes.”
- “All OSSL data has one license.”
- “Nanometers” when a manifest supplies only band indices.
- “Live GPT-5.6” when the response is prerecorded.
