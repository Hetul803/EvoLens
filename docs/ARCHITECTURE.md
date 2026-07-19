# Architecture

## Current project-centered evidence architecture

The active product is rooted in a durable project aggregate, not the earlier in-memory
reference-run provider. Immutable records connect dataset/import, preprocessing, split,
sensor design, compact transform checksum, selected-eye model, full-spectrum reference,
verification, inference, and export. Arena, Candidate, and Visual Evidence rehydrate from
project-linked endpoints. The legacy provider remains only for compatibility with recorded
public-reference routes and is not the authority for completed project evidence.

```mermaid
flowchart LR
  Q["Scientific question"] --> D["Dataset + mapping + provenance"]
  D --> S["Immutable sensor design"]
  S --> T["Exact response transform + checksum"]
  T --> M["Selected-eye model"]
  D --> R["Full-spectrum reference"]
  M --> V["Verification + deterministic status"]
  R --> V
  M --> I["Compatibility-gated inference"]
  V --> E["Linked export"]
  I --> E
```

See [Project state model](PROJECT_STATE_MODEL.md) and
[Sensor-to-model linkage](SENSOR_MODEL_LINKAGE.md) for identifiers and fail-closed checks.

## Design goals

EvoLens is a local-first scientific monorepo with four hard boundaries:

1. third-party data enters only through versioned, checksummed manifests;
2. the Python engine is the sole authority for splits, transforms, metrics, selection,
   perturbations, and exports;
3. the API persists state and streams real engine progress rather than simulating it;
4. GPT output is an unmeasured proposal until an allowlisted deterministic experiment
   produces a result.

The prototype is CPU-first and intentionally avoids a queue service, distributed compute,
authentication subsystem, and Kubernetes. Interfaces leave room for a faster estimator or
edge compiler later without moving scientific logic into the web client.

## Repository layout

```text
EvoLens/
├── apps/
│   ├── api/                         FastAPI, persistence, run orchestration, SSE
│   └── web/                         Next.js scientific laboratory
├── packages/evolens_engine/         independent scientific Python package
├── datasets/
│   ├── manifests/                   source/version/rights/checksum contracts
│   └── CITATION.cff                 dataset-adapter citation metadata
├── data/
│   ├── raw/                         immutable downloads; ignored by Git
│   ├── processed/                   deterministic derivatives; ignored by Git
│   ├── cache/                       rebuildable evaluation cache; ignored by Git
│   └── private/                     user-controlled private data; ignored by Git
├── data/showcases/                  reviewed public-reference derivatives + provenance
├── artifacts/                       run outputs; large local state ignored
├── scripts/                         dataset and developer entry points
├── tests/                           engine and API verification
├── docker/                          container build definitions
└── docs/                            scientific and operational records
```

## Component model

```mermaid
flowchart TB
    subgraph Sources["External sources"]
        H["HYPSO-1 DataverseNO"]
        O["OSSL official distribution"]
        U["User-owned NPZ / CSV"]
        AI["OpenAI Responses API"]
    end

    subgraph LocalData["Local data boundary"]
        R["Registry manifests"]
        RAW["Immutable raw files"]
        PREP["Prepared task dataset"]
        ART["Run + reference-result artifacts"]
        DB["SQLite metadata"]
    end

    subgraph Engine["evolens_engine"]
        V["Validation + grouped split"]
        S["Sensor simulation"]
        E["Evolution + estimator evaluation"]
        B["Baselines + robustness"]
        X["Export builder"]
    end

    subgraph Product["Application"]
        API["FastAPI orchestration + SSE"]
        WEB["Next.js laboratory"]
        SCI["Scientist schema + allowlist"]
    end

    H --> R
    O --> R
    R --> RAW
    U --> PREP
    RAW --> PREP
    PREP --> V --> S --> E --> B --> X
    E --> API
    B --> API
    API <--> DB
    API --> ART
    WEB <--> API
    B --> SCI
    SCI <--> AI
    SCI --> API
```

Arrows into the OpenAI API carry compact aggregate evidence, never raw spectra, labels,
sample identifiers, or coordinates by default.

## Public-data lifecycle

Each JSON manifest is a reviewable supply-chain contract containing:

- stable EvoLens ID and adapter version;
- official source and persistent identifier;
- citation and license terms;
- individual source files, expected sizes, and publisher-provided checksums;
- task type, target or class mapping, grouping semantics, and split strategy;
- spectral coordinate type (`verified_sensor_calibration`, `exact_per_band`, or
  `band_index_only`);
- preparation version and public-reference eligibility.

`scripts/datasets.py` implements four explicit operations:

```text
list -> fetch -> prepare -> reference
```

`fetch` refuses mismatched expected metadata and computes local hashes. It never runs as a
side effect of installation, tests, application startup, or container builds. `prepare`
reads immutable raw inputs and writes a derivative plus a provenance manifest. Reviewed,
compact real-data derivatives may be published under `data/showcases/` only with their
source license/attribution; ordinary prepared/user data remains ignored. `reference`
evaluates only the prepared derivative and stores a complete run manifest. Generated
arrays may be used inside isolated numerical unit tests, but cannot cross this lifecycle
as product data.

