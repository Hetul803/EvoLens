# Result-status policy

`evolens-result-status/v1` assigns one deterministic, inspectable status: Strong evidence,
Promising, Uncertain, Fragile, Failed verification, or Not evaluated. GPT cannot set or
change it.

The policy considers validation and held-out metrics, their gap, measured baselines,
bootstrap evidence, repeated-seed variability, verification integrity, robustness,
calibration, and missing evidence. A critical leakage/duplicate/control failure produces
Failed verification. Missing final evidence produces Not evaluated. Material baseline
underperformance or a large generalization gap produces Fragile.

The tracked four-channel HYPSO reference is Fragile: 112 source bands become four virtual
channels; validation balanced accuracy is 0.9344 and held-out balanced accuracy is 0.7639.
Measured held-out baselines are full spectrum 0.8056, evenly spaced 0.8478, RGB-like 0.8294,
and repeated random channels approximately 0.8100. EvoLens therefore says further design
work is recommended. The compression is real; deployment readiness is not.
