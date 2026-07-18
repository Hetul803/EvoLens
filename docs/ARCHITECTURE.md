# Architecture

EvoLens is a local-first monorepo with three layers: an independently testable Python optimization package, a typed FastAPI service with SQLite run persistence, and a Next.js laboratory interface. The engine owns all dataset splitting, simulation, fitting, metrics, evolution, robustness, and exports. The API schedules engine work and streams stored progress. The web client never manufactures metrics.

The scientist integration receives only compact result summaries. It returns a schema-constrained proposal which passes a separate deterministic allowlist validator before an experiment can run.

