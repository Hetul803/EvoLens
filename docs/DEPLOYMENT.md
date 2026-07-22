# Deployment

EvoLens has two explicit security boundaries:

- `local_full` is a trusted, single-user scientific workspace. It supports private
  uploads, project mutation, complete search and model controls, inference, and exports.
  Do not expose this mode anonymously.
- `hosted_reference` is a public, read-only evidence experience. It exposes named
  reference records, provenance, visual evidence, safe reference exports, and one bounded
  context-only GPT workflow. It blocks uploads, project mutation, arbitrary jobs,
  filesystem paths, environment inspection, and API docs by default.

Railway is the primary host: one project, two services from the same GitHub monorepo, and
one persistent API volume. The browser requires a public HTTPS API origin; Railway's
private service hostname cannot be resolved by visitor JavaScript.

## Local production-equivalent stack

```bash
cp .env.example .env
docker compose up --build
```

Open `http://127.0.0.1:3000`; the API is `http://127.0.0.1:8000`. Compose runs `local_full`
on loopback only and persists SQLite under the named `evolens_state` volume. Stop it
without deleting data:

```bash
docker compose down
```

`docker compose down -v` deletes the named volume and is intentionally not wrapped in a
Make target.

## Railway architecture

```mermaid
flowchart LR
    B["Visitor browser"] -->|"HTTPS pages"| W["Railway Web service\nNext.js"]
    B -->|"HTTPS JSON / safe export"| A["Railway API service\nFastAPI + engine"]
    A --> D["/data volume\nSQLite + allowed runtime state"]
    A --> R["Root-owned image layer\nimmutable reference artifacts"]
    A -->|"server-side only, bounded"| O["OpenAI Responses API"]
```

The API image uses Python 3.12.13, exact `requirements.lock`, a long-running non-root
`evolens` user, `0.0.0.0:$PORT`, and `/health`. Its launcher begins as root only long
enough to normalize ownership of Railway's mounted volume, then uses `setpriv` to run
both migration and the API as `evolens`. The web image uses Node.js 22.23.1, npm's
integrity-pinned lockfile, a non-root `nextjs` user, standalone Next.js output, and
`0.0.0.0:$PORT`.

Canonical reference inputs and measured results are copied into the image as root-owned
files and are never written by the service account. `/data` is writable and durable for
SQLite and explicitly allowed runtime state. This is safer than making the canonical
records tenant-writable. A new image version is the update mechanism for canonical
evidence.

## Railway dashboard: exact setup

Railway supports monorepo services with a service-specific config-file path. Complete
these steps after pushing the repository:

1. In Railway, choose **New Project → Deploy from GitHub repo** and select EvoLens.
2. Rename the first service `evolens-api`.
3. Open **Settings → Build → Config file path** and enter
   `/deploy/railway/api.railway.json`.
4. Generate a public domain under **Settings → Networking → Public Networking**. Record
   the HTTPS hostname; call it `API_DOMAIN` below.
5. Add a persistent volume under **Volumes → New Volume** and mount it at exactly `/data`.
6. Add the API variables from the next section. Set `PUBLIC_WEB_URL` and `CORS_ORIGINS`
   after the web domain exists, then redeploy.
7. From the project canvas choose **New → GitHub Repo**, select the same repository, and
   rename the service `evolens-web`.
8. Set its config-file path to `/deploy/railway/web.railway.json`.
9. Add the two web variables, using the API's public HTTPS domain. They are Docker build
   inputs, so trigger a redeploy after changing them.
10. Generate the web public domain; call it `WEB_DOMAIN`.
11. Return to the API variables. Set `PUBLIC_WEB_URL=https://WEB_DOMAIN` and
    `CORS_ORIGINS=https://WEB_DOMAIN`; set `TRUSTED_HOSTS=API_DOMAIN` without a scheme.
12. Redeploy API, then web. Confirm the API deployment runs
    `/workspace/scripts/start-api-production.sh migrate` before
    `/workspace/scripts/start-api-production.sh`.

