# Scientific workflow

## 1. Define the estimand

State the target, ground-truth method, sensing geometry, intended operating conditions,
and grouping unit. Classification, regression, and pixel classification require different
metrics and error analyses. If paired ground truth is unavailable, EvoLens can help write
a data plan but cannot establish predictive evidence.

## 2. Inspect before mapping

Data Lab separates safe inspection from user-approved interpretation. File shape alone
does not prove which axis is spectral or that a coordinate is a calibrated wavelength.
Map samples/bands or rows/columns/bands explicitly, select the target and groups, and use
band indices whenever physical coordinates are not supported.

## 3. Freeze isolated partitions

Scenes, sites, subjects, specimens, batches, or spatial blocks remain atomic. Training
preprocessing is fit on training rows. Model family, channel configuration, early stopping,
and hyperparameters use training and validation evidence only. The held-out test is opened
for the fixed final configuration.

```mermaid
flowchart LR
    A["Mapped paired data"] --> B["Atomic groups / spatial blocks"]
    B --> C["Train"]
    B --> D["Validation selection"]
    B --> E["Sealed held-out test"]
    C --> F["Fit preprocessing + model"]
    D --> G["Freeze family / design"]
    G --> E
    E --> H["Final report"]
```

Seeing the test changes the epistemic state. Redesign after seeing it is exploratory and
requires a new untouched source for a confirmatory claim.

## 4. Establish baselines

Include trivial baselines, regularized classical models, and task-relevant tree/kernel
models before interpreting neural capacity. Compare models on the same split. A full
spectrum is a measured baseline, not an assumed winner. Report time and model size as
local measurements, not embedded guarantees.

## 5. Discover channels independently

NSGA-II, greedy selection, filter/embedded ranking, random search, Bayesian surrogate
search, and differentiable Gaussian channels answer related but distinct questions.
Run them as separate experiments. Do not choose between their candidates using held-out
test outcomes.

## 6. Challenge the fixed result

Verification checks split leakage, duplicates, shuffled labels, repeated seeds, bootstrap
intervals, corruption robustness, and calibration/residual behavior. Downgrade claims when
validation/test gaps, instability, suspicious controls, or degradation are material.
Software verification cannot establish physical readiness.

## 7. Gate inference by spectral compatibility

Exact grids proceed. Interpolation requires explicit approval, is recorded, and is allowed
only when the input covers the full trained grid. Extrapolation fails. Review uncertainty
and spectral-distance OOD indicators together with domain knowledge.

## 8. Use GPT as a proposal layer

GPT-5.6 receives the smallest eligible structured evidence. It can draft onboarding,
hypotheses, controls, falsification criteria, or a declarative AlgorithmSpec. EvoLens—not
GPT—validates trusted components and computes results. Research source drafts remain
non-executable until separate human review and sandbox work.

## 9. Report with provenance and limitations

Name dataset/version, target, groups, split seed, sample counts, wavelength status,
preprocessing, model/design configuration, validation/test distinction, uncertainty,
rights, and known failure modes. Always state that physical validation is outstanding.
