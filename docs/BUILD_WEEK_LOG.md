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
- Added a fully executable guided-import Indian Pines adapter. It validates user-supplied
  MATLAB arrays, excludes label-zero background from supervised fitting while retaining it
  in spatial artifacts, creates atomic spatial-block groups, and emits a Grade D band-index
  derivative. Unclear rights prevent automatic download or bundling.
- Replaced ordinary ZIP timestamps in prepared NPZ files with fixed entry ordering and
  timestamps. Two consecutive complete preparation runs produced identical hashes.
- Final derivative SHA-256 values:
  - HYPSO-1: `84a949c2966094312ab34246249947b598ce21d61f17aa0c77236557a58bc2e5`
  - OSSL ICRAF–ISRIC: `3c85b8a38074a902101110fbbc809f8d0dddd91ddced2166e95bef7d9cadeb8a`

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
  and an inspectable 20-file `.evolens.zip` export without unsafe model pickles.
- All output is described as a candidate virtual sensor. Fabrication, calibration,
  certification, optical review, and physical validation remain out of scope.

## 2026-07-18 — Measured real-data showcases

- Built the final HYPSO-1 showcase with population 16 × 6 generations in 24.62 seconds. The
  metadata-prescribed split contains 4,800 train, 1,800 validation, and 1,800 test pixels
  with scenes isolated. The selected four-channel candidate measured validation balanced
  accuracy 0.9344 and held-out test balanced accuracy 0.7639. The gap is retained rather
  than hidden.
- Built the final OSSL ICRAF–ISRIC showcase with population 16 × 6 generations in 41.95 seconds.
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
- Measured deployment profiles from the final fitted estimators on the current host.
  HYPSO-1 measured 9,048,065 serialized bytes, 3.700 ms median and 3.888 ms p95 prediction
  for a batch of 256; Gaussian integration measured 0.331 ms median. OSSL measured 9,126,593
  bytes, 4.531 ms median and 4.757 ms p95 prediction; integration measured 3.595 ms median.
  These are local macOS/arm measurements, not embedded-hardware guarantees. Peak memory and
  quantization remain explicitly unmeasured.
- Verified a generated 20-file export contains run ID, code version, task spec, separate
  validation/test metrics, baselines, complete dataset source/citation/license, derivative
  and raw-source hashes, preprocessing, split, deployment profile, limitations, and the
  candidate/physical-validation claims boundary.
- A final acceptance audit added the HYPSO RGB-like proxy for the four-channel run and
  persisted/displayed validation and held-out per-class precision, recall, F1, support,
  and confusion matrices with the registered sea/land/cloud label mapping.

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
- Repeated browser QA after the final task-comparison and deployment changes. Both measured
  Orbital/Soil response charts loaded from the API, the HYPSO judge action opened its measured
  arena, the export page listed all 20 required files, and the downloaded archive contained
  the same 20 entries plus the measured local deployment profile. Browser error/warning logs
  were empty; the 390 × 844 pass again showed no horizontal overflow.
- Fixed the reload watcher to exclude `.venv`, enabled the local Browser origin, and added
  explicit engine `PYTHONPATH` wiring to Make/dev commands after the current Anaconda-backed
  virtual environment failed to honor pip's editable `.pth` entry for direct scripts.
- During the final browser pass the local NumPy installation was found incomplete after a hot
  reload (`numpy/__init__.py` and `_globals.py` were absent). Reinstalling the pinned-compatible
  NumPy 2.2.6 wheel repaired the environment; the application and full gates were rerun rather
  than accepting the frontend's honest unavailable-data fallback as a pass.

### Final verification

- `make test` — 25 passed; one upstream Starlette/httpx deprecation warning.
- `make check` — Ruff lint and formatting, strict mypy, ESLint, TypeScript, and Next.js
  production build passed; all seven application/static routes built.
- `npm --prefix apps/web run test:e2e` — Chromium critical flow passed.
- `git diff --check` — passed.
- `pip check` — no broken Python requirements after repairing the local NumPy package
  metadata; `npm audit --audit-level=high` — zero known vulnerabilities.
