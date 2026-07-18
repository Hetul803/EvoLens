# Inference Lab

Inference Lab applies an internally generated model bundle to new spectra or a mapped cube.
It rejects arbitrary external model files and checks spectral compatibility before prediction.

## Compatibility states

1. **Exact:** wavelength values, count, and ordering match the training manifest.
2. **Interpolated with approval:** the user explicitly approves interpolation and the input
   covers the complete expected range. Maximum nearest-grid shift is recorded.
3. **Rejected:** approval is missing, coordinates are not increasing, dimensions disagree,
   or the input would require extrapolation.

Interpolation is a data transformation with possible radiometric/resampling consequences,
not a harmless convenience. A wavelength match also does not prove compatible instrument
response, units, preprocessing, illumination, or domain.

## Outputs

Classification rows can include predicted class, per-class probabilities, normalized
entropy uncertainty, standardized spectral distance, and OOD indicator. Regression rows
include prediction and, for supported tree ensembles, ensemble-spread indicator. Cube
inputs can produce prediction and OOD maps when sample count matches the spatial shape.

Downloadable CSV rows retain these indicators. The saved inference record includes the
mapping, interpolation approval, result, model experiment, and local prediction path.

## OOD and uncertainty

The standardized spectral-distance threshold is a practical warning. Entropy, probability,
tree spread, and distance can disagree. None guarantees correctness, coverage, or safe
deployment. Review calibration, domain shift, class/target range, and consequences before use.

## Declared prototype boundary

Classical and spectral neural bundles support the general matrix path. Patch reconstruction
for saved 2D/3D neural models is currently rejected explicitly rather than approximated.
This does not affect classical cube inference or spatial neural training, but it is not a
claim of complete spatial-neural deployment support.
