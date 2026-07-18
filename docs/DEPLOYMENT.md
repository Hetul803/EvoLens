# Deployment

## Supported deployment boundary

EvoLens is a local-first, single-user scientific prototype. The supported deployment is a
trusted workstation or a single controlled host. It is not yet a public multi-tenant
service and should not be exposed directly to the internet without authentication,
authorization, TLS, rate limits, upload scanning, tenant isolation, and an operations
review.

Dataset rights are part of deployment design. The HYPSO-1 showcase is CC BY-NC-SA 4.0;
hosting or redistributing it requires noncommercial eligibility, attribution, and
ShareAlike compliance. The OSSL adapter uses a rights-filtered ICRAF–ISRIC component. Review
`DATA_RIGHTS_AND_ATTRIBUTION.md` before publishing any artifact or hosted instance.

## Local development

```bash
make install
cp .env.example .env
make dev
```

Defaults:

- web: `http://127.0.0.1:3000`;
- API: `http://127.0.0.1:8000`;
- SQLite/local state: `.evolens/`;
- public source data: `data/raw/`;
- general prepared derivatives: `data/processed/`;
- reviewed compact real-data derivatives: `data/showcases/`.

Leave `OPENAI_API_KEY` empty for the labeled offline scientist sample. Restrict `.env` to
the local user and never place it in a client-side `NEXT_PUBLIC_*` variable.

## Docker Compose

```bash
docker compose up --build
```

The compose stack builds separate API and web images, exposes ports 8000 and 3000, uses a
persistent API-state volume, and mounts the local data/artifact directories. It does not
download third-party data during build or startup.

Prepare data on the host before launching after reviewing source size/rights. The runtime
API image intentionally omits the optional HYPSO calibration dependency and is not the
data-preparation environment. Do not bake raw or prepared data into a generally
distributed image.

```bash
make dataset-list
make dataset-fetch DATASET=ossl-icraf-isric-visnir
make dataset-prepare DATASET=ossl-icraf-isric-visnir
make showcase-build DATASET=ossl-icraf-isric-visnir
docker compose up --build
```

Stop services without deleting volumes:

```bash
docker compose down
```

`docker compose down -v` deletes named state volumes and is intentionally not wrapped in a
Make target. Back up required manifests and runs before using it.

## Environment

| Variable | Purpose | Production guidance |
| --- | --- | --- |
| `EVOLENS_HOST` | API bind host in local scripts | Bind inside container; restrict externally with firewall/proxy |
| `EVOLENS_API_PORT` | API port | Keep private behind reverse proxy when hosted |
| `EVOLENS_WEB_PORT` | web port | Expose through TLS proxy |
| `EVOLENS_DATABASE_URL` | SQLite connection | Place on durable volume; do not use network filesystem without SQLite review |
| `NEXT_PUBLIC_API_URL` | browser-visible API origin | Public value only; exact HTTPS origin in production |
| `EVOLENS_CORS_ORIGINS` | allowed browser origins | Explicit comma-separated HTTPS origins; no wildcard with credentials |
| `OPENAI_API_KEY` | optional server-side scientist credential | Secret manager/injected server env only |
| `OPENAI_MODEL` | configurable scientist model alias | Record returned model on every response |

The browser bundle can reveal every `NEXT_PUBLIC_*` value. Never put keys, credentials,
private file paths, or database URLs in those variables.

## Single-host production checklist

1. Pin a reviewed commit, Python lock/constraints strategy, and frontend lockfile.
2. Run `make check` and a source/artifact secrets scan.
3. Review all dataset terms for the intended audience and use.
4. Run containers as a non-root user on a read-only root filesystem where practical.
5. Mount separate writable volumes for state, data, artifacts, and temporary uploads.
6. Terminate TLS at a maintained reverse proxy and route `/api`/SSE without response
   buffering.
7. Enumerate CORS origins; set request body/time limits and per-IP rate limits.
8. Restrict filesystem permissions and never serve `data/raw`, `data/private`, SQLite, or
   `.env` as static files.
9. Store the OpenAI key in the platform secret manager; rotate it after any suspected
   disclosure.
10. Back up SQLite and immutable manifests consistently; periodically test restoration.
11. Capture application, dependency, adapter, and dataset-manifest versions with each
    deployment.
12. Add authentication before allowing uploads or experiment execution from untrusted
    users.

## Persistence and backup

SQLite write-ahead-log files and artifact writes must be included in a coordinated backup.
For a quiet backup, stop API writes, copy the database using SQLite's supported backup
mechanism, then copy manifests and content-addressed artifacts. Raw public files can be
refetched only if the exact upstream version remains available; retaining verified hashes
and source metadata is still essential.

Never restore a database without its referenced artifact/preparation manifests. The UI
must report a missing artifact rather than reuse a different file at the same path.

## Health and observability

The API health endpoint should confirm process/database availability without disclosing
paths, environment values, dataset records, or credentials. Container health checks use
that endpoint. Logs should include request/run IDs and state transitions but omit raw
spectra, targets, OpenAI payload secrets, authorization headers, and signed download URLs.

Monitor disk use, run failure/cancellation counts, SSE disconnects, background executor
queue depth, database errors, and upstream API latency. Metric names must distinguish
operational telemetry from scientific evaluation metrics.

## Scaling boundary

Before concurrent teams or untrusted users, replace in-process orchestration with a
durable bounded job system; use a transactional server database; move artifacts to
versioned object storage; implement identity, per-project authorization, quotas, audit-log
integrity, and data-retention controls; and define how scientist evidence is redacted per
tenant. Those are future requirements, not current capabilities.
