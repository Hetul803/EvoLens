# EvoLens v0.1.0 — connected scientific evidence

EvoLens v0.1.0 is the first public prototype of a laboratory for designing compact,
task-specific virtual spectral sensors. It connects real spectral data and ground truth
to channel discovery, selected-eye modeling, independent verification, compatible-data
inference, visual evidence, and a reproducible export.

## Highlights

- 112 verified HYPSO source bands compressed to a four-channel classification candidate;
  grouped validation balanced accuracy 0.9344 and held-out scene balanced accuracy 0.7639.
- 1,076 OSSL VisNIR bands compressed to a four-channel soil-carbon regression candidate;
  grouped validation R² 0.5957 and held-out site R² 0.2820.
- Both results remain visibly **Fragile**. EvoLens preserves their generalization gaps and
  robustness limitations instead of presenting them as successful hardware.
- Selected-eye models train on the actual Gaussian response transform; full-spectrum
  references remain separate artifacts.
- GPT-5.6 receives compact project evidence and can propose only controlled experiments.
  It cannot invent channels or measured scores, and the product works offline.
- Public `hosted_reference` mode is immutable and bounded; full private-data workflows
  remain available in trusted `local_full` mode.

## Install

Use Python 3.12.13, Node.js 22.23.1, and npm 10.9.8. Then:

```bash
cp .env.example .env
make install
make start
```

See [README.md](README.md), [deployment instructions](docs/DEPLOYMENT.md), and
[dataset licenses](DATA_LICENSES.md). Software is Apache-2.0; datasets retain their own
terms.

## Upgrade and compatibility

This is the initial public release. Stored project records use additive migration and
backward-compatible evidence-linkage fields, but pre-1.0 schema compatibility is not
guaranteed across future minor releases. Back up `.evolens/` before upgrading.

## Release command

This repository already carries the annotated local `v0.1.0` tag. After the GitHub
repository is configured, verify the tag target and push it:

```bash
git show --no-patch v0.1.0
git push origin v0.1.0
```

Do not run the push command until `origin` is verified and the release gate passes.
