# Scientific integrity

## Leakage prevention

When scene or group identifiers exist, EvoLens partitions whole groups. Training preprocessing and estimators fit only on training data. Evolution and candidate selection use training and validation partitions; the test partition is opened only for final reporting. Every candidate and baseline uses the same persisted split.

## Reproducibility

Runs persist dataset identity, code version, split seed, model settings, optimizer settings, and canonical genome hashes. Candidate evaluations are cached by genome and evaluation context. Synthetic data, live mini runs, perturbations, and repeated estimators use explicit seeds.

## Claims and limitations

EvoLens optimizes candidate virtual spectral sensors. Sampled Gaussian response functions, channel overlap, bandwidth bounds, and manufacturability penalties are engineering proxies. Fabrication, radiometric calibration, environmental validation, tolerance analysis, and optical-engineering review are necessary before a physical instrument claim is justified.

Synthetic demonstration metrics describe only the included generated data. They are not evidence about the owner's prior private dataset or any real-world deployment.

## GPT boundary

GPT-5.6 receives compact aggregate evidence, proposes a controlled experiment, and interprets measured outcomes. It cannot submit code, alter metrics, access raw private spectra by default, or bypass the experiment allowlist. EvoLens labels the no-key fallback as a prerecorded sample report.

