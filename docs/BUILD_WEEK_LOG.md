# Build Week log

This is the auditable record of work newly performed for EvoLens during OpenAI Build
Week. Times and metrics below are measured in the local Build Week workspace unless
explicitly identified as source metadata.

## 2026-07-18 — Foundation and scientific boundary

- Inspected the starting Git workspace and runtimes: Git 2.50.1, Node 20.17.0, npm
  10.8.2, and Python 3.12.4.
- Established the monorepo, dependency metadata, private-data exclusions, scientific
  invariants, architecture boundary, prior-work disclosure, and scientific-integrity
  policy.
- Applied the binding correction that prohibits generated product/demo evidence. Removed
  the in-progress hard-coded winner and synthetic product state before they became a
  committed product path. Numeric arrays remain permitted only as isolated unit-test
  fixtures.
- Consulted current official OpenAI model and structured-output documentation. The
  integration uses the explicit `gpt-5.6-sol` model ID by default and remains configurable
  with `OPENAI_MODEL`.

## 2026-07-18 — Real dataset lanes

- Registered HYPSO-1 Sea–Land–Cloud, DataverseNO V1, DOI
  `10.18710/ZR0MVS`, licensed CC BY-NC-SA 4.0. Selected five labeled L1A scenes and
  retained capture IDs as atomic groups. Prepared 8,400 samples × 112 calibrated bands;
  the official calibration package supplies verified nanometer coordinates.
- Registered OSSL v1.2 and selected only the `ICRAF.ISRIC` VisNIR source component whose
  component metadata identifies CC BY 4.0. Joined the measured organic-carbon target,
  retained source-site groups, and prepared 1,979 samples × 1,076 bands across 670 groups.
  The whole OSSL aggregation is not assigned one blanket license.
- Raw third-party files remain under ignored `data/raw/`; only compact reproducible
  derivatives, preprocessing manifests, and measured showcase artifacts are tracked.
- Embedded source URLs, citations, licenses, source hashes, wavelength status, preparation
  versions, grouping semantics, and target definitions in the derivatives. A final export
  audit caught missing embedded source/citation fields; both adapters and all affected
  artifacts were regenerated before handoff.
- Final derivative SHA-256 values:
  - HYPSO-1: `349ddd7c676f2176686e6182d338df648fde256f0fed4aa4e73ad21408ff0a94`
  - OSSL ICRAF–ISRIC: `a816e9e2d2c1e43f54f4a4ff855716893b6e95d3001a0c62ac019622567a4699`

## 2026-07-18 — Deterministic scientific engine

- Implemented validated CSV/NPZ ingestion, explicit regression/classification task
  contracts, Gaussian channel integration, physically bounded genomes, deterministic
  NSGA-II-style search, lineage, cache contexts, and quick/balanced/thorough deployment
  profiles.
- Implemented metadata-prescribed, group, group-stratified, scene-held-out, spatial-block,
  and visibly warned random fallback splits. Regression group stratification uses fixed
  target quantile strata only for split construction; it never uses features, predictions,
  candidates, or test outcomes. Group membership is validated as disjoint.
- Kept candidate fitting and selection on train/validation only. The held-out test split
  is opened once, after selection is frozen, for final reporting.
- Added identical-split full-spectrum, evenly spaced, and repeated-random baselines;
  noise/seed/drift/width/dropout robustness; channel ablation; task-aware spatial outputs;
  and an inspectable 11-file `.evolens.zip` export without unsafe model pickles.
- All output is described as a candidate virtual sensor. Fabrication, calibration,
  certification, optical review, and physical validation remain out of scope.

## 2026-07-18 — Measured real-data showcases

- Built the HYPSO-1 showcase with population 16 × 6 generations in 24.22 seconds. The
  metadata-prescribed split contains 4,800 train, 1,800 validation, and 1,800 test pixels
  with scenes isolated. The selected four-channel candidate measured validation balanced
  accuracy 0.9344 and held-out test balanced accuracy 0.7639. The gap is retained rather
  than hidden.
