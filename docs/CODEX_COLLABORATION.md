# Codex collaboration

## Thread as build evidence

EvoLens was developed in the project owner's primary Codex task so its prompts, tool calls,
decisions, diffs, test output, and corrections form an auditable Build Week record. Codex
was used as an engineering collaborator; the owner supplied the mission, prior-work
disclosure, scientific invariants, and final authority over claims and release actions.

This document describes concrete work visible in the task. Exact dated commands, results,
and commit hashes belong in `BUILD_WEEK_LOG.md`; neither document substitutes for Git
history or test logs.

## Concrete examples

### Environment and scaffold

Codex inspected the initially sparse repository and local runtimes before editing. The
recorded environment included Git 2.50.1, Node 20.17.0, npm 10.8.2, and Python 3.12.4.
It established the `apps/api`, `apps/web`, and independent `packages/evolens_engine`
boundaries; root Python metadata; scientific policy documents; developer commands; CI;
and local/container launch paths.

The decision to keep engine code independent of FastAPI and Next.js was deliberate: it
makes leakage/caching/reproducibility behavior testable without a browser or database and
prevents the UI from becoming a source of scientific metrics.

### Scientific engine implementation

Codex implemented the engine as explicit modules rather than hiding the core search behind
one optimization library. Work was divided around typed datasets/tasks, group-isolated
splits, versioned channel genomes, normalized Gaussian response simulation, constraints,
metrics/evaluation, evolutionary operations, robustness, and exports.

The task abstraction was widened from regression-only assumptions so classification and
regression use one sensor/search core while retaining different targets, estimators,
metrics, and error views. Cache context includes dataset/preparation/split/task/model
identity rather than relying only on a genome hash.

### Real-data correction and registry

An early uncommitted direction contained a generated demonstration and browser-side
hard-coded metrics. A technical audit found that those values were not backed by an engine
artifact. The owner issued a binding real-public-data-only correction. Codex did not
defend or cosmetically relabel the earlier state; it redirected the product around named
public sources and made generated arrays test-only.

Concrete replacement work included:

- registering HYPSO-1 DataverseNO V1 with selected file IDs, sizes, checksums, scene
  grouping, calibration status, citation, and CC BY-NC-SA 4.0 conditions;
- registering OSSL v1.2 with a filter to `ICRAF.ISRIC`, organic-carbon target, site/location
  grouping, and component-level CC BY evidence rather than a blanket OSSL license;
- separating fetch, deterministic preparation, and showcase creation;
- gating nanometer labels on exact or verified wavelength metadata;
- adding explicit rights, attribution, data catalog, and edge-roadmap documentation.

During the documentation pass, Codex inspected the downloaded OSSL source headers and
verified that all selected `ICRAF.ISRIC` site and scan rows reported CC-BY with source DOI
`10.34725/DVN/MFHA9C`. It also checked target availability for
`oc_usda.c729_w.pct`. That evidence informed the rights filter; it was not inferred from a
generic OSSL landing-page statement.

### API and scientist boundary

The build brief required persistence, lifecycle endpoints, real progress, cancellation,
candidate/robustness retrieval, experiment approval, and export. Codex designed the API as
an orchestration/persistence layer over the engine rather than a second evaluation
implementation.

For the scientist, Codex used a typed proposal schema and a separate allowlist validator.
The architecture persists the proposal, validation decision, execution ID, measured
result, returned model, and response ID as distinct evidence. The offline path is required
to say **Sample scientist report — live GPT-5.6 disabled** and cannot claim an API call.

### Debugging and scientific review

The thread used inspection and focused commands before broad checks. Examples include:

- repository-wide searches for hard-coded metrics, generated demo language, placeholder
  behavior, secret-like values, and unsupported physical-device claims;
- source-table/header inspection to resolve OSSL target, grouping, and rights assumptions;
- split-overlap assertions and deterministic-repeat tests designed before accepting
  candidate metrics;
- frontend checks for controls that changed only client state instead of requesting or
  loading backend evidence;
- build/test failures treated as evidence to fix or disclose, never rewritten as success.

