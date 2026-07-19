# Visual Evidence

`/vision` reads `GET /lab/projects/{project_id}/visual-evidence`. The endpoint requires a
linked selected-eye model and full-spectrum reference on the same dataset/split. Evidence is
checksummed and names every upstream artifact.

Cube projects can show an RGB-like analytical reference, source bands nearest selected
centers, selected-eye false color, ground truth, both prediction maps, OOD/uncertainty,
error/disagreement, and the spatial train/validation/test map. Regression projects show
representative spectra and response centers, actual/predicted rows, residuals, uncertainty,
group/target failures when present, robustness, and calibration.

Canvas images have labels and a numeric/table alternative. Missing ablation, uncertainty,
or spatial evidence is reported as unavailable rather than inferred. False color is a
software rendering, not human vision or physical sensor evidence.