Railway's documented Dockerfile path, config-as-code, monorepo, volume, and public-domain
behavior is linked from [Railway Dockerfiles](https://docs.railway.com/builds/dockerfiles),
[monorepos](https://docs.railway.com/guides/monorepo),
[volumes](https://docs.railway.com/reference/volumes), and
[public networking](https://docs.railway.com/guides/public-networking).

### API service variables

Set these in the `evolens-api` Railway service. `OPENAI_API_KEY` is the only secret value
the owner must supply; every other value is configuration.

```dotenv
EVOLENS_DEPLOYMENT_MODE=hosted_reference
EVOLENS_DATA_DIR=/data
EVOLENS_DATABASE_URL=sqlite:////data/evolens.db
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5.6-sol
CORS_ORIGINS=https://WEB_DOMAIN
TRUSTED_HOSTS=API_DOMAIN
PUBLIC_WEB_URL=https://WEB_DOMAIN
GPT_MAX_CALLS_PER_SESSION=2
GPT_MAX_COST_PER_SESSION_USD=0.25
MAX_CONCURRENT_JOBS=1
MAX_UPLOAD_MB=1
EVOLENS_REQUESTS_PER_MINUTE=60
EVOLENS_ENABLE_API_DOCS=false
EVOLENS_TRUST_PROXY_HEADERS=true
LOG_LEVEL=INFO
```

Optional local USD metering uses `OPENAI_INPUT_COST_PER_MILLION` and
`OPENAI_OUTPUT_COST_PER_MILLION`. Set both from current model pricing at deployment time;
the fixed call and token limits remain active if they are absent. Railway injects `PORT`.
Do not create a `NEXT_PUBLIC_OPENAI_API_KEY` variable.

### Web service variables

```dotenv
NEXT_PUBLIC_API_BASE_URL=https://API_DOMAIN
NEXT_PUBLIC_DEPLOYMENT_MODE=hosted_reference
```

`NEXT_PUBLIC_API_BASE_URL` is intentionally public. It contains no credential. A browser
cannot use `evolens-api.railway.internal`, so this value must be the API public domain.

## Hosted-reference security behavior

The API route policy is an allowlist. Anonymous visitors can issue safe `GET` requests to
health, version, dataset/reference evidence, and exports, plus `POST` to the bounded
reference Scientist endpoint. Everything else returns a generic 403 before route logic.

- Canonical reference files are root-owned image content and are never mutated.
- Request bodies default to 1 MiB; uploads are not an allowed hosted route.
- Requests are rate-limited in-process per client key. A session identifier and server
  counters cap GPT calls and estimated cost; prompts use only compact aggregate evidence.
- No raw spectra, arrays, files, paths, environment values, or project-private context are
  sent to OpenAI by the hosted workflow.
- API documentation is absent unless explicitly enabled.
- CORS and trusted hosts must be explicit; wildcard and non-HTTPS production origins make
  startup fail.
- Security headers and generic validation/server errors avoid stack traces and path leaks.
- There are no anonymous training or inference queues, so the hosted compute concurrency
  limit is fail-closed at zero public jobs. `MAX_CONCURRENT_JOBS` remains reserved for a
  future isolated visitor-job implementation.

This is not a general multi-tenant private-data service. Use `local_full` for private work.

## Deployment verification

After deployment:

```bash
curl -fsS https://API_DOMAIN/health
curl -fsS -H 'Origin: https://WEB_DOMAIN' https://API_DOMAIN/references/hypso1-sea-land-cloud
curl -i -X POST https://API_DOMAIN/lab/projects
curl -i https://API_DOMAIN/docs
```

Expected: health and reference return 200; project creation and docs return 403/404;
`Access-Control-Allow-Origin` appears only for `https://WEB_DOMAIN`. Then:

1. Open `https://WEB_DOMAIN` in a private browser window.
2. Open both public references and move through Design, Model, Verification, Visual
   Evidence, Scientist, and Export sections.
3. Download one safe export and verify it contains only the reference result, manifest,
   limitations, license, and hashes.
4. With no API key, request a Scientist explanation and confirm it is labeled offline.
5. Add `OPENAI_API_KEY` in the API service only, redeploy API, request one explanation,
   and confirm the UI labels it live and reports the configured model—not a browser key.
6. Exceed two Scientist calls in one session and confirm a 429 response.
7. Restart the API service and confirm `/data/evolens.db` remains and health returns.

## Backup and operations

Back up `/data/evolens.db` with SQLite's supported backup mechanism during a quiet period.
Canonical references are restored from the pinned image and verified by release hashes;
do not copy application source onto the volume. Logs must omit authorization headers,
keys, raw spectra, targets, and GPT payloads. Monitor volume use, 4xx/5xx rates, GPT 429s,
latency, and deployment health separately from scientific metrics.

## Render fallback

Use Render only if Railway is unavailable. Create separate Docker web and API services
from the same repository, point each at its corresponding Dockerfile, expose both through
HTTPS, and use the same variables and strict origin/host values. Attach a persistent disk
to the API at `/data`. Without that disk, SQLite and allowed generated runtime state are
ephemeral across restarts. Keep `hosted_reference`; never expose `local_full` anonymously.
