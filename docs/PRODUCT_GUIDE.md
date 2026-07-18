# Product guide

EvoLens is a local scientific workspace for exploring candidate virtual spectral sensors.
It joins data inspection, group-aware modeling, compact channel discovery, verification,
inference, and a constrained GPT-5.6 scientist in one persistent project lifecycle.

## Product map

| Stage | Purpose | Output |
| --- | --- | --- |
| Home | Choose a blank project, measured showcase, or guided onboarding | Selected path |
| Projects | Persist objective, task, data, mode, and experiment references | Local project record |
| Data Lab | Inspect files, approve mapping, validate scientific arrays | Canonical safe NPZ |
| Design Lab | Search for compact candidate virtual channels | Validation-selected channel proposal |
| Model Lab | Compare baselines, classical models, and neural models | Saved internal model bundle |
| Verification Lab | Challenge the fixed model after selection | Report card and diagnostics |
| Inference Lab | Check spectral compatibility and predict new inputs | Auditable prediction CSV |
| GPT-5.6 Scientist | Propose onboarding or a controlled follow-up | Model-authored proposal |
| Export | Package the established evolutionary run evidence | Reviewable `.evolens.zip` |
| Settings | Choose Simple/Expert mode and inspect GPT budgets | Local browser/runtime settings |

Simple mode emphasizes safe defaults. Expert mode exposes preprocessing, file mapping,
trial budgets, declarative architecture blocks, and detailed manifests. The scientific
engine and its safeguards are identical in both modes.

## Recommended first run

1. Run `make start`, then open <http://127.0.0.1:3000>.
2. Choose **Create a project** and state a concrete supervised objective.
3. Attach a public showcase or import paired spectra/ground truth in Data Lab.
4. Run automatic comparison in Model Lab with a modest trial budget.
5. Run Verification Lab before using Inference Lab.
6. Treat a compact design as a candidate virtual sensor, never a fabricated device.

The legacy winning-demo route remains available. It is useful for seeing the measured
HYPSO and OSSL artifacts, NSGA-II arena, candidate response curves, spatial evidence,
controlled scientist experiment, and 20-file evolutionary export.

## Result language

- A visible metric is computed by deterministic code or labeled as a precomputed measured
  public showcase.
- A GPT passage is a proposal or interpretation, never a measurement.
- A verification status summarizes named diagnostics; **Not evaluated** is not a pass.
- An OOD flag is a practical indicator, not a guarantee.
- A design is a candidate virtual sensor until optical, calibration, tolerance, bench,
  and field evidence exists.

## Local privacy

Uploads, model bundles, prediction files, databases, logs, exports, and `.env` remain in
ignored local paths. Raw private spectra are not sent to GPT. The established scientist
path requires separate consent before compact aggregate evidence from a private upload is
eligible. Review local artifacts before sharing a workspace.

See [Scientific workflow](SCIENTIFIC_WORKFLOW.md), [Local runbook](LOCAL_RUNBOOK.md), and
[Scientific integrity](SCIENTIFIC_INTEGRITY.md) for operational and reporting rules.
