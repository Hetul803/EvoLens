# Methodology

## Scientific question

For a named spectral dataset and supervised task, EvoLens searches for a small set of
Gaussian response channels that preserves predictive information while remaining robust
and avoiding excessive spectral overlap. The software studies a **candidate virtual
sensor**. It does not establish that the response functions can be fabricated, calibrated,
or deployed as specified.

The procedure separates three kinds of statement:

1. **Source fact:** copied from a versioned dataset manifest and authoritative source.
2. **Measured result:** produced by deterministic EvoLens code and tied to a run manifest.
3. **Model-authored hypothesis:** proposed by GPT-5.6 and labeled unmeasured until an
   allowlisted experiment runs.

## Dataset eligibility and provenance

A public showcase is eligible only when its manifest defines the source version, file
list, expected checksums, rights, citation, task, target/classes, grouping key, spectral
coordinate status, and preparation version. An adapter must:

1. download only after an explicit user command;
2. verify expected publisher metadata and compute local content hashes;
3. keep raw files immutable;
4. record every filtering, join, sampling, and conversion parameter;
5. preserve source identifiers and rights fields in the derivative manifest;
6. fail closed on changed files, ambiguous targets, insufficient groups, or unsupported
   spectral coordinates.

Generated numeric arrays are allowed only in isolated unit tests for mathematical
properties. They are never a product dataset, public demo, benchmark, or evidence source.

## Public showcase lanes

### HYPSO-1 classification

