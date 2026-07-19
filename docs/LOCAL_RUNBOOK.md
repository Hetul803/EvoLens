# Local runbook

## Requirements

Python 3.11+, Node.js 20.19+ (or Node 22 LTS), npm, Git, and a Unix-like shell. CPU is
sufficient. MPS/CUDA are optional for explicit neural experiments.

## First start

```bash
make start
```

The launcher creates ignored runtime/log directories, installs missing dependencies,
checks that the tracked public reference derivatives exist, builds the frontend, starts the
API and web service in the background, waits for health, and writes PID files.

Open <http://127.0.0.1:3000>. API docs are at <http://127.0.0.1:8000/docs>.

## Service commands

```bash
make status  # recorded PIDs and HTTP health
make stop    # stop only recorded EvoLens processes
make start   # rebuild and restart after changes
make dev     # foreground hot-reload development mode
```

Logs are under `.evolens/logs/`: `api.log`, `web.log`, and `web-build.log`. Runtime PIDs
are under `.evolens/run/`. Neither path is committed.

## Enable live GPT-5.6

The repository contains an ignored `.env` with an empty key field. The only required
manual secret action is:

```dotenv
OPENAI_API_KEY=your_real_key_here
OPENAI_MODEL=gpt-5.6-sol
```

Then run `make stop && make start` and use Settings → **Run connection test**. Never paste
the key into the browser, source, documentation, database, or a support log.

## Verification

```bash
make test
make check
git diff --check
.venv/bin/python -m pip check
npm --prefix apps/web audit --audit-level=high
```

Tests use generated arrays only as isolated fixtures. Product-visible evidence remains the
named public artifacts or a user-approved local dataset.

## Troubleshooting

- **Port in use:** the launcher refuses to stop an unrelated process. Change
  `EVOLENS_API_PORT`/`EVOLENS_WEB_PORT` in `.env` or stop the known owner.
- **API slow on first start:** PyTorch/scientific imports can take several seconds; inspect `api.log`.
- **macOS cloud-backed workspace timeout:** keep the repository and environment downloaded
  locally. This build uses a recoverable external virtual environment symlink after the
  original workspace venv developed unreadable placeholder files.
- **No public artifacts:** restore the tracked `data/showcases/*.npz` files; startup never
  fabricates replacements.
- **GPT offline:** confirm the key is in `.env`, restart both services, then test in Settings.
- **Model verification rejected:** the current battery accepts internally generated
  classical bundles; train a classical model in Model Lab.

## Recovery and data safety

`make clean` removes reproducible caches but not local data/run state. Uploads, model
bundles, database, predictions, logs, and exports are ignored. Back up `.evolens` only if
you are authorized to retain its potentially private inputs. Do not publish it.

The API defaults to `127.0.0.1`. A non-loopback `API_HOST` is refused unless
`EVOLENS_AUTH_BOUNDARY` explicitly names an authenticated reverse proxy or private-network
gateway. Do not treat that declaration alone as a public multi-user authentication system.
Settings reports the active bind, locations, storage, connectivity, retention, and privacy
boundary from the running API.
