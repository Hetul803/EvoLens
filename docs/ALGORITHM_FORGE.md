# Algorithm Forge

Algorithm Forge separates trusted declarative execution from open-ended research ideas.

## Trusted `AlgorithmSpec`

The executable schema accepts a task, preprocessing names, bounded blocks, compatible loss,
optimizer/scheduler choices, ensemble count, epochs, batch size, and seed. Blocks are
restricted to PCA/PLS, Gaussian channels, 1D/2D/3D convolution, pooling, residual,
attention, and MLP names. Width, depth, kernels, channels, total estimated units, epochs,
batch size, and ensemble members have hard limits.

Compilation maps the spec to an existing internal EvoLens implementation. There is no
dynamic import, `eval`, arbitrary file path, shell command, or generated-source execution.
Task/loss mismatches and mixed 2D/3D spatial blocks fail validation. Execution reuses the
same group-aware split and training engine as Model Lab.

## Differentiable Gaussian spec

A `gaussian_channels` block compiles to the constrained PyTorch sensor layer. It learns
ordered center, bounded width, and positive normalized exposure parameters with overlap
penalties. The resulting channels are still candidate virtual sensor parameters.

## Research implementation draft

Ideas outside the trusted registry use the exact label:

> Research implementation draft
> Human review and sandbox validation required

The research endpoint stores/returns metadata only and requires `executable: false`. Its
code path contains no training or source execution. A human must review the literature,
threat model, dependencies, data access, unit tests, leakage behavior, resource envelope,
and sandbox results before any new component is added to the trusted registry.

## Review checklist

- Is the scientific hypothesis falsifiable and compared with a simpler baseline?
- Can the block preserve train/validation/test isolation and deterministic seeds?
- Are tensor dimensions and task/loss constraints unit-tested?
- Are memory/time limits explicit and interruptible?
- Is uncertainty/calibration behavior declared?
- Does the implementation avoid untrusted serialization and code generation?
- Is the model measured before any claim appears in the UI?
