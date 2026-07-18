# Judge testing

## What should be testable

EvoLens has two named real-public-data lanes:

- `hypso1-sea-land-cloud`: scene-held-out sea/land/cloud classification;
- `ossl-icraf-isric-visnir`: grouped soil organic-carbon regression using only the rights-filtered
  ICRAF–ISRIC component of OSSL v1.2.

The repository does not bundle raw data and never replaces missing data with a generated
showcase. Allow time and disk space for the explicit fetch/prepare step, or use the
organizer's already prepared local artifact with its source manifest intact.

## 1. Install and inspect the registry

```bash
make install
make dataset-list
```

Expected behavior:

- both judge dataset IDs are listed with task, source, license, and local readiness;
- HYPSO-1 is identified as CC BY-NC-SA 4.0;
- OSSL is described as heterogeneous and the showcase scope is `ICRAF.ISRIC`, whose site
  and scan license fields identify CC BY 4.0;
- no dataset download occurs during installation or listing;
- unverified guided imports are not labeled showcase-ready.

## 2. Reproduce one real-data artifact

The smaller rights-portable lane is:

```bash
make dataset-fetch DATASET=ossl-icraf-isric-visnir
make dataset-prepare DATASET=ossl-icraf-isric-visnir
make showcase-build DATASET=ossl-icraf-isric-visnir
```

The classification lane is:

```bash
make dataset-fetch DATASET=hypso1-sea-land-cloud
make dataset-prepare DATASET=hypso1-sea-land-cloud
make showcase-build DATASET=hypso1-sea-land-cloud
```

Expected behavior:

- fetch shows source and expected transfer and fails on a checksum mismatch;
- preparation emits a manifest with source hashes, filters/joins, counts, target/classes,
  units, grouping semantics, coordinate status, and output hash;
- showcase creation uses engine output and records seed/config/code version;
- rerunning identical inputs reproduces the prepared content hash and metrics within the
  documented numerical tolerance;
- generated product/demo arrays are never offered as a fallback.

## 3. Start the product

```bash
make start
make status
```

Open [http://localhost:3000](http://localhost:3000) and API docs at
[http://localhost:8000/docs](http://localhost:8000/docs).

Alternatively:

```bash
docker compose up --build
```

Container startup does not fetch data. Bind/mount the prepared local data and artifacts as
documented in `DEPLOYMENT.md`.

The background launcher builds both surfaces, waits for API/web health, stores logs under
`.evolens/logs`, and leaves the product running. Use `make stop` when finished. `make dev`
remains available for foreground hot reload.

## 4. Critical product path

In the UI:

1. Open Dataset Gallery and select the prepared artifact.
2. Verify source, exact task, license, prepared hash, grouping unit, and real-data badge.
3. Open Evolution Arena and inspect persisted generation events, Pareto points, and
   response curves.
4. Select a candidate using validation objectives only.
5. Compare the candidate with full-spectrum, evenly spaced, and repeated random baselines
   on the identical split.
6. Inspect task-appropriate errors: HYPSO class map/confusion/per-scene results or OSSL
   residuals/target slices.
7. Disable a channel and confirm metrics and error display come from a recorded backend
   ablation.
8. Launch a small seeded evolution and confirm API progress changes with real work and can
   be cancelled.
9. Refresh during/after a run and confirm persisted state returns.
10. Export and inspect source/run manifests, response curves, limitations, lineage, and
    attribution.

Then exercise the complete-lab path:

11. Create a persistent project and attach one public showcase.
12. Inspect Data Lab's full format catalog and explicit mapping/wavelength warnings.
13. Run a bounded automatic classical comparison; confirm candidate trial rows omit test.
14. Run Verification Lab and inspect leakage, shuffle, seed, bootstrap, robustness, and
    physical-readiness statuses.
15. Run exact-grid inference on a compatible local NPZ and download its prediction CSV.
16. In Settings confirm offline/live GPT state, server-only key handling, and call budget.
17. Validate a Forge spec and store a research draft; confirm the latter remains
    non-executable.

Do not infer success from attractive charts. Match at least one displayed metric and
candidate hash to the downloaded backend artifact.

## 5. Scientific isolation checks

Review a run manifest and verify:

- train/validation/test group intersections are empty;
- HYPSO-1 pixels from one capture do not cross top-level splits;
- related OSSL layers/scans from one source site do not cross splits;
- preprocessing state is fit from training rows only;
- all baselines use the persisted split;
- the selected candidate and stopping decision use no test results;
- the test evaluation timestamp follows candidate/config freeze;
- random and perturbation seeds are persisted;
- a visible nanometer coordinate is supported by the dataset manifest.

## 6. Scientist boundary

Without a key:

```bash
env -u OPENAI_API_KEY make dev
```

The UI must say **Sample scientist report — live GPT-5.6 disabled**, show no fabricated
response ID, and still allow deterministic scientific work.

With a user-supplied key, create a proposal and verify the audit record stores the returned
model and response ID. Try an unknown experiment type, excessive trial count, out-of-range
coordinate, and code/shell parameter; each must be rejected before execution. Approving a
valid proposal must create a separate deterministic experiment and measured-result record.

## 7. Automated quality gates

```bash
make test
make check
```

`make check` covers Python lint/format/type gates and frontend lint/typecheck/production
build. CI runs those checks without downloading public datasets. Source-adapter integration
tests should use checked metadata and mocked/local byte fixtures, not network-dependent
multi-gigabyte downloads or product-visible generated data.

## 8. Adversarial checks

- Corrupt one local source copy and confirm fetch/prepare rejects it.
- Upload an unsupported extension, oversized file, missing target, NaN/Inf value,
  duplicate coordinate, or insufficient-group dataset; confirm a typed error.
- Attempt path traversal in an upload filename; confirm storage uses a sanitized generated
  name.
- Search the frontend bundle/logs for `OPENAI_API_KEY`; it must be absent.
- Disconnect the API; the frontend must show an error/retry state, not plausible metrics.
- Remove the artifact; the UI must show setup/not-ready state, not a built-in winner.
- Confirm private/raw/prepared files, databases, and exports are ignored by Git.

## Passing standard

A showcase passes only when its visible values resolve to a named real source, verified
preparation manifest, isolated split, and engine run. A polished UI with hard-coded or
generated evidence fails. A scientifically valid local result remains a virtual-sensor
candidate—not proof of manufacturability or deployment performance.
