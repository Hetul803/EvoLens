# Verification Lab

Verification runs after a model family/configuration is fixed. It challenges a claim; it
does not tune the model or select a replacement.

## Checks

- **Split leakage:** sample indices and declared groups must be disjoint; critical failure stops the report.
- **Duplicates:** exact spectral rows are fingerprinted within and across partitions.
- **Shuffled labels:** suspicious validation performance after target shuffling is flagged.
- **Repeated seeds:** validation scores from fresh isolated splits expose instability.
- **Bootstrap interval:** a held-out 95% interval summarizes sampling variation in the primary metric.
- **Robustness:** additive/multiplicative noise, illumination scaling, offset, bit-depth reduction, and saturation challenge the fixed model.
- **Calibration:** classification reports ECE and binary Brier score when probabilities exist; regression reports a validation-residual interval diagnostic and held-out coverage.

The API reconstructs the original training split from the persisted experiment seed. This
is essential: verifying a saved model against a different split would mix training rows
into evaluation and invalidate the result.

## Report-card vocabulary

**Strong evidence**, **Promising**, **Fragile**, **Uncertain**, **Failed verification**,
and **Not evaluated** are compact summaries of named checks. Thresholds are prototype
diagnostics, not universal scientific standards. Inspect the underlying metrics, gap,
interval, sample/group counts, task consequences, and domain shift.

`physical_readiness: Not evaluated` is mandatory. Software leakage/robustness checks do not
measure optical tolerances, detector response, calibration transfer, environmental aging,
fabrication variability, or field validity.

## Current limits

The complete verification endpoint accepts internally generated classical bundles.
Neural training and inference are supported elsewhere, but a neural-specific post-selection
battery is a declared follow-up rather than a silently partial report. OOD analysis belongs
to inference and is explicitly labeled as an indicator.
