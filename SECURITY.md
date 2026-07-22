# Security policy

## Supported version

Security fixes target the latest `main` release and the newest published `v0.1.x` patch.
EvoLens is pre-1.0; older snapshots may not receive backports.

## Report privately

Use the repository's **Security → Advisories → New draft security advisory** flow. Do not
open a public issue for credential exposure, path traversal, unsafe file access, canonical
reference mutation, dependency compromise, cross-project data access, or GPT cost abuse.
Do not attach private spectra, database files, keys, or raw request logs.

Include the affected commit, deployment mode, route, minimal reproduction using public or
shape-only data, and likely impact. The owner will acknowledge the report, reproduce it,
and coordinate disclosure. There is no bug-bounty commitment.

## Deployment boundary

`local_full` is a trusted single-user mode with uploads, projects, training, inference,
and complete expert controls. Do not expose it anonymously. `hosted_reference` is the only
public mode: it serves immutable named references, a bounded context-only GPT workflow,
and safe exports while blocking uploads, mutations, arbitrary jobs, server paths, and API
docs by default.

Store `OPENAI_API_KEY` only in the API service's secret manager. Never use a
`NEXT_PUBLIC_*` key variable. Use exact HTTPS origins, explicit trusted hosts, and a
persistent `/data` volume. Read [Deployment](docs/DEPLOYMENT.md) before exposing a service.

## Private-data policy

Private inputs stay in ignored local runtime directories. EvoLens does not claim that a
local application is automatically compliant with a particular privacy, health, export,
or research-governance regime; the operator remains responsible for lawful use, access
control, retention, backup, and deletion.