- Tracked-file secret, private/generated-data, and unfinished-marker scans — clean. The
  only tracked private-data path entry is the intentional empty `data/private/.gitkeep`;
  no private spectra, database, `.env`, key, or export archive is tracked.
- `docker compose config --quiet` — passed. An image build was not run because the local
  Docker daemon was stopped; `docker info` reported that it could not connect to the user
  socket. This is an environment limitation, not a claimed successful container build.

## Recorded milestone commits

- `d22147f` — establish scientific monorepo.
- `0c2547d` — audit inherited prototype and enforce the real-data direction.
- `214b432` — task-aware deterministic evolution engine.
- `137c3fd` — verified public dataset registry and real showcase inputs.
- `8c2bcda` — persistent API, uploads, and constrained GPT scientist workflow.
- `5896034` — integrated six-stage scientific laboratory.
- `cbb4c1a` — documentation, developer tooling, and submission audit.
- `414c435` — typed registry, deterministic preparation, Indian Pines adapter, measured
  deployment profiles, and complete scientific exports.
- `1abfb09` — measured two-eye comparison, upload mapping, wavelength honesty, and
  deployment/export product integration.
- `afa07f2` — named per-class classification evidence, confusion matrices, and the
  visible-spectrum RGB-like HYPSO baseline.

## Material decisions

- HYPSO-1 is the primary judge story because its independent scenes and supplied labels make
  group isolation and spatial evidence immediately legible. OSSL provides a genuinely
  different regression lane and exposes dataset-shift limits honestly.
- Validation performance, robustness, overlap, and manufacturability are separate search
  objectives. The held-out test score never participates in ranking.
- Public licenses are dataset-specific. EvoLens source code is MIT; that does not relicense
  HYPSO-1, OSSL components, user uploads, OpenAI services, or future physical designs.

## 2026-07-18 — Complete local laboratory continuation

- Re-audited commit `4663152` and exercised the inherited HYPSO winner through arena,
  candidate, spatial view, deterministic ablation, offline GPT proposal, and export before
  extending it. The measured validation/test gaps remained visible.
- Added safe inspection and explicit mapping for tables, matrices, and cubes across
  CSV/TSV, NumPy, ENVI, HDF5, NetCDF, MATLAB, TIFF/GeoTIFF, and zipped Zarr. Canonical NPZ
  provenance now persists wavelength unit/status rather than being ignored as unknown arrays.
- Added the complete classical/neural registry, validation-only automatic comparison,
  PyTorch deterministic training safeguards, all requested independent channel-discovery
  routes, verification battery, compatibility-gated inference, persistent lifecycle tables,
  GPT onboarding/budgets/connection test, and trusted Algorithm Forge boundary.
- Expanded the UI from six showcase stages to Home, Projects, Data, Design, Model,
  Verification, Inference, Scientist, Export, and Settings while preserving direct access
  to the established NSGA-II/candidate/spatial judge views. Browser route context persists
  locally; scientific records persist through SQLModel.
- Consulted the current official GPT-5.6 model guidance. Preserved explicit `gpt-5.6-sol`,
  Responses API structured outputs, intentional reasoning effort, and server-only secret
  handling. Price estimates remain null unless user-configured current rates exist.
- Recovered from intermittent macOS cloud-backed file reads by preserving the original
  environment under `.evolens/venv-backup-20260718`, creating a clean external venv, and
  linking ignored `.venv` to it. Reused stored hashes for immutable showcase artifacts so
  normal API startup does not re-read them.
- Preserved two stale duplicate untracked files under
  `.evolens/recovered-audit/duplicate-files/` after comparing them with canonical files.
- Added focused executable tests for all documented import containers, table/cube mapping,
  neural tensor shapes, Gaussian constraints, validation/test selection isolation, every
  independent channel method, inference compatibility, verification split reuse, offline
  GPT state, and Forge non-execution. The focused suite passed 18 tests before final gates.
