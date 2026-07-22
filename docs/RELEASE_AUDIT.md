# Public release audit

Audit date: 2026-07-21. Scope: the tracked tree, public `main` history, release assets,
runtime boundaries, dependency manifests, data rights, and deployment configuration.

## Executive result

The public `main` history contains no OpenAI key, credential, private spectra, SQLite
database, local logs, upload, export bundle, Python environment, `node_modules`, build
cache, or browser profile. Two compact real-public-data derivatives are intentionally
tracked; their rights and hashes are documented in `DATA_LICENSES.md`. EvoLens source is
Apache-2.0, while dataset content and measured derivative evidence retain their upstream
terms.

The audit found personal absolute filesystem paths in older artifact blobs. The 16 public
commit boundaries were preserved while the affected blobs were replaced with byte-for-byte
equivalent records using repository-relative paths. This was a privacy-only history
rewrite: measured arrays, metrics, configuration, hashes other than the rewritten JSON
blob hashes, and scientific behavior were not regenerated or altered. Re-cloning to an
unrelated path is covered by the release smoke test.

## Repository inventory at audit start

- Branch: `main`; no Git remote configured.
- Original public history: 16 commits.
- Tracked files: 154; tracked working-tree bytes: 13,728,273 before release additions.
- Loose local Git objects: 24.90 MiB before final packing.
- Largest tracked files: OSSL prepared NPZ 7,052,461 bytes; HYPSO prepared NPZ 3,987,345
  bytes; HYPSO measured result JSON 1,021,146 bytes; frontend lockfile 214,837 bytes.
- Git author metadata contains `hetul patel <hetul803@gmail.com>`. GitHub exposes author
  metadata on published commits. The owner should decide whether that address is acceptable
  or configure a GitHub `noreply` address for future commits.

## Findings and dispositions

| Area | Finding | Disposition |
| --- | --- | --- |
| Secrets | No key-shaped OpenAI secret or populated `OPENAI_API_KEY` assignment in public `main` | `.env` remains ignored; examples contain an empty key; CI and release checks scan source and history |
| Historical paths | Older HYPSO and OSSL measured-result JSON blobs contained a developer home path | Rewritten to repository-relative `data/showcases/...` paths while preserving commit topology |
| Private data | No private spectrum, unpublished thesis result, or user upload identified | Private/raw/processed/cache paths remain ignored; public derivatives are named, licensed real datasets |
| Databases and runtime | No tracked SQLite, WAL, log, PID, temporary job, or export | `.gitignore` covers `.evolens/`, `*.db*`, exports, temporary artifacts, environments, caches, and frontend build output |
| Large files | Two NPZ derivatives and two result JSONs dominate repository size | Retained intentionally because they are reproducible reference evidence; exact hashes and governing rights documented |
| Dataset rights | MIT wording incorrectly risked implying one grant across software and data | Software moved to Apache-2.0; `DATA_LICENSES.md`, notices, and artifact-level attribution separate all data terms |
| Local assumptions | Prior documentation and artifacts used legacy variable names and local-only deployment language | Runtime now uses central deployment settings; README and deployment guide document exact local and hosted modes |
| Production boundary | Original API exposed the complete local surface if placed on a public host | `hosted_reference` fails closed to immutable references, bounded GPT context, and safe exports; all mutations/uploads/jobs/docs are blocked by default |
| Dependency reproducibility | Python dependencies were bounded but not fully resolved | `requirements.lock` records exact production versions; Node already uses an integrity-pinned lockfile |
| Stale public docs | Competition-specific testing copy lived among product documentation | Replaced with ordinary independent-verification and separate `submission/` material |

## History audit method

The scan enumerated every blob reachable from public `main`, inspected text for home paths,
credential patterns, `.env` values, database names, private-data markers, and high-entropy
key prefixes, then compared affected blob versions after rewriting. High-confidence secret
patterns were absent. Binary public derivatives were checked by path, size, manifest,
license, and SHA-256 rather than treated as opaque software.

The original pre-rewrite repository was retained temporarily outside the workspace for
recovery while validation was in progress. It is not part of the repository or public
history. A local `refs/original/...` recovery ref is deleted and unreachable objects are
pruned before release handoff. Codex-local checkpoint refs are not part of `main` and are
not included by a normal `git push origin main`.

## Ignore-policy coverage

`.gitignore` excludes `.env` variants except `.env.example`, Python environments and
caches, `node_modules`, `.next`, TypeScript build info, runtime SQLite/WAL files, private
and raw/prepared/cache data, exports, temporary run artifacts, editor state, and OS files.
Docker context exclusions additionally omit Git metadata, secrets, runtime state, caches,
raw/private data, and documentation captures not needed by the service images.

## Residual release warnings

1. HYPSO material is NonCommercial and ShareAlike. Confirm the hosted use qualifies and
   retain its notice; omit it from a commercial deployment without separate permission.
2. Indian Pines rights remain unclear, so it is guided import only.
3. The tracked author email is public metadata once pushed.
4. Live GPT cannot be exercised without a user-supplied server-side key; offline behavior
   is fully testable and is the CI default.
5. A repository URL and hosted application domain do not exist yet; README uses one
   central placeholder and deployment instructions identify the exact values to replace.

## Release gate

`make release-check` repeats tracked-tree privacy, secret, absolute-path, license,
documentation-link, scientific artifact, backend, static, frontend, browser, environment,
deployment-config, and Docker checks. `make release-package` writes an ignored report with
the current commit, results, hashes, deployment status, and warnings.
