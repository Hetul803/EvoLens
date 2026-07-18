# Technical audit

Audit date: 2026-07-18  
Audited baseline: commit `d22147f` plus explicitly identified uncommitted parallel-agent work  
Branch/worktrees: `main` only; one worktree at the repository root

## Executive finding

The repository was a Phase 0 foundation, not yet a functioning prototype. One commit established dependency metadata, scientific policy, and initial documentation. Parallel work visible during the audit had begun dataset validation/splitting, frontend types, and developer tooling, but none of it constituted an end-to-end application. The original synthetic-first direction was present in work-in-progress files and is superseded by the real-public-data requirement.

No metric, optimization run, user flow, API lifecycle, export, or GPT proposal could be truthfully called complete at this baseline.

## Repository state inspected

- Git history contained one commit: `d22147f chore: establish EvoLens scientific monorepo`.
- No additional branches or worktrees existed.
- Committed files were limited to root policy/configuration, three initial scientific documents, Python package markers, and API package markers.
- Uncommitted agent work contained a README/Makefile/license/dev script, an incomplete frontend configuration/type layer, and early `datasets.py` / `splits.py` engine modules.
- There was no `apps/api/main.py`, persistence implementation, run orchestration, or endpoint test.
- There was no rendered Next.js page, stylesheet, or browser test at audit time.
- There was no checked-in real dataset manifest, preprocessing manifest, real-data derivative, or engine-generated showcase artifact.

## Verification actually run at the audit boundary

| Check | Result | Meaning |
|---|---|---|
| `python3 -m pytest --collect-only` | No tests collected | No backend verification existed yet. |
| `npm run lint` in `apps/web` | Failed: `eslint: command not found` | Dependencies were not installed and the frontend was not yet checkable. |
| `npm run typecheck` in `apps/web` | Failed: `tsc: command not found` | Dependencies were not installed. |
| `npm run build` in `apps/web` | Failed: `next: command not found` | Dependencies were not installed; no application page existed yet. |

These failures are baseline audit evidence, not final project results. Later phases must install dependencies and replace this table with final check outcomes in `BUILD_WEEK_LOG.md`.

## Scientific engine audit

- `datasets.py` performed useful typed shape/finite/wavelength validation and supported NPZ/CSV parsing.
- `splits.py` began a deterministic group split and overlap assertion.
- A synthetic generator and synthetic metadata flags existed in the work-in-progress engine. They were not committed and are prohibited from product/demo use by the corrected brief.
- There was no candidate genome, Gaussian measurement transform, constraint repair, optimizer, non-dominated sorting, estimator evaluation, cache, baselines, robustness laboratory, classification metrics, deployment profile, or export implementation at the audit boundary.
- Therefore the engine did not yet perform an optimization and did not merely return optimization demo values either; that layer was absent.

## API and persistence audit

Only package marker files existed. All required lifecycle, upload, persistence, SSE, candidate, robustness, scientist, experiment, export, and reset functionality was incomplete.

## Frontend audit

- Product identity and TypeScript shapes had begun.
- `lib/demo-data.ts` contained hard-coded synthetic dataset details, hard-coded candidate metrics, and a prerecorded scientist narrative. These values were not backed by an engine artifact and could not remain visible.
- The dataset type explicitly allowed a `synthetic` kind.
- No chart consumed backend output because no pages or charts existed yet.
- No controls could be considered working; there was no rendered control surface.

## Documentation truth audit

The initial README written in parallel described a synthetic demonstration and spoke about planned capabilities as though the product path existed. Existing scientific-integrity and prior-work documents also named a synthetic demonstration. These statements required correction to real-data language and feature-status accuracy.

The prior-work disclosure itself was sound: it separated the owner's unpublished hyperspectral research and historical four-channel experiment from Build Week work and did not include private data.

## Search for unfinished or fabricated behavior

A repository-wide search for `TODO`, `FIXME`, `placeholder`, `mock`, `synthetic`, `fake`, hard-coding patterns, timers, and random frontend values found no TODO/FIXME markers, but found numerous synthetic-demo references and hard-coded metrics in `apps/web/lib/demo-data.ts`. No fake progress timer existed at this point. Absence of TODO markers did not imply completeness.

## Structural corrections made with this audit