- Added persistent local start/stop/status scripts and the requested product, scientific,
  import, model, channel, verification, inference, GPT, Forge, and local-run documentation.

### Continuation acceptance evidence

- `make test` — 44 passed in 8.57 seconds. The two warnings are an upstream
  Starlette/httpx deprecation and an intentionally difficult small-split sklearn metric
  case; neither is a failed check.
- `make check` — Ruff, formatting, strict mypy, ESLint, TypeScript, and the Next.js
  production build passed. The production build prerendered all 15 pages, including the
  complete Project → Data → Design → Model → Verification → Inference lifecycle.
- Browser acceptance created a persistent HYPSO project, trained a fixed logistic
  regression without selecting on test, recovered the saved experiment after a full route
  reload, and ran the post-selection verification battery. The UI reported no split/index
  overlap, no cross-partition duplicate spectra, held-out bootstrap CI 0.905–0.929, and the
  physical-readiness field remained **Not evaluated**.
- Browser inference used an ignored eight-sample fixture derived from the tracked HYPSO
  artifact. The compatibility gate reported an exact wavelength match, zero grid shift,
  eight predictions with probabilities/entropy, zero practical OOD flags, and a local CSV
  download. The fixture and output remain under ignored `.evolens` runtime state.
- Browser QA also ran mutual-information channel discovery with the held-out test visibly
  sealed, produced the unmistakable **Offline onboarding sample — live GPT-5.6 disabled**
  label, validated a bounded trusted Forge specification, and stored a research draft with
  `executable: false`. Browser error/warning logs were empty.
- A 390 × 844 responsive pass measured `scrollWidth == clientWidth == 390`; the mobile
  home flow had no horizontal overflow. The viewport override was reset after the check.
- The production launcher audit caught a real Next.js standalone mismatch: `next start`
  exited when `output: standalone` was active. `make start` now copies only the freshly
  generated static assets into the standalone bundle, launches its generated server, and
  passes both recorded-PID and HTTP health checks.
- `git diff --check`, `pip check`, shell syntax checks, and `npm audit --audit-level=high`
  passed; npm reported zero vulnerabilities. The secret scan found only the intentional
  `OPENAI_API_KEY` setup placeholder with an empty value, never a real credential. The only
  unfinished-marker match was a historical audit sentence documenting the earlier scan.

### Continuation decisions

- Workflow pointers are stored in project settings as well as browser state. This prevents
  a fast route transition or reload from losing the selected model or verification report,
  while preserving unrelated project settings.
- Local production startup uses the framework-generated standalone server. Foreground
  `make dev` remains the hot-reload path; persistent `make start` remains the judge path.
- The final implementation is split into two intentional commits: scientific engine/API
  and tests first, then the connected product workflow, documentation, and local operations.

## 2026-07-18 — Project-centered scientific evidence chain

- Confirmed the inherited Design → Model disconnection and replaced pointer-only workflow
  state with an aggregate of immutable sensor, model, verification, inference, export,
  proposal, activity, and job records. Historical uncertain links remain
  `legacy_unlinked` and cannot be promoted by proximity.
- Implemented one exact normalized response transform across design, selected-eye training,
  inference, and exported example code. Compact-input checksums, dataset/preprocessing/split
  versions, response curves, code version, and seeds are persisted and checked fail-closed.
  A separately trained full-spectrum reference uses the identical split and no design ID.
- Added project command center/next-action logic and rehydrated Design, Model, Verification,
  Inference, Export, Arena, Candidate, and Visual Evidence from persistent project evidence.
  Added project rename, duplicate, archive, restore, and confirmed soft deletion.
- Added deterministic `evolens-result-status/v1`, validation-only K recommendation, real
  Simple-mode translation, full Expert access, durable jobs/restart recovery, per-dataset
  availability, local settings/security, request IDs, route recovery UI, accessible/mobile
  navigation, and clean public-reference product language.
- Restored the tracked HYPSO derivative and retained its measured Fragile result: 112 source
  bands to four virtual channels, 0.9344 validation balanced accuracy and 0.7639 held-out,
  below every recorded held-out spectral baseline. No metric was changed.
