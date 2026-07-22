# Contributing to EvoLens

EvoLens welcomes focused fixes, scientific-method improvements, dataset adapters with
clear rights, and usability work that preserves expert controls.

## Set up

Use Python 3.12.13, Node.js 22.23.1, and npm 10.9.8:

```bash
cp .env.example .env
make install
make test
make check
```

The application works without `OPENAI_API_KEY`; offline GPT behavior must remain explicit.
Never include a key in a source file, client variable, test fixture, issue, or screenshot.

## Scientific invariants

- Keep acquisition/site/specimen groups isolated across train, validation, and test.
- Select candidates and stopping points on training/validation evidence only.
- Fit preprocessing on training records only and reuse the exact transform.
- Persist deterministic seeds, dataset/preparation/split IDs, and artifact checksums.
- Display nanometers only when the manifest verifies the wavelength axis.
- Keep selected-eye and full-spectrum models distinct.
- Treat GPT output as a typed proposal; deterministic code owns every measured result.
- Describe output as a candidate virtual sensor until physical validation exists.
- Surface fragility and negative results; never tune them away through copy or formatting.

## Data and privacy

Do not commit private spectra, unpublished results, databases, raw downloads, prepared
user data, exports, model credentials, or generated product evidence. A public-data change
must update the manifest, provenance, license decision, checksums, and tests. See
[`DATA_LICENSES.md`](DATA_LICENSES.md).

## Pull requests

Keep changes scoped. Run the smallest relevant test while iterating, then `make check`.
Release-affecting work also runs `make release-check`. Record material commands and
scientific decisions in `docs/BUILD_WEEK_LOG.md` while that log remains the active project
record. Explain any metric change and identify whether it is validation, held-out test,
robustness, or operational performance.

By contributing, you agree that your contribution is licensed under Apache-2.0 and that
you have the right to submit it. Dataset rights remain separate.