- Replaced repository guidance that treated a synthetic demo as acceptable.
- Added raw, processed, and cache data directories to Git exclusions.
- Established that test-only generated arrays are never product data.
- Established wavelength-display gating: unverified coordinates must remain band indices.
- Redirected active subagents to task-generic classification/regression and real Dataset Gallery work before their code was integrated.

## Preserve versus replace decision

Preserve typed validation, group isolation, monorepo boundaries, scientific-policy documents, and frontend product identity. Remove or refactor synthetic product state, unsupported README claims, and regression-only assumptions. Add the real registry, task abstraction, engine, API, public-data preprocessors, traceable artifacts, and connected UI incrementally rather than restarting the repository.

## 2026-07-18 completion audit — primary workspace continuation

The second audit began at commit `4663152` in the same primary workspace. The inherited
six-stage showcase was functioning and its measured HYPSO/OSSL artifacts, isolation,
ablation, offline scientist label, and 20-file export were verified in the browser. The
requested broader product lifecycle was absent: no persistent project dashboard, broad
scientific importer, general Model/Verification/Inference Lab, independent channel-method
catalog, declarative Forge, or background local launcher existed.

Two unexpected untracked duplicate files were found: `apps/web/app/vision/page 2.tsx` and
`docs/BUILD_WEEK_LOG 2.md`. Byte/diff inspection showed they were stale, smaller copies of
newer canonical files. They were preserved recoverably under ignored
`.evolens/recovered-audit/duplicate-files/` and removed from application/document routing.
No user-authored canonical file was overwritten.

### Implemented completion scope

- Safe two-stage inspection/mapping for CSV/TSV, NPZ/NPY, ENVI, HDF5, NetCDF, MATLAB,
  TIFF/GeoTIFF, and zipped Zarr; cube label maps and automatic spatial-block groups are
  validated and canonicalized without pickle.
- Classification/regression baselines, linear/kernel/tree/boosting models, calibrated
  classification, PyTorch MLP/1D/2D/3D CNNs, deterministic training safeguards, dataset
  recommendations, validation-only automatic family selection, and internal bundles.
- Independent greedy, filter, embedded, importance, RFE, random, Bayesian-surrogate, and
  differentiable Gaussian channel routes in addition to the inherited NSGA-II engine.
- Post-selection leakage/duplicate/shuffle/seed/bootstrap/robustness/calibration report and
  compatibility-gated inference with explicit interpolation approval, no extrapolation,
  uncertainty fields, OOD indicators, spatial maps, and CSV export.
- Persistent project/import/model/channel/verification/inference/GPT-usage records and a
  ten-stage Next.js workflow with route state persisted in local storage.
- GPT-5.6 status/connection/onboarding paths with explicit model ID, Responses API,
  structured outputs, call/token guards, no frontend key exposure, and no invented price.
- Declarative trusted AlgorithmSpec compilation/execution and a structurally non-executable
  research-draft path.
- `make start`, `make status`, and `make stop` with logs, health waits, PID records, port
  collision refusal, and one ignored `.env` secret field.

### Honest remaining boundaries

- The post-selection verification endpoint currently accepts internally generated
  classical bundles; neural-specific verification is not silently approximated.
- Saved 2D/3D neural inference does not yet reconstruct patches and is rejected explicitly;
  spatial neural training and classical/spectral cube inference are supported.
- The broad project lifecycle reuses the established evolutionary export for complete
  evidence packages; a unified project-wide bundle spanning every new experiment table is
  a future consolidation.
- Compute is synchronous per laboratory request. Budgets bound work, but a general queued
  scheduler/cancellation UI for every new model/channel endpoint remains future hardening.
- Verification thresholds are prototype report-card heuristics, not domain acceptance
  standards. Physical readiness is always Not evaluated.

### Environment discrepancy and recovery

The original repository `.venv` and several cloud-backed workspace files intermittently
timed out on read despite ordinary metadata. The original environment was moved intact to
ignored `.evolens/venv-backup-20260718`; a fresh environment was installed under
`~/.cache/evolens/venv` and `.venv` now points to it. PyTorch was constrained below 2.10
after the initially resolved 2.13 wheel was not usable in this host environment. No source,
data, database, or user change was discarded. API startup was also changed to reuse
persisted immutable showcase checksums instead of re-streaming them on every launch.