The source is the HYPSO-1 Sea-Land-Cloud Labeled Dataset, DataverseNO V1,
[`doi:10.18710/ZR0MVS`](https://doi.org/10.18710/ZR0MVS). The EvoLens manifest selects five
named labeled captures rather than representing the selection as the full archive.

- Task: per-pixel sea/land/cloud classification.
- Group: capture identifier; no capture appears in multiple top-level splits.
- Input: L1A scene data converted with the version-pinned official calibration path.
- Coordinates: nanometers only when the calibration metadata is verified and persisted.
- Preparation: exclude invalid/saturated/unlabeled samples according to explicit rules;
  select pixels deterministically within training scenes to bound CPU and memory use.
- Evaluation: scene-held-out; spatial blocks may organize samples **within** a training
  capture but never weaken scene isolation.

The selected five-scene subset makes geographic/temporal generalization uncertain. The
showcase therefore reports per-scene and per-class behavior and does not claim universal
Earth-observation performance.

### OSSL ICRAF–ISRIC regression

The source tables are OSSL v1.2. EvoLens filters to records with
`dataset.code_ascii_txt == "ICRAF.ISRIC"`; it does not treat the heterogeneous OSSL
compilation as one uniformly licensed dataset.

- Task: predict soil organic carbon in weight percent.
- Target: `oc_usda.c729_w.pct`, including units in the task manifest.
- Input: complete VisNIR reflectance coordinates from the official wide spectral table.
- Group: source location/site identity so related layers and scans remain together.
- Rights: selected site and scan rows report CC BY 4.0 and source DOI
  `10.34725/DVN/MFHA9C`; source and OSSL citations are retained.
- Preparation: inner-join by source layer identity; explicitly exclude missing targets,
  nonfinite/incomplete spectra, duplicate unresolved scans, and records outside the
  rights-filtered source component.

The selected ICRAF–ISRIC component is a narrow real-data evidence lane, not a claim about all
OSSL regions, instruments, or soil properties.

## Validation

Before splitting, the prepared dataset is rejected unless it has:

- a two-dimensional, finite numeric feature matrix;
- a one-dimensional coordinate array matching feature width;
- strictly increasing, unique spectral coordinates;
- task-valid targets (multiple classes or nonzero numeric variance);
- one group value per sample and enough independent groups for all partitions;
- no missing or infinite feature/target values;
- a supported size and dtype;
- provenance matching a known preparation manifest.

NPZ and CSV uploads use the same numeric checks, but an upload is not called a verified
public showcase unless it also passes the public provenance contract.

## Group-aware split protocol

The split is created once from a persisted seed before any candidate is evaluated. All
candidates and baselines use identical sample IDs.

```text
training groups     fit preprocessing and estimator parameters
validation groups   evolution, mutation selection, objective ranking, model choice
test groups         one final report after all selection decisions are frozen
```

For HYPSO-1, groups are complete acquisition scenes and a fixed scene allocation is
recorded because only five showcase scenes are selected. For OSSL, groups are source
site/location identities. The splitter asserts that group intersections are empty and
persists lists or hashes of group/sample IDs. Classification allocations also check class
support without moving individual pixels across scene boundaries.

No test metric, label-derived test summary, error slice, scientist evidence, or test-based
stopping condition is available during evolution. Re-running an optimizer after seeing a
test result creates a new exploratory lineage; it cannot reuse the earlier test as an
untouched final estimate.

## Candidate virtual sensor

A versioned genome contains ordered channels and global task/model settings. Channel
`j` has center `mu_j`, Gaussian width `sigma_j` or FWHM, and optional exposure `e_j`.
FWHM is converted using:

```text
sigma = FWHM / (2 * sqrt(2 * ln(2)))
```

At source coordinate `lambda_i`, the unnormalized response is:

```text
r_ji = exp(-0.5 * ((lambda_i - mu_j) / sigma_j)^2)
```

Weights are normalized on the actual, possibly nonuniform coordinate grid. A virtual
measurement is the numerical weighted integral of a source spectrum, multiplied by the
exposure when enabled. Canonical center ordering makes equivalent channel sets hash to
the same genome.

Constraints may bound wavelength/index range, FWHM, channel separation, pairwise overlap,
channel count, exposure budget, and forbidden regions. A value is labeled in nanometers
only when the manifest supports exact or verified wavelength calibration; otherwise all
constraints and displays remain in band-index units.

## Multi-objective evolution

The NSGA-II-inspired loop uses seeded initialization, optional user candidates, tournament
selection, crossover, center/width/exposure mutations, constraint repair, non-dominated
sorting, crowding-distance selection, and elitism. Every pseudorandom source derives from
the run seed. The evaluation cache is keyed by dataset, split, task, estimator, perturbation
context, and canonical genome.

Objectives remain separately visible. Depending on task, they include:

- maximize validation balanced accuracy (current classification profile) or validation R²
  (regression);
- maximize deterministic noise robustness;
- minimize channel count in variable-K mode;
- minimize spectral overlap;
- minimize a documented manufacturability proxy.

There is no hidden scalar “AI score.” The user selects a Pareto candidate using only
validation objectives and explicit priorities.

## Estimation and preprocessing

Each evaluation builds a fresh pipeline whose preprocessing fits on training data only.
CPU-friendly transparent and nonlinear estimator families are supported. Estimator seeds,
thread counts, software versions, and preprocessing choices are recorded. The same family
and preprocessing policy are used for candidate and baseline comparisons unless the run
manifest explicitly declares a controlled difference.

Classification reports balanced accuracy as its primary selection metric plus macro F1,
accuracy, per-class precision/recall/F1, confusion counts, and a probability metric when
the estimator supports calibrated probabilities. Regression reports R² plus RMSE, MAE,
and normalized RMSE with the normalization denominator defined in the manifest.

Undefined values—such as R² on an insufficient slice—remain null with an explanation;
they are never replaced by a favorable number.

## Baselines

On the identical persisted split and task, EvoLens evaluates:

- the full source spectrum;
- an RGB-like virtual sensor only when verified coordinates cover its documented ranges;
- evenly spaced K channels;
- repeated seeded random K-channel sensors, shown as a distribution;
- optional user-supplied fixed designs;
- selected evolved Pareto candidates.

The full spectrum is a reference, not an assumed upper bound. All reported rankings are
measured.

## Robustness and ablation

Selected candidates undergo deterministic perturbations:

- additive measurement noise across declared levels;
- coordinate-center calibration drift;
- channel-width perturbation;
- random channel dropout and per-channel ablation;
- multiple estimator/training seeds;
- optional reduced-bit quantization.

Reports include original and perturbed metrics, absolute and relative degradation, seeds,
and distributions or confidence intervals where meaningful. Spatial HYPSO-1 ablations
regenerate the classification/error view from recorded predictions. OSSL ablations
regenerate residual and target-slice summaries. A UI toggle loads or requests an actual
backend evaluation; it cannot algebraically invent a result in the browser.

## Finalization and export

After a candidate is selected on validation data, configuration and candidate hashes are
frozen. The test partition is evaluated once for the final record. The 20-file export keeps
validation and held-out test metrics separate and includes task, sensor, dataset,
provenance, preprocessing, split, baselines, robustness, lineage, response curves, measured
local deployment evidence, examples, model card, and limitations. Serialized estimators
are measured for size but are not exported or loaded from untrusted uploads.

Reproducibility requires the exact dataset source files, preparation version, code
version, dependencies, seed, and numerical platform. Small floating-point variation may
occur across BLAS/platform versions; the run records versions and tests document accepted
tolerances.

## GPT-5.6 scientist method

The model receives only compact aggregate validation evidence and returns a typed
hypothesis, evidence references, uncertainty, experiment/control, expected observation,
falsification condition, stop condition, cautions, and human explanation. Parameters must
pass the experiment allowlist and compute/wavelength bounds before approval. Deterministic
code executes the experiment and appends a measured result. Any later interpretation
references that immutable result.

The model cannot access held-out test summaries during planning, modify metrics, select a
test winner, submit code, or bypass dataset rights. Offline sample text is UI demonstration
content only and is labeled as such.
