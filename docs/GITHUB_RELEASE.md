# GitHub release checklist

EvoLens is prepared for a first public source release, but this local repository has no
Git remote and no authenticated publishing destination. Do not guess the account, owner,
repository slug, or Railway domain. Replace the three URL placeholders in
`config/public_release.json` only after those resources exist.

## 1. Create the repository

Create an empty GitHub repository named `EvoLens` in the intended personal or organization
account. Do not initialize it with a README, license, or `.gitignore`; those files already
exist here.

Then configure and verify the remote:

```bash
git remote add origin https://github.com/OWNER/EvoLens.git
git remote -v
git ls-remote origin
```

Use the actual owner in place of `OWNER`. If a remote already exists, inspect it before
changing anything.

## 2. Replace public URLs

Update `config/public_release.json` with the actual GitHub repository URL. After Railway is
deployed, replace its web and API placeholders as well. Update the README CI badge to the
absolute repository badge URL only if the relative badge does not resolve after the first
push.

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
