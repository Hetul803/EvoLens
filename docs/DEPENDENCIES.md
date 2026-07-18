# Dependencies and license notes

## Source of truth

`pyproject.toml` declares Python requirements and `apps/web/package.json` plus its lockfile
declare frontend requirements. Container images and CI install only from those manifests.
This document explains their roles; it is not a substitute for a release-specific SBOM
and license scan.

EvoLens source is MIT-licensed. Dependency licenses, OpenAI service terms, operating-system
packages, and dataset rights remain separate.

## Python runtime

| Dependency family | EvoLens use |
| --- | --- |
| FastAPI, Uvicorn, Pydantic, multipart parsing | Typed HTTP service, SSE, request/upload validation |
| SQLModel | Local typed SQLite persistence |
| NumPy, pandas, SciPy | Spectral arrays, tables, numerical integration and perturbations |
| scikit-learn, joblib | CPU estimators, pipelines, metrics, bounded local parallelism |
| netCDF4, h5py | Registered HYPSO-1 source parsing/calibration inputs |
| pinned `hypso` data extra | Official HYPSO-1 L1A-to-radiance calibration path used during preparation |
| OpenAI Python SDK | Optional Responses API scientist call |
| httpx | API tests and controlled HTTP access |

Development requirements include pytest/pytest-asyncio/coverage, Ruff, mypy, and pandas
typing support. Exact accepted version ranges are in `pyproject.toml`; the environment
used for a scientific run is recorded in its manifest.

## Frontend runtime

The web application uses Next.js, React, and TypeScript. The API's Python standard library
creates inspectable ZIP exports. ESLint and Next's configuration provide lint gates;
Playwright is available for critical-path browser testing. Exact resolved versions belong
in the npm lockfile and build evidence.

## Containers

The Dockerfiles use official Python and Node base images. A production release must pin
base images by digest, review operating-system package licenses/vulnerabilities, run as a
non-root user, and rebuild regularly. A floating image tag is suitable for prototype
iteration but not a reproducible archival release.

No container image should contain raw/prepared public data, private data, `.env`, SQLite
state, OpenAI keys, or export bundles.

## Release audit

Before distributing a tagged build:

```bash
python -m pip freeze > artifacts/dependency-audit-python.txt
npm --prefix apps/web ls --all > artifacts/dependency-audit-web.txt
npm --prefix apps/web audit
```

Also generate an SBOM and license inventory with the organization's approved scanner,
scan container layers and the Git history for secrets, and review notices for all bundled
assets. Store reports with release evidence rather than claiming this prose is a complete
legal audit.

The Python project currently uses compatible version ranges for development. For an
archival scientific release, produce a hash-pinned constraints/lock file per supported
platform and record it in the run manifest. npm installs in CI should use the committed
lockfile with `npm ci`.

## Dataset and service boundary

Dataset terms are documented in `DATA_RIGHTS_AND_ATTRIBUTION.md`; they are not dependency
licenses. The OpenAI SDK's open-source license does not grant use of the hosted API or its
models. A user must provide an authorized API key and comply with applicable service and
data-handling terms. EvoLens remains usable without that key through deterministic code;
the offline scientist text is explicitly labeled prerecorded.

## Adding a dependency

Prefer standard-library or existing-package functionality when practical. A new dependency
must have a clear role, maintained release line, compatible license, acceptable transitive
tree, CPU/Apple-Silicon support, and tests. Record material choices in
`docs/BUILD_WEEK_LOG.md`. Do not add packages solely to hide the core optimizer or to
introduce infrastructure outside the prototype's single-host scope.
