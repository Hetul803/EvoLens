# Channel-count recommendation

The recommender evaluates K on matched, group-aware validation resamples. Final held-out
test observations are excluded from K selection.

For each K it stores the validation distribution and 95% interval, marginal gain, paired
noninferiority decision, noise/drift degradation, overlap/redundancy, selected-center
stability, model size, transform latency, manufacturing proxy, seeds, and compute budget.
The default is the smallest K within the hardware maximum that retains the configured share
of the best validation result and satisfies noninferiority, robustness, redundancy, and
deployment constraints.

The UI presents three choices:

- Recommended balance: smallest design satisfying the complete policy.
- Maximum validated performance: best matched-validation point estimate.
- Smallest acceptable design: most compact design meeting the performance/robustness floor.

Confidence and the main uncertainty are explicit. An override is allowed and recorded, but
selecting it chooses a different immutable sensor-design version and requires model training
and verification again.
