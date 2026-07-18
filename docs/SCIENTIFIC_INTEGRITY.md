# Scientific integrity

## Evidence classes

EvoLens labels evidence by origin:

- **source metadata** comes from a named, versioned public dataset manifest;
- **measured result** comes from deterministic engine execution and a run manifest;
- **precomputed real-data result** is a measured result loaded from a persisted artifact,
  with its dataset/run identity visible;
- **GPT-authored hypothesis** is an unmeasured proposal until a validated experiment runs;
- **test fixture** is generated only inside isolated automated tests and is never visible
  product data or scientific evidence.

Missing data or an unavailable artifact produces a not-ready/error state. EvoLens never
fills that state with plausible generated metrics.

## Leakage prevention

The independent unit is a scene, site, specimen, subject, or another defensible source
group—not an arbitrary row. EvoLens persists one group-aware split before candidate
evaluation. Training preprocessing and estimators fit only on training groups. Evolution,
mutation selection, early stopping, objective priorities, and scientist experiment
planning use training and validation evidence only. The test partition is opened once for
final reporting after candidate/configuration freeze.

HYPSO-1 uses complete acquisition scenes as top-level groups; a random pixel split is
prohibited. The OSSL ICRAF–ISRIC lane groups related site/location records so scans or layers
from one source location cannot cross partitions. Every baseline and candidate receives
the identical persisted split. Tests assert empty group intersections and absence of
test-derived selection inputs.

Viewing a test result changes the epistemic state. Any subsequent redesign creates a new
exploratory lineage and requires a new untouched test source for a confirmatory claim.

## Provenance and rights

A showcase cannot exist without source version, official location, file inventory,
checksums, citation, rights decision, adapter/preparation version, filtering/join counts,
grouping semantics, target/classes, units, spectral coordinate status, and derivative
hash. Changed or ambiguous source metadata fails closed.

HYPSO-1 and its adaptations remain under CC BY-NC-SA 4.0 in the registered V1 record. OSSL
combines heterogeneous sources; EvoLens filters its showcase to `ICRAF.ISRIC` records whose
site and scan license fields identify CC BY 4.0 and retains component/source citations. No
blanket OSSL license is asserted.

Exact wavelength calibration is an evidence requirement. When the manifest provides only
band indices or unverified coordinates, the genome, charts, constraints, and exports use
band-index units rather than guessed nanometers.

## Reproducibility

Runs persist dataset/preparation content hashes, split groups/sample hashes, task and
metric definitions, code version, dependency versions, numerical platform, model settings,
optimizer settings, seeds, and canonical genome hashes. Candidate evaluations are cached
by full evaluation context. Dataset preparation, sampling, evolution, perturbations, and
repeated estimators derive randomness from explicit recorded seeds.

Repeated preparation must produce identical content hashes. Repeated evaluation must meet
documented numerical tolerances; exact bit identity is not promised across different BLAS,
CPU, or dependency versions. A run manifest exposes those differences rather than hiding
them.

## Metrics and task differences

Classification and regression do not share a vague universal score. HYPSO-1 selection
uses validation balanced accuracy and also reports macro F1, accuracy, class metrics, and
confusion counts. The OSSL regression lane reports R², RMSE,
MAE, and normalized RMSE with its normalization definition. Robustness, overlap, channel
count, and manufacturability proxies remain separate objectives.

Undefined or unsupported metrics remain null with a reason. Full-spectrum, random,
evenly-spaced, RGB-like (when coordinate coverage permits), user designs, and evolved
candidates use the same task/split. The full spectrum is not assumed to win.

## Claims and limitations

EvoLens optimizes candidate virtual spectral sensors. Sampled Gaussian response functions,
channel overlap, width/separation bounds, and manufacturability penalties are simplified
engineering proxies. Fabrication, detector/filter selection, radiometric calibration,
environmental testing, tolerance analysis, calibration transfer, independent external
validation, and optical-engineering review are required before a physical-instrument or
deployment claim.

A public-data result applies only to the named source version, selected component/scenes,
preparation, task, split, and model. It does not establish performance on the owner's
private research, another geography, a new instrument, future conditions, or a deployed
device. False-color channel composites are analytical visualizations, not literal human
vision.

## GPT boundary

GPT-5.6 receives compact aggregate evidence, proposes a controlled experiment, and may
interpret an immutable measured outcome. It cannot receive raw spectra/targets/coordinates
by default, access test evidence during planning, create or alter metrics, submit arbitrary
code, bypass the experiment allowlist, fetch a dataset, change rights decisions, or deploy
a design.

Every proposal includes uncertainty, control, expected observation, falsification, stop
condition, and cautions. The proposal, schema/allowlist decision, approved execution,
measured result, and interpretation are separate persisted records. The no-key fallback is
labeled **Sample scientist report — live GPT-5.6 disabled** and has no fabricated response
ID.

Algorithm Forge follows the same boundary. A declarative `AlgorithmSpec` can compile only
to bounded trusted internal components. Open-ended material is labeled **Research
implementation draft — Human review and sandbox validation required**, is required to be
non-executable, and has no import/eval/subprocess/training path. Generated source is never
treated as a measured model result.

## Privacy and safety

Raw/prepared public data, private inputs, databases, caches, artifacts, exports, and
secrets are excluded from Git. Local-first storage reduces transfer but does not resolve
ownership, consent, confidentiality, export controls, or reidentification risk. Users must
review their data and outputs before sharing. Upload parsing is data-only; neither files
nor GPT output can trigger arbitrary code or shell execution.

## Reporting checklist

Before publishing a chart, number, screenshot, or design:

- name the dataset ID/version/component and preparation hash;
- identify task, target/classes, units, groups, split seed, and sample/group counts;
- distinguish validation from final held-out metrics;
- include relevant uncertainty/distributions and failure slices;
- disclose candidate constraints and all separately reported objectives;
- state whether a scientist passage is proposal or post-result interpretation;
- include source rights/attribution and prior-work separation;
- use “candidate virtual sensor” and state the physical-validation boundary.
