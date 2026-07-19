# Sensor-to-model linkage

The selected-eye path applies the exact saved sensor transform before model fitting.

1. Resolve the completed linked `ChannelExperimentRecord` by ID.
2. Reject a project, dataset version, target, or split mismatch.
3. Reconstruct the saved normalized response curves on the recorded wavelength grid.
4. Transform every source spectrum into `samples × selected channels`.
5. Record the compact-input checksum.
6. Train and persist a model with the sensor-design ID, response specification, dataset,
   preprocessing, split, seed, code version, input mode, and checksum.
7. Refuse publication when the model transform checksum differs from the design checksum.

`selected_virtual_sensor` and `full_spectrum` are distinct input modes. The selected-eye
model points to its design. The separately trained full-spectrum reference has no design ID,
uses the identical split, and is linked through `reference_model_id`. It does not provide
evidence for the compact sensor.

Verification loads the selected model bundle and records its exact design/model/version
tuple. Inference repeats the bundle's transform after exact-grid or explicitly approved
interpolation checks. Export verifies every relationship again and refuses stale mixtures.
The package includes the selected sensor, selected-eye model, full-spectrum reference,
verification, optional inference, response curves, checksums, and limitations without raw
source spectra.

Parity tests in `tests/test_scientific_linkage.py` prove that design, training, and inference
produce equivalent compact measurements within an absolute tolerance of `1e-12`.