- Built the OSSL ICRAF–ISRIC showcase with population 16 × 6 generations in 42.31 seconds.
  The group-stratified split contains 1,190 train, 393 validation, and 396 test samples
  with all 670 sites atomic. The selected four-channel candidate measured validation
  R² 0.5957 and held-out test R² 0.2820. The lower held-out result is reported as measured.
- Timed a separate default live HYPSO-1 mini evolution: population 8 × 3 generations,
  32 evaluated candidates, 8.98 seconds wall time on the local CPU, validation balanced
  accuracy 0.9194, and held-out test balanced accuracy 0.7800. Progress and results came
  from the engine, not a browser timer.

## 2026-07-18 — API, scientist, uploads, and export

- Implemented a FastAPI/SQLModel laboratory with SQLite persistence for datasets, projects,
  runs, generation events, proposals, audit events, and exports. Added background execution,
  cancellation, SSE progress, demo initialization, robustness, and download endpoints.
- Implemented safe local CSV/NPZ uploads up to 100 MB. Loader fields, inferred task, source
  path, hash, and grouping contract are persisted; a live run resolves the exact uploaded
  file. Groups use group-stratified isolation when supplied, otherwise the result records a
  random-split warning.
- Implemented the GPT-5.6 scientist with Responses API structured outputs, compact evidence
  below 64 KB, schema validation, parameter/compute allowlists, explicit human approval,
  and deterministic executors for channel ablation and target-range analysis.
- Raw spectra, target rows, coordinates, identifiers, and held-out observations are excluded
  from GPT evidence. Private uploads require a separate explicit UI/API consent before even
  compact aggregate evidence is eligible. Request audit records store an evidence hash and
  byte count, not a duplicate evidence payload.
- With no API key, the interface uses the exact label **Sample scientist report — live
  GPT-5.6 disabled**. Offline proposals remain model-interface samples; measured follow-up
  values are still computed by deterministic code. Live and offline interpretations appear
  only after a measured executor result exists.
- Verified a generated 11-file export contains run ID, code version, complete dataset source,
  citation, license, derivative hash, group-aware split, task, metrics, limitations, and the
  candidate/physical-validation claims boundary.

## 2026-07-18 — Product laboratory and QA

- Built a responsive Next.js laboratory with six connected stages: dataset launch, streamed
  evolution arena, candidate inspection, spatial/false-color evidence, scientist workflow,
  and export. Public stories, visible metrics, maps, candidates, and progress all normalize
  API records rather than hard-coded product values.
- Added the private upload panel and explicit GPT-summary consent control. Desktop browser QA
  covered the complete HYPSO artifact, all six generations, 96 evaluated candidates, spatial
  comparisons, candidate details, offline proposal approval/execution, and post-experiment
  interpretation. A 390 × 844 mobile pass showed no horizontal overflow and a usable mobile
  navigation grid.
- Fixed the reload watcher to exclude `.venv`, enabled the local Browser origin, and added
  explicit engine `PYTHONPATH` wiring to Make/dev commands after the current Anaconda-backed
  virtual environment failed to honor pip's editable `.pth` entry for direct scripts.

### Final verification

- `make test` — 22 passed; one upstream Starlette/httpx deprecation warning.
- `make check` — Ruff lint and formatting, strict mypy, ESLint, TypeScript, and Next.js
  production build passed; all seven application/static routes built.
- `npm --prefix apps/web run test:e2e` — Chromium critical flow passed.
- `git diff --check` — passed.
- `docker compose config --quiet` — passed. An image build was not run because the local
  Docker daemon was stopped; `docker info` reported that it could not connect to the user
  socket. This is an environment limitation, not a claimed successful container build.

## Material decisions

- HYPSO-1 is the primary judge story because its independent scenes and supplied labels make
  group isolation and spatial evidence immediately legible. OSSL provides a genuinely
  different regression lane and exposes dataset-shift limits honestly.
- Validation performance, robustness, overlap, and manufacturability are separate search
  objectives. The held-out test score never participates in ranking.
- Public licenses are dataset-specific. EvoLens source code is MIT; that does not relicense
  HYPSO-1, OSSL components, user uploads, OpenAI services, or future physical designs.
