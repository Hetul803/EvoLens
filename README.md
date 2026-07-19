# EvoLens

> **Design a compact spectral sensor for your task.**
> Use real spectra and ground truth to discover candidate channels, compare models,
> challenge the result, and export reproducible evidence.

EvoLens is a scientific prototype for R&D teams exploring whether a hyperspectral
instrument can be approximated by a smaller task-specific sensing design. It evolves
Gaussian spectral-response channels, evaluates them with reproducible machine-learning
experiments, stress-tests selected designs, and exports an auditable evidence package.

The complete local prototype also provides persistent projects, multi-format table/cube
ingestion, a broad classical and PyTorch model registry, ten independent channel-discovery
routes, post-selection verification, compatibility-gated inference, guided GPT-5.6
onboarding, and an Expert-only Experiment Builder. Two measured public reference
experiments remain available without being replaced by generated product data.

EvoLens does **not** manufacture or certify optical hardware. Its output is a candidate
virtual sensor that still requires optical engineering, fabrication, calibration, and
physical validation.

## Real evidence, two reference tasks

The public references use named scientific datasets—never generated product data or
untraceable hard-coded metrics:

- **HYPSO-1 sea/land/cloud classification.** A scene-grouped hyperspectral satellite
  task demonstrating compact channels for a deployment-relevant preprocessing step.
- **Open Soil Spectral Library (OSSL) ICRAF–ISRIC regression.** A site-grouped VisNIR
  task demonstrating compact channels for predicting soil organic carbon.

Raw third-party data is not committed. Dataset manifests identify the source, version,
license, expected checksums, task, grouping key, and wavelength status. Downloads are
explicit and user-initiated; prepared reference data and every visible metric must remain
traceable to the source manifest and run manifest. Dataset details and current readiness
are maintained in [Dataset catalog](docs/DATASET_CATALOG.md).

## Why EvoLens

Hyperspectral systems collect many narrow spectral bands. That rich signal is valuable
for scientific discovery, but a focused operational task may not need every band.
EvoLens asks:

> What compact set of physically plausible spectral channels retains the information
> needed for this prediction task, on data not used to select the design?

The intended users are scientists and engineers with a supervised spectral task and a
meaningful grouping unit such as acquisition scene, site, specimen, or subject. EvoLens
keeps those groups isolated across train, validation, and held-out test partitions.

## System boundary

```mermaid
flowchart LR
    A["Verified public source"] --> B["Checksummed local download"]
    B --> C["Deterministic preparation + provenance"]
    C --> D["Group-aware train / validation / test"]
    D --> E["Deterministic evolution engine"]
    E --> F["Pareto candidate virtual sensors"]
    F --> G["Baselines + robustness + ablation"]
    G --> H["Measured public reference artifact"]
    G --> I["Compact evidence package"]
    I --> J["GPT-5.6 hypothesis"]
    J --> K["Schema + allowlist validation"]
    K --> L["Deterministic experiment"]
    L --> M["Measured result"]
    F --> N["Auditable export"]
```

The independent Python engine owns transforms, splitting, fitting, metrics, evolution,
perturbations, and exports. FastAPI persists runs and streams computation progress. The
Next.js laboratory presents backend records; it never manufactures metrics.

### Deterministic versus GPT-5.6-powered

| Deterministic EvoLens code | GPT-5.6 scientist |
| --- | --- |
| Verifies manifests and validates prepared datasets | Reads compact aggregate evidence |
| Creates group-isolated splits and fits preprocessing on train only | Proposes a typed hypothesis and controlled experiment |
| Simulates channels and selects the validation Pareto set | States uncertainty, cautions, and falsification criteria |
| Computes baselines, robustness, ablation, and final metrics | Interprets results after deterministic execution |
| Validates recognized experiments and executes only registered deterministic types | Cannot supply metrics, code, file paths, or shell commands |

The scientist uses the official OpenAI Responses API with a structured schema.
`OPENAI_MODEL` controls the model identifier; the repository default is the officially
verified explicit ID `gpt-5.6-sol`. An audit
record stores the actual returned model and response ID. Without `OPENAI_API_KEY`, the
interface may show a prerecorded proposal only when it is labeled **Sample scientist
report — live GPT-5.6 disabled**. A proposal is never presented as a measured result.

## Quick start

Requirements: Python 3.11+, Node.js 20.19+ (or current Node 22 LTS), npm, Git, and a
Unix-like shell. The engine is CPU-first and does not require CUDA.

```bash
git clone <repository-url> evolens
cd evolens
make start
```

