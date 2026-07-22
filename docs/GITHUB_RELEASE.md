# GitHub release record

EvoLens is published at <https://github.com/Hetul803/EvoLens>. The hosted reference web
application is <https://evolens-web-production.up.railway.app>, and its browser-facing API
is <https://evolens-api-production.up.railway.app>. `config/public_release.json` is the
central machine-readable record for these URLs.

## 1. Repository identity

Configure and verify the existing public remote:

```bash
git remote set-url origin https://github.com/Hetul803/EvoLens.git
git remote -v
git ls-remote origin
```

## 2. Verify public URLs

Confirm that the repository, web, and API values in `config/public_release.json` match the
resources above. No manual source edit is required for the current deployment.

Run the public gate again after changing URLs:

```bash
make release-check
```

## 3. Push reviewed history

Inspect the exact commits and the absence of a remote surprise:

```bash
git status --short
git log --oneline --decorate --graph --all
git remote -v
```

Push only after those checks are correct:

```bash
git push -u origin main
git push origin v0.1.0
```

If branch protection requires a pull request, push a `codex/public-release` branch instead
and merge it through the normal review path. Never force-push an existing public branch
without explicit authorization.

## 4. Configure GitHub

In repository settings:

1. Set the description to: `Design and verify compact task-specific virtual spectral sensors.`
2. Add topics such as `hyperspectral`, `spectroscopy`, `sensor-design`, `scientific-ml`,
   `fastapi`, and `nextjs`.
3. Set the social preview to `docs/assets/social-preview.png`.
4. Enable Issues, private vulnerability reporting, Dependabot alerts, and secret scanning
   where the account supports them.
5. Protect `main` with the `CI / release-gate` workflow or the corresponding required jobs.
6. Create the `v0.1.0` GitHub release from `RELEASE_NOTES_v0.1.0.md` and attach the output
   of `make release-package` if desired.

## 5. Deploy the reference experience

Follow `docs/DEPLOYMENT.md` for the two Railway services. The public deployment must remain
`hosted_reference`; `local_full` must not be exposed anonymously. Once both domains are
known, set the API's strict web origin and the web service's public API base URL to the exact
HTTPS values, redeploy, run the documented smoke tests, and update
`config/public_release.json`.