- Consulted current official OpenAI GPT-5.6 model guidance and implemented contextual
  Responses API structured outputs with explicit low reasoning, bounded summaries,
  `store=false`, stable safety identifiers, call guards, separate proposals, deterministic
  validation, and explicit offline state. Raw private spectra are excluded by default.
- Added Dataset Scout with editable structured requirements, the official public DataCite
  REST API and NASA Earthdata CMR API, isolated connector failures, inspectable compatibility,
  hard scientific/legal rejection, distinct discovery/download/redistribution/use states,
  no automatic download/gallery mutation, and a data-collection-plan fallback.
- Canonicalized `reference-build`, `/references/initialize`, and
  `/references/comparison`; old routes/manifest keys remain hidden compatibility aliases.
  A stale ignored cloud duplicate of the old browser test was moved into the existing
  ignored recovery directory.

### Verification before local browser acceptance

- `make test` — 61 passed; three disclosed upstream/difficult-fixture warnings.
- `make check` — Ruff lint/format, strict mypy (35 source files), ESLint, TypeScript, and
  Next.js production build passed; 15 routes generated.
- `npm --prefix apps/web run test:e2e` — three Chromium tests passed: project creation,
  complete selected-eye evidence rehydration through export/refresh, isolated unavailable
  dataset handling, and 390 × 844 mobile navigation.
- `.venv/bin/python -m pip check` — no broken requirements.
- `npm --prefix apps/web audit --audit-level=high` — zero vulnerabilities.
- Shell syntax, tracked local-artifact paths, and secret-pattern checks passed. The tracked
  `.env.example` files and `data/private/.gitkeep` are intentional; no live key or private
  scientific file was found.
- A mypy cache metastore and duplicate cloud-synced `@types`/`.next/dev` entries caused tool
  failures before code diagnostics. Each disposable cache/dependency duplicate was moved to
  `/tmp`, then the corresponding clean gate passed. No user data or scientific artifact was
  deleted.

### Connected local acceptance

- Browser acceptance created and reloaded project
  `25588dc8-c2d7-4aa4-b1a8-c23d9b8c1db7`, then exercised all 15 production routes at
  desktop size and the primary Home, navigation, and Visual Evidence flows at 390 × 844.
  Screenshots are stored in ignored local runtime state under
  `.evolens/audit-screenshots-2026-07-18/`.
- Validation-only matched K search recommended the smallest noninferior candidate at three
  channels. The selected immutable design is `ee7bf579-1e9b-434d-8395-6ca459da499f` and
  produced compact-input checksum
  `adc83207ee47ed80928ca2dbd1bde9fcfa07c03b332476d7f815bf623f90d8b4`.
- The selected-eye model `3ef3e2db-9126-4b68-8d42-5a3cf469431d` and separate full-spectrum
  reference `efeba3d6-71d3-463a-8467-d429507848d6` use the identical persisted split.
  Selected-eye validation/held-out balanced accuracy was 0.8900/0.8239 versus 0.8533
  held-out for the full-spectrum reference.
- Verification report `ef1662cc-6644-408d-835d-f55786f18166` correctly remained
  **Fragile**: the validation-to-test gap was 0.0661 and the worst measured robustness
  degradation was 0.0867 under illumination scaling. Leakage and duplicate checks passed;
  physical readiness remained not evaluated.
- Exact-grid inference `64e29086-480d-4ae1-a953-19fa884fb72a` applied the same three-channel
  transform to 8,400 inputs, recorded three OOD flags and zero grid shift, and produced
  prediction checksum
  `e3977fc5662bd42789c79bddb49f23c5c6fcea5f819baccc7d3ee7b2db88c8f1`.
  Export `06e936fe-93de-4dcd-9af3-0633d31e6328` preserved that immutable chain, excluded
  private spectra, and explicitly stated that physical validation was not performed.
