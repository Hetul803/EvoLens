# Changelog

All notable changes to EvoLens are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses semantic
versioning before 1.0 to communicate breaking prototype changes.

## [Unreleased]

No unreleased changes recorded.

## [0.1.0] - 2026-07-21

### Added

- Project-centered scientific workflow from data readiness through design, selected-eye
  modeling, verification, inference, visual evidence, and reproducible export.
- Deterministic virtual-sensor engine with group-aware splits, Gaussian response channels,
  validation-only candidate selection, baselines, ablation, robustness, and result status.
- Named HYPSO-1 classification and OSSL ICRAF–ISRIC regression reference experiments with
  provenance, licenses, preparation records, hashes, and honest fragile-result reporting.
- Structured GPT-5.6 Scientist boundary with offline operation, typed proposals,
  allowlisted experiments, budget controls, and measured-result feedback.
- `local_full` and fail-closed `hosted_reference` deployment modes.
- Non-root Railway API and Next.js images, persistent data configuration, strict CORS and
  trusted hosts, CI, dependency/secret audits, release checks, and public documentation.

### Security

- Removed personal absolute paths from public history without regenerating scientific
  evidence.
- Kept the OpenAI key server-only and disabled anonymous uploads, mutations, arbitrary
  compute, and API docs in hosted-reference mode.

### Known limitations

- Reference candidates are virtual designs and are not physically validated hardware.
- Both current candidates are marked fragile because held-out or robustness evidence does
  not support a deployment-ready claim.
- HYPSO-derived material is CC BY-NC-SA 4.0 and cannot support commercial use as bundled.

[Unreleased]: RELEASE_NOTES_v0.1.0.md
[0.1.0]: RELEASE_NOTES_v0.1.0.md
