# Under-three-minute narration

**0:00–0:18 — Problem**

“Hyperspectral instruments can see hundreds of bands, but a practical sensor may only
afford a few. Which channels should it measure for one real task—and how do we know the
answer generalizes?”

**0:18–0:35 — Project and data**

“This is EvoLens. I’m opening a named HYPSO-1 public reference: real satellite radiance and
author-supplied sea, land, and cloud labels. EvoLens records its source, license, hashes,
scene grouping, and the complete evidence chain.”

**0:35–0:58 — Compact eye**

“Design Lab searched physically plausible Gaussian response functions using training and
validation scenes only. It froze a four-channel virtual sensor from 112 source bands.
These centers and widths are calculated artifacts—not text proposed by a model.”

**0:58–1:20 — Model evidence**

“Model Lab trains on those actual four responses. The selected-eye model and the
full-spectrum reference are separate. Validation balanced accuracy is 0.9344, but the
held-out scene result is 0.7639 and trails the full-spectrum reference.”

**1:20–1:42 — Verification finds a weakness**

“That gap matters. Verification Lab labels the result Fragile and exposes leakage checks,
seed stability, uncertainty, calibration drift, noise, and channel ablation. EvoLens does
not turn a high validation number into a deployment claim.”

**1:42–2:02 — Visual evidence**

“Visual Evidence connects the original scene, selected-band false color, ground truth,
selected-eye prediction, and error map. Every pixel view comes from the same recorded
artifact. For tabular regression, the equivalent view uses spectra, actual versus
predicted values, residuals, uncertainty, and group failures.”

**2:02–2:28 — GPT-5.6 boundary**

“GPT-5.6 is a controlled scientist. It sees compact measured evidence and can explain this
failure or propose a typed experiment with a control and falsification criterion. EvoLens
validates the proposal; deterministic code performs approved experiments. GPT cannot
invent channels or measured scores, and the product works offline.”

**2:28–2:48 — Inference and export**

“Inference first checks wavelength compatibility, applies the same selected response, and
flags out-of-distribution risk. Export packages the exact data, split, sensor, model,
verification, inference, hashes, licenses, and physical limitations.”

**2:48–2:58 — Codex and close**

“Codex helped build and verify the connected engine, migrations, scientific tests,
interface, error repairs, and production deployment. EvoLens turns compact sensor ideas
into evidence you can inspect, reproduce, challenge, and then decide whether to build.”
