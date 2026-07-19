# Product guide

EvoLens is a local scientific workspace for designing a compact spectral sensor for a
specific supervised task. It connects data/provenance, validation-safe channel search,
selected-eye modeling, a separate full-spectrum reference, verification, visual evidence,
compatible inference, and export in one durable project.

## Product map

| Stage | Question | Durable output |
| --- | --- | --- |
| Home | What does EvoLens do, and where should I begin? | Project or reference entry point |
| Projects | What scientific question and evidence chain am I managing? | Project aggregate |
| Data Lab | Are data, target, wavelengths, groups, rights, and geometry defensible? | Dataset/import version |
| Design Lab | Which compact virtual responses work on grouped validation? | Sensor-design version |
| Arena / Candidate | How was this design selected, and what are its trade-offs? | Persisted run/candidate evidence |
| Model Lab | How does this exact eye compare with all eligible source bands? | Selected-eye model + reference model |
| Verification Lab | Does the frozen result survive integrity and robustness checks? | Verification report/status |
| Visual Evidence | Where and how do the two models agree or fail? | Checksummed evidence view |
| Inference Lab | Is new input spectrally compatible with the trained transform? | Prediction version |
| GPT-5.6 Scientist | What does the stored evidence mean, and what controlled test is next? | Separate proposal/explanation |
| Export | Can the complete linked chain be reproduced and reviewed? | `.evolens.zip` evidence version |
| Settings | Where is local data, and what security/GPT boundary is active? | Project mode + reported runtime state |

## Recommended first run

1. Create a project with a target, ground-truth method, sensing geometry, deployment
   environment, and grouping unit.
2. Attach a ready public reference dataset or inspect and explicitly map private data.
3. In Simple mode, state the hardware maximum, K strategy, priority, compute, variability,
   spatial permission, acceptable error, grouping, and filter preference.
4. Review the translated technical plan and discover/select a sensor design.
5. Train a model on that exact virtual sensor and compare it to a separate full-spectrum
   reference on the same split.
6. Run verification and inspect the deterministic status and Visual Evidence.
7. Apply the selected-eye model only to compatible new spectra.
8. Export the immutable chain and its limitations.

Verification or model weakness should create a new iteration, not overwrite the old one.

## Understanding result language

- Validation evidence chooses channels, K, model family, and hyperparameters.
- The held-out test is opened only after the relevant choice is frozen.
- “Model trained on selected virtual sensor” means the saved response transform was applied
  and its checksum matches the design. “Full-spectrum reference model” means no sensor
  design was applied.
- Strong evidence, Promising, Uncertain, Fragile, Failed verification, and Not evaluated come
  from deterministic policy—not GPT.
- A precomputed public reference is measured and reproducible from pinned inputs, but it is
  not a live run in the current session.
- A candidate virtual sensor is not fabricated, calibrated, environmentally validated, or
  deployment-ready hardware.

## Simple, Expert, and GPT

Simple mode translates meaningful scientific/deployment choices into an inspectable full
configuration. Expert mode retains direct method, model, preprocessing, budget, seed,
mapping, Pareto, lineage, and Experiment Builder controls. Both use the same split isolation,
test sealing, and provenance checks.

GPT-5.6 receives bounded project context and can explain pages, settings, channels,
generalization gaps, result status, K recommendations, dataset fit, collection needs, and
verification failures. Its proposals are stored separately, validated against an allowlist,
and never become measured results by wording alone. Without a key the UI clearly labels an
offline sample.

## Privacy and rights

Private files, database, models, predictions, and exports remain in the configured local
workspace. Raw private spectra are not sent to GPT by default. Dataset license,
redistribution, and commercial-use status remain separate from scientific compatibility.
Review [Local data and security](LOCAL_DATA_AND_SECURITY.md), [Dataset Scout](DATASET_SCOUT.md),
and [Scientific workflow](SCIENTIFIC_WORKFLOW.md) before publishing a result.
