# Submission checklist

## Repository and release

- [ ] `make release-check` passes on the final clean commit.
- [ ] `make release-package` report is reviewed but remains untracked.
- [ ] GitHub description, topics, social preview, visibility, and v0.1.0 release are set.
- [ ] CI passes without `OPENAI_API_KEY`.
- [ ] Software and dataset licenses remain separate.
- [ ] No private path, key, database, private spectrum, log, or export is tracked or in
  public `main` history.

## Hosted product

- [ ] Railway API and web services are healthy.
- [ ] API volume is mounted at `/data` and survives restart.
- [ ] CORS allows only the deployed web HTTPS origin.
- [ ] Canonical references, uploads, project mutation, arbitrary jobs, and API docs are
  inaccessible anonymously.
- [ ] Offline Scientist is labeled correctly.
- [ ] One live GPT call succeeds after adding the server-side key; the browser contains no
  key and the session budget returns 429 after its limit.
- [ ] HYPSO noncommercial/ShareAlike eligibility is confirmed for the hosted use.

## Story and media

- [ ] Description distinguishes virtual sensor, trained model, and physical hardware.
- [ ] Validation and held-out metrics are both visible.
- [ ] Fragile status and domain-shift limitations are stated.
- [ ] Video stays under three minutes and does not depend on live training.
- [ ] Browser overlays, personal tabs, paths, keys, and account details are hidden.
- [ ] Screenshot captions and alt text match the actual UI.

## Final Codex step

- [ ] Tests pass, repository is clean, deployment works or is fully documented, and the
  video route has been rehearsed.
- [ ] Only then run `/feedback` in the primary Codex task. Do not invent or prefill a
  Session ID.
