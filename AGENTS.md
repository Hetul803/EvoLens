# EvoLens contributor guide

EvoLens is a scientific prototype. Preserve group-aware split isolation, deterministic seeds, and the boundary between measured results and model-authored hypotheses.

## Commands

- `make install` — install Python and frontend dependencies.
- `make test` — run backend tests.
- `make check` — run Python and frontend quality checks.
- `make demo-data` — regenerate the synthetic dataset and precomputed artifact.
- `make dev` — run API and web development servers.

## Invariants

- Never select candidates on the held-out test split.
- Never commit private spectra, credentials, generated databases, or export bundles.
- Every visible metric is computed or explicitly labeled as a precomputed synthetic demonstration.
- GPT output is a proposal, never a measured result. Validate all proposed experiments against the allowlist before deterministic execution.
- Describe designs as candidate virtual sensors; physical validation remains out of scope.

## Verification

Run the smallest relevant test during iteration, then `make check` before handoff. Record material commands and decisions in `docs/BUILD_WEEK_LOG.md`.

