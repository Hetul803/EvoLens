# EvoLens project description

## Tagline

Design a compact spectral sensor for your task.

## Short description

EvoLens is an AI-guided scientific laboratory that uses real spectra and ground truth to
discover compact candidate spectral channels, train models on those actual response
functions, challenge the result, apply the selected eye to compatible new data, and export
reproducible evidence.

## Full description

Hyperspectral instruments can capture hundreds or thousands of narrow bands, while a
deployable sensing system may have room, power, latency, or cost for only a few. Choosing
those channels by intuition is difficult: useful wavelengths depend on the task, model,
data collection, group structure, calibration, and tolerance to drift.

EvoLens turns compact sensor design into a connected scientific workflow. A user defines a
classification or regression question, imports spectra plus ground truth, and identifies
an independent grouping unit such as scene, site, specimen, or subject. EvoLens creates a
sealed group-aware split; evolves physically plausible Gaussian response channels; trains
models on the selected-eye transform; compares them with full-spectrum, evenly spaced,
RGB-like where valid, and random-channel baselines; and opens held-out evidence only after
the design is frozen. Verification then checks leakage, duplicates, seed stability,
uncertainty, drift, noise, quantization, and channel ablation. Compatible new data can be
processed through the same selected response and exported with provenance and limitations.

## How it works

1. **Data Lab** validates real tabular or image spectral data, targets, coordinates, and
   group semantics.
2. **Design Lab** searches channel centers, FWHMs, exposure, estimator, and channel count
   under a reproducible budget.
3. **Model Lab** keeps the selected-eye model separate from the full-spectrum reference.
4. **Verification Lab** can reject a candidate that looked strong on validation.
5. **Visual Evidence** shows the task-appropriate scene/prediction/error story or
   spectra/prediction/residual story.
6. **Inference Lab** applies the trained eye only when wavelength compatibility passes.
7. **Export** packages exact lineage, metrics, response curves, limitations, and licenses.

The platform is a Next.js interface over FastAPI and SQLModel/SQLite. Its independent
Python engine owns splits, transforms, optimization, models, robustness, inference, and
artifacts. Two named public reference experiments demonstrate the system: HYPSO-1
sea/land/cloud scene classification and OSSL ICRAF–ISRIC soil-carbon site regression.

## GPT-5.6 use

GPT-5.6 is a controlled scientist, not the calculation engine. It receives compact
aggregate project evidence and returns a typed hypothesis, rationale, uncertainty,
allowlisted experiment, control, falsification criterion, and stop condition. Raw spectra,
files, paths, and keys are excluded. EvoLens validates the proposal and requires approval
before deterministic local execution. The measured result is then returned for grounded
interpretation. Without a key, the product remains fully functional and labels the
Scientist offline.

## Codex use

Codex collaborated in the primary repository on architecture, the deterministic engine,
state migration, sensor-to-model linkage, scientific and browser tests, frontend
integration, visual QA, error repair, privacy/history review, deployment security, CI, and
release preparation. It worked against real artifacts and preserved the boundary between
model-authored hypotheses and measured results.

## Scientific integrity

EvoLens never selects on held-out test values, keeps independent groups isolated, fits
preprocessing on training data only, records deterministic seeds, and displays nanometers
only when calibration is verified. Both public candidates are honestly marked **Fragile**:
HYPSO's four-channel candidate falls from 0.9344 validation balanced accuracy to 0.7639 on
held-out scenes, and OSSL's four-channel candidate falls from 0.5957 validation R² to
0.2820 on held-out sites.

## Impact

EvoLens gives domain scientists, ML teams, and optical engineers a shared evidence layer
for deciding whether a compact task-specific sensing concept deserves further investment.
It makes negative and fragile results useful by showing exactly where more data, different
constraints, a revised model, or physical testing is needed.

## Limitations and future work

The output is a candidate virtual sensor, not manufactured or calibrated hardware. Public
datasets may shift from a target application. Target-device latency, power, cross-talk,
drift, and environmental performance require physical benchmarks. The safe hosted version
is read-only; future isolated visitor projects would require durable quotas and tenant
authorization. Dataset Scout, statistically defensible channel-count recommendation, and
hardware-in-the-loop validation are the next major product opportunities.