Open [http://localhost:3000](http://localhost:3000). The API runs at
[http://localhost:8000](http://localhost:8000), with interactive documentation at
[http://localhost:8000/docs](http://localhost:8000/docs).

`make start` installs missing dependencies, verifies the tracked reference artifacts,
builds the frontend, launches persistent local services, and waits for health. Use
`make status` and `make stop` to inspect or stop only the recorded EvoLens processes.
`make dev` remains the foreground hot-reload path.

The application can start without third-party data, but a public reference experiment cannot.
Inspect and prepare an approved real-data lane explicitly:

```bash
make dataset-list
make dataset-fetch DATASET=hypso1-sea-land-cloud
make dataset-prepare DATASET=hypso1-sea-land-cloud
make reference-build DATASET=hypso1-sea-land-cloud
make dev
```

Use `DATASET=ossl-icraf-isric-visnir` for the regression lane. Fetches may be large and are never implicit in
`make install`, `make dev`, tests, CI, or a container build. See
[Data rights and attribution](docs/DATA_RIGHTS_AND_ATTRIBUTION.md) before downloading or
redistributing either dataset.

To enable the live scientist:

```bash
cp .env.example .env
# Add OPENAI_API_KEY to .env; never commit this file.
make dev
```

Docker provides the same local-only service boundary but does not fetch data:

```bash
docker compose up --build
```

See [Deployment](docs/DEPLOYMENT.md) for volumes, reverse proxies, and production
hardening.

## Supported input contract

The internal engine accepts task-typed prepared data:

- `X`: finite numeric matrix shaped `samples × bands`;
- `wavelengths`: strictly increasing, unique coordinates for the bands;
- `y`: a numeric regression target or encoded classification labels;
- `groups`: required for public references and strongly recommended for uploads;
- provenance: dataset ID/version, source hashes, preparation version, target definition,
  units or class mapping, grouping semantics, and wavelength calibration status.

Data Lab safely inspects CSV/TSV, NPZ/NPY, paired ENVI, HDF5, NetCDF, MATLAB, TIFF/GeoTIFF,
and zipped Zarr inputs before mapping. Matrices and cubes require explicit axis mapping;
targets, groups, sample IDs, and wavelength coordinates are selected rather than inferred
from shape. Approved imports materialize one local, pickle-free canonical NPZ.

NPZ inputs use those field names directly. CSV wavelength columns follow
`wl_<nanometers>` only when the source provides verified wavelengths. If calibration is
not verified, the UI and exports use band indices—not invented nanometers. User uploads
must also declare the target and optional group column and pass type, size, shape,
missingness, variance/class-count, and group-sufficiency checks.

The public-data adapters preserve their native provenance. HYPSO-1 source scenes and
labels are prepared into a scene-grouped classification table. OSSL spectra are joined
to a declared laboratory property and grouped so related scans cannot cross partitions.
The exact adapter contract is in [Methodology](docs/METHODOLOGY.md).

Indian Pines is also implemented as a guided local-import adapter. Because authoritative
redistribution rights are unclear, EvoLens does not fetch or bundle it. After the user
places the two expected MATLAB files under `data/raw/indian-pines/`,
`make dataset-prepare DATASET=indian-pines` validates the cube/labels, preserves
background, creates spatial-block groups, and emits an explicitly Grade D band-index design.

## Deployment evidence and export

After final selection, EvoLens measures the fitted estimator and Gaussian integration on
the current host CPU. It records actual serialized model size, batch size, median/p95
latency, an array/model-based memory estimate, and anything it could not measure. The UI
and export state **Local benchmark, not a guarantee for embedded hardware**. No
target-device, energy, detector, filter, ONNX, or quantization compatibility is inferred.

The server-generated `.evolens.zip` contains 20 reviewable files: separate task, dataset,
provenance, preprocessing, split, validation, test, baseline, robustness, deployment,
lineage, sensor, response-curve, model-card, limitation, example, and run records. It
embeds neither source datasets nor executable model pickles.

## Quality and reproducibility commands

```bash
make test          # scientific engine and API tests
make check         # Python lint/type checks plus frontend lint/typecheck/build
make check-python  # Python checks only
make check-web     # frontend checks only
```

CI runs Python and frontend gates without downloading multi-gigabyte datasets. Tests may
construct small numeric fixtures inside isolated test code, but generated arrays are not
product data, demo evidence, or visible results.

To reproduce a public reference result, record the dataset manifest revision and run:

```bash
make dataset-fetch DATASET=<dataset-id>
make dataset-prepare DATASET=<dataset-id>
make reference-build DATASET=<dataset-id>
```

The resulting artifact must contain source hashes, preparation parameters, split seed,
task and metric definitions, optimizer and estimator settings, candidate hashes, code
version, and attribution. A changed source hash is an error, not an automatic update.

## Public reference review path

The recommended review uses a prepared real-data artifact and a small live run:

1. Confirm the Dataset Gallery names the public source, task, license, and provenance.
2. Load a precomputed artifact whose metrics point to a real-data run manifest.
3. Inspect the candidate response curves and Pareto trade-offs.
4. Compare evolved, full-spectrum, evenly spaced, and repeated-random baselines on the
   identical split.
5. Inspect class confusion/scene slices for HYPSO-1 or residual/target slices for OSSL.
6. Disable one channel and show the backend-recorded ablation result.
7. Launch a mini evolution and confirm progress comes from API events.
8. Review the GPT proposal → validation → deterministic execution → measured result
   boundary.
9. Export the candidate and verify provenance, limitations, and attribution.

No reference path silently generates or downloads data. Historical event-testing notes
remain in the repository for provenance; ordinary product use follows the
[Product guide](docs/PRODUCT_GUIDE.md).

## Screenshots

Capture screenshots only from a named real-data artifact, at 1440 × 900 or larger:

- Dataset Gallery with source, task, license, and artifact status visible;
- Evolution Arena with API progress, Pareto front, and response curves;
- Candidate Eye with task-appropriate metrics, baselines, and robustness;
- HYPSO-1 classification map/confusion view or OSSL regression residual view;
- Scientist panel with proposal and measured-result sections visibly separated.

Keep the artifact manifest with submission media so every visible value is traceable.
Do not replace live product charts with static screenshots.

## Privacy, rights, and limitations

- Raw and prepared third-party data, private spectra, generated databases, export bundles,
  secrets, and local environment files are excluded from Git.
- Dataset licenses are separate from this repository's MIT source-code license. HYPSO-1
  is noncommercial and ShareAlike under its current Dataverse license. The OSSL reference
  uses only the `ICRAF.ISRIC` component whose site and scan license fields identify CC BY 4.0;
  no blanket license is asserted for OSSL. Verify current source terms before each
  redistribution.
- OSSL aggregates heterogeneous contributors. Component/source rights metadata must be
  retained and incompatible or ambiguous records must not be silently relicensed.
- Raw spectra, target rows, coordinates, and identifiers are not sent to GPT-5.6 by
  default; only compact aggregate evidence is eligible.
- The held-out test split is inaccessible during evolution and proposal planning and is
  opened only for final reporting after selection is frozen.
- Gaussian responses, overlap, and manufacturability penalties are engineering proxies,
  not fabrication specifications.
- Results establish performance only for the named dataset version, task, split, and
  preparation. They do not prove transfer to a new geography, instrument, or deployment.

Read [Scientific integrity](docs/SCIENTIFIC_INTEGRITY.md),
[Third-party data](docs/THIRD_PARTY_DATA.md), and
[Dependencies](docs/DEPENDENCIES.md) before publishing a result or packaged build.

Complete-product documentation:

- [Product guide](docs/PRODUCT_GUIDE.md) and [Scientific workflow](docs/SCIENTIFIC_WORKFLOW.md)
- [Data import](docs/DATA_IMPORT_GUIDE.md), [Model Lab](docs/MODEL_LAB.md), and [Channel discovery](docs/CHANNEL_DISCOVERY.md)
- [Verification Lab](docs/VERIFICATION_LAB.md) and [Inference Lab](docs/INFERENCE_LAB.md)
- [GPT-5.6 Scientist](docs/GPT56_SCIENTIST.md) and [Algorithm Forge](docs/ALGORITHM_FORGE.md)
- [Project state](docs/PROJECT_STATE_MODEL.md), [sensor/model linkage](docs/SENSOR_MODEL_LINKAGE.md), and [result status](docs/RESULT_STATUS_POLICY.md)
- [Channel-count recommendation](docs/CHANNEL_COUNT_RECOMMENDATION.md), [Visual Evidence](docs/VISUAL_EVIDENCE.md), and [Dataset Scout](docs/DATASET_SCOUT.md)
- [Simple/Expert modes](docs/SIMPLE_AND_EXPERT_MODES.md), [migration](docs/MIGRATION.md), and [local data/security](docs/LOCAL_DATA_AND_SECURITY.md)
- [Local runbook](docs/LOCAL_RUNBOOK.md)

## Build Week scope and prior work

The project owner conducted hyperspectral research before Build Week, including an
earlier compact-channel experiment. No earlier private data, code, metrics, or selected
design is included or presented as new work, and that earlier design is not hard-coded as
an evolved winner. See [Prior work](docs/PRIOR_WORK.md).

The Build Week contribution is the EvoLens platform: task-typed public-data adapters,
group-aware evaluation, candidate sensor genomes, multi-objective optimization,
validation laboratory, API and persistence, constrained GPT scientist workflow, product
interface, traceable real-data showcases, exports, tests, and deployment foundation.

This repository was developed in the owner's primary Codex thread. Concrete examples,
decisions, commands, and corrections are documented in
[Codex collaboration](docs/CODEX_COLLABORATION.md) and
[Build Week log](docs/BUILD_WEEK_LOG.md).

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Methodology](docs/METHODOLOGY.md)
- [Dataset catalog](docs/DATASET_CATALOG.md)
- [Data rights and attribution](docs/DATA_RIGHTS_AND_ATTRIBUTION.md)
- [Third-party data](docs/THIRD_PARTY_DATA.md)
- [Scientific integrity](docs/SCIENTIFIC_INTEGRITY.md)
- [Edge and IoT roadmap](docs/EDGE_AND_IOT_ROADMAP.md)
- [Prior work](docs/PRIOR_WORK.md)
- [Judge testing](docs/JUDGE_TESTING.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Demo script notes](docs/DEMO_SCRIPT_NOTES.md)
- [Codex collaboration](docs/CODEX_COLLABORATION.md)

## License

EvoLens source code is released under the [MIT License](LICENSE). That license does not
grant rights to third-party datasets, private research data, OpenAI services, patents, or
physical sensor designs.