- Dataset Scout was exercised for compact small-boat harmful-algal-bloom sensing with
  commercial-use requirements. An initial metadata-only false positive exposed that the
  curated soil regression task could rank as usable. Task type, minimum target, geometry,
  and ground-truth compatibility are now hard gates; the rerun returned zero usable
  candidates and an explicit data-collection plan instead of proposing channels.
- A cloud-backed local cold-read race was reproduced during route transitions. Shared API
  clients now retry a failed GET once after 150 ms, while mutations are never retried.
  Browser console error/warning logs were empty after the final route and mobile pass.
- Final gates passed: `make test` reported 62 passed with three disclosed upstream or
  difficult-fixture warnings; `make check` passed Ruff, formatting, strict mypy, ESLint,
  TypeScript, and the 15-route production build; Playwright reported three passed; npm
  audit reported zero vulnerabilities; and `pip check` reported no broken requirements.


## 2026-07-21 — Public v0.1.0 release and hosted-reference hardening

- Audited the tracked tree and every reachable commit for credentials, private spectra,
  databases, logs, generated runtime state, personal filesystem paths, email addresses,
  oversized files, unfinished markers, and licensing ambiguity. No OpenAI credential or
  private scientific dataset was found. Historical absolute workstation paths and personal
  Git attribution were removed with a one-time local history rewrite; the pre-rewrite
  repository was retained outside the working tree as a local recovery bundle until release
  verification completed.
- Separated Apache-2.0 software licensing from dataset rights, generated measured results,
  and documentation images. Added explicit HYPSO-1, OSSL, and Indian Pines provenance and
  redistribution guidance; raw third-party datasets remain untracked and preparation remains
  user initiated and checksummed.
- Added `local_full` and fail-closed `hosted_reference` deployment modes. Hosted mode
  exposes immutable public evidence, bounded offline/live Scientist explanations, and safe
  reference exports while blocking uploads, project mutation, arbitrary jobs, API docs,
  untrusted hosts, wildcard origins, oversized requests, and shared canonical writes.
- Added exact Python 3.12.13 and Node.js 22.23.1 runtime pins, deterministic Python and npm
  locks, non-root API/web Docker images, Railway two-service configuration, configurable
  `/data` persistence, migrations, health checks, environment validation, release
  packaging, CI, security/community files, and a complete public README.
- Captured eight approved 1280 × 720 product screenshots from the running application and
  one 1280 × 640 social preview. Scientific plots and metrics come from the stored HYPSO
  measured reference artifact; the fragile status, held-out gap, and missing physical
  validation remain visible.

### Public-release verification

- Backend: 66 tests passed. Ruff lint/format and strict mypy passed for 37 source files.
  The additive migration passed against a clean temporary data directory.
- Frontend: npm clean install, ESLint, TypeScript, and the Next.js production build passed;
  all 15 production routes generated. Playwright passed all three critical Chromium flows.
- Supply chain: `npm audit` reported zero vulnerabilities, `pip-audit` reported no known
  vulnerabilities for the production lock, and `pip check` reported no broken requirements.
  The production lock uses the official CPU build of PyTorch 2.13.0 on Linux.
- Containers: the Python 3.12.13 API image and Node.js 22.23.1 web image built successfully
  as `evolens-api:release` (1.97 GB) and `evolens-web:release` (270 MB). A first web
  image build correctly failed because the central product configuration was absent from
  its build stage; the Dockerfile now copies that source and the rebuild passes.
- Deployment-equivalent smoke: API and web returned HTTP 200 as non-root users; references
  persisted across API restart on the `/data` volume; reference export ZIP integrity
  passed; offline Scientist evidence remained labeled and bounded to two calls per session;
  the third call returned 429. API docs and project mutation returned 403, oversized input
  returned 413, an untrusted host returned 400, the configured origin received CORS access,
  and an unconfigured origin did not.
- The held-out test split remains excluded from channel-count recommendation and candidate
  selection. GPT receives bounded evidence and authors interpretation only; deterministic
  code continues to select channels and calculate every visible metric. Candidate virtual
  sensors remain explicitly unvalidated as physical hardware.