The baseline technical audit truthfully recorded that initial test collection found no
tests and that frontend commands could not run before dependencies/pages existed. Later
results must be appended to the Build Week log rather than altering that historical
baseline.

### Frontend refinement

Codex used the product story—not an admin-template checklist—to structure the web work:
Dataset Gallery/Launch Laboratory, Evolution Arena, Candidate Eye, task-specific error
experience, scientist experiment loop, and export. The real-data correction required
removing the built-in synthetic winner, simulated generation arrays, and regression-only
types. Classification views use confusion/class maps; tabular regression uses residuals
rather than a fabricated spatial image.

The user interface is constrained to render backend/artifact records, show missing/not-ready
states honestly, and label a precomputed result with its real dataset/run manifest.

## Delegation and integration

The primary Codex task used bounded parallel agents for disjoint scientific-engine,
frontend, and documentation/deployment scopes. All agents shared the workspace, so scopes
explicitly excluded overlapping files and the primary agent retained integration,
verification, log, and commit responsibility. Subagent output was not treated as complete
until the primary task inspected and tested the combined repository.

## Decisions Codex could not make silently

Codex did not invent or supply:

- an OpenAI credential, live response ID, deployment URL, or successful external action;
- a private-data result or attribution right;
- a dataset license where authoritative/component metadata was ambiguous;
- a test metric before deterministic execution;
- authorization to redistribute noncommercial or private data;
- evidence that a physical sensor was fabricated, calibrated, or certified.

The owner remains responsible for providing secrets, confirming the intended legal use,
choosing deployment accounts, approving release claims, and running `/feedback` in the
same primary task.

## How to audit the collaboration

1. Read `AGENTS.md` for invariants and expected commands.
2. Compare `PRIOR_WORK.md` with the Build Week log.
3. Inspect Git history and each phase diff; ensure generated/raw data is absent.
4. Re-run `make test` and `make check`.
5. Reproduce a named dataset preparation/showcase from its manifest.
6. Trace a UI metric to an API/artifact record and source/run manifest.
7. Review the primary Codex task, including the real-data course correction and failure
   output, rather than only the final summary.

## Complete-laboratory continuation in the same primary task

The broad product completion was performed in the same primary EvoLens Codex task and
workspace. Codex first ran the inherited tests/checks and a real browser walkthrough,
then preserved the measured two-showcase path while adding generalized import, modeling,
channel discovery, verification, inference, GPT onboarding, Forge, persistence, UI, local
operations, tests, and documentation.

The task record includes several useful corrections rather than a frictionless success
narrative: verification initially reconstructed the default seed instead of the training
seed; canonical imports initially wrote wavelength metadata under ignored array keys;
classification label maps initially hit a numeric-only spatial-target validator; and
automatic-comparison tests initially assumed a flatter result schema. Each discrepancy was
exposed by executable tests and corrected before handoff.

Codex consulted current official GPT-5.6 guidance before finalizing model, Responses API,
reasoning-effort, and structured-output choices. It did not invent price constants. It
also diagnosed intermittent macOS cloud-backed read timeouts, preserved the original venv
and stale duplicate files in ignored recovery directories, and created a clean external
runtime rather than deleting uncertain user state.

No autonomous publication, private-data upload, key creation, or physical-sensor claim was
performed. The only intended user-supplied secret is the OpenAI API key in ignored `.env`.

## Project-coherence remediation

The primary task subsequently traced a critical defect: saved channel designs were not
immutably referenced by model records, so downstream verification and inference could use
the full source spectrum. Codex added linkage/parity tests before accepting the remediation,
then implemented versioned project aggregates, exact sensor transforms and checksums,
selected-eye/full-spectrum separation, linked verification/inference/export, deterministic
result status, K recommendation, durable recovery jobs, project rehydration, and project
management.

The same task restored the tracked HYPSO derivative, preserved its unfavorable held-out
comparison, and labeled the result Fragile rather than altering metrics. It then added the
contextual Scientist and Dataset Scout only after the scientific chain tests were green.
Official OpenAI model guidance, DataCite API documentation, and NASA CMR API documentation
were consulted for the corresponding integrations. No raw private data, external account
write, or `/feedback` action was performed.