Raw, prepared, and cached data are Git-ignored. Redistribution is a separate legal and
scientific decision; see `DATA_RIGHTS_AND_ATTRIBUTION.md`.

## Task abstraction

The common dataset contract contains `X`, spectral coordinates, `y`, groups, sample IDs,
and typed provenance. A task descriptor determines:

- estimator interface (`predict_proba`/class prediction or numeric prediction);
- primary and secondary metrics;
- stratification and minimum class/target requirements;
- error slices and visualization type;
- the objective direction used by non-dominated sorting.

The first public classification lane holds out complete HYPSO-1 captures and predicts
sea, land, or cloud per sampled pixel. The first regression lane filters OSSL v1.2 to the
`ICRAF.ISRIC` component and predicts its declared soil organic-carbon field, keeping
related layers/site records together. Both lanes use the same virtual-sensor genome and
optimization machinery.

## Engine boundary

The engine has no FastAPI, browser, database, or OpenAI dependency in its public scientific
interface. It owns:

- validation and deterministic grouped train/validation/test splits;
- canonical, versioned candidate genomes and stable hashes;
- normalized Gaussian spectral integration;
- constraint validation and repair;
- seeded NSGA-II-inspired selection, crossover, mutation, and elitism;
- train-only preprocessing and model fitting;
- context-aware evaluation caching;
- baseline, robustness, ablation, and final held-out evaluation;
- progress/cancellation callbacks and reproducibility manifests.

Every cache key includes the prepared dataset identity, split identity, task and metric
definition, estimator configuration, perturbation context, and genome hash. A genome hash
alone is insufficient because the same channels can produce different measurements on a
different wavelength grid or split.

## API and persistence

FastAPI translates validated request models into engine calls. CPU work runs in a bounded
background executor suitable for a single-user prototype. Progress events are persisted
before they are streamed with Server-Sent Events, so refreshes do not erase the audit
trail. Cancellation is cooperative: the run receives a flag and stops at a defined
evaluation boundary.

SQLite stores project/run metadata, configuration, generation summaries, genomes,
candidate evaluations, Pareto snapshots, robustness experiments, scientist proposals,
exports, and audit events. Large arrays and downloadable packages remain files referenced
by content hash rather than database blobs.

The lifecycle is monotonic:

```mermaid
stateDiagram-v2
    [*] --> created
    created --> queued
    queued --> running
    running --> completed
    running --> cancelling
    cancelling --> cancelled
    created --> failed
    queued --> failed
    running --> failed
    completed --> [*]
    cancelled --> [*]
    failed --> [*]
```

Test metrics become eligible only after validation selection is frozen. A failed run never
silently becomes a precomputed public reference.

## Scientist control plane

The scientist receives a compact evidence object containing run configuration, aggregate
validation metrics, Pareto summaries, robustness, ablation, failure slices, uncertainty,
and sample counts. Structured output must match a typed proposal schema.

The proposal schema recognizes only:

- `wavelength_window_search`;
- `bandwidth_sweep`;
- `channel_count_comparison`;
- `noise_stress_test`;
- `channel_ablation`;
- `reseed_validation`;
- `local_refinement`;
- `baseline_comparison`;
- `class_failure_analysis`;
- `group_holdout_validation`;
- `spatial_holdout_validation`;
- `target_range_analysis`;
- `cross_dataset_transfer_probe`.

It rejects unknown types, arbitrary keys, code or shell content, wavelengths outside the
verified grid, and compute beyond configured budgets. Recognition does not imply executable
support: the current prototype registers deterministic executors for `channel_ablation`
and `target_range_analysis`; other recognized types are rejected with an explicit
no-executor reason. Approval creates a deterministic experiment record. The proposal,
validation decision, execution ID, measured result, returned model, and response ID are
persisted separately.

## Deployment profiles

The supported prototype profiles are:

- **local development:** two processes launched by `make dev`, local SQLite and files;
- **local containers:** `docker compose up --build`, bind-mounted or named persistent
  state, no data download during image construction;
- **single-host deployment:** API and web behind TLS, restricted CORS, durable volume,
  upload/body limits, and one trusted administrative user boundary.

The current design is not a public multi-tenant SaaS boundary. Authentication, per-tenant
encryption keys, quotas, malware scanning, distributed locking, and object-storage policy
would be required before that claim.

## Failure and security model

- A checksum mismatch, unknown license, missing group key, unverified target, or unverified
  wavelength calibration blocks public-reference preparation.
- Filenames are sanitized and accepted formats are parsed as data, never executed.
- Dataset adapters cannot run commands received from metadata or GPT output.
- The browser receives no API key, raw third-party file path, or database credential.
- CORS defaults to local web origins; deployment must enumerate exact HTTPS origins.
- Secrets, raw/prepared data, databases, caches, and export bundles remain outside Git.
