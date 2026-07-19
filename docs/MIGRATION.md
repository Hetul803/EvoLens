# Migration

The additive `project-evidence-v3` migration adds immutable dataset, preprocessing, split,
input-mode, sensor, checksum, reference-model, relationship, job, activity, proposal, and
export fields/tables without rewriting measured results.

Old model, verification, inference, and pointer-only relationships remain
`legacy_unlinked`. EvoLens does not infer that an old full-spectrum model used a nearby
sensor design. Legacy records may be inspected, but connected verification/inference/export
reject them.

`consumer-language-v4` renames the exact inherited project name to “HYPSO Public Reference
Project.” Canonical developer/API names are `reference-build`, `/references/initialize`, and
`/references/comparison`. The former command and routes remain hidden compatibility aliases
where existing scripts or recorded artifacts may require them. Registry parsing accepts the
old manifest key only as an input alias; newly written manifests use `public_reference`.

Changing a project's active data or task clears only selection pointers. It never deletes
old versions. Interrupted durable jobs are marked failed/interrupted on startup and require
an explicit retry that creates new artifacts.
