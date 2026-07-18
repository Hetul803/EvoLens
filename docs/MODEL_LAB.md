# Model Lab

Model Lab supports one fixed-model route and one automatic comparison route for
classification or regression.

## Registry

Classification includes majority, logistic regression, linear/kernel SVM, random forest,
Extra Trees, histogram gradient boosting, calibrated linear SVM, MLP, 1D CNN, 2D patch
CNN, and 3D cube CNN. Regression includes mean/median, Ridge, Elastic Net, PLS, SVR,
random forest, Extra Trees, histogram gradient boosting, and the same neural families.

Spatial neural models require a mapped cube. The 2D route uses spectral channels over a
local patch; the 3D route uses a spatio-spectral volume. Spectral MLP/1D CNN routes accept
sample matrices.

## Automatic comparison

1. One deterministic split is created from the dataset and seed.
2. Candidate families train and score on validation only; their trial rows contain no test metric.
3. The best family by the task primary metric is frozen.
4. That family is trained under the fixed contract and the test is opened once.

The result records each validation trial, selected family, final validation/test metrics,
split identity, training time, peak-memory delta, serialized size, device, and seed.
Selection never uses the test.

## Neural safeguards

PyTorch routes record device and learning history, use deterministic seeds, early stopping,
learning-rate reduction, class weighting for classification, gradient clipping, and a
bounded sample/epoch/batch budget. CPU is the default. `auto`, MPS, or CUDA may be chosen
when available; accelerators change performance, not the evidence rules.

## Preprocessing

Expert mode can compose smoothing, derivative, SNV, and scaling. The fitted pipeline is
trained only from training data. Avoid stacking transforms because they sound scientific;
compare a stated hypothesis and keep the held-out test sealed.

## Choosing a model

Prefer regularized classical models for small data. Compare tree and linear baselines
before accepting neural capacity. Use spatial models only when spatial context is part of
the intended task and evaluation groups prevent neighborhood leakage. Calibration is a
separate property: a strong classifier can still have unreliable probabilities.

Saved bundles are internal local artifacts. EvoLens loads only its own bundle format;
untrusted pickle-family model files are rejected by inference.
