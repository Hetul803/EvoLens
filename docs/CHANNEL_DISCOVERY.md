# Channel discovery

EvoLens exposes multiple independent routes to candidate virtual spectral channels.

| Method | Evidence used | Role |
| --- | --- | --- |
| NSGA-II Gaussian | Train + validation | Multi-objective evolutionary search |
| Sequential forward/backward | Validation | Greedy wrappers |
| Mutual information | Training | Filter ranking |
| Sparse linear | Training | Embedded ranking |
| PLS VIP | Training | Latent-variable ranking |
| Permutation importance | Validation | Fitted feature importance |
| Recursive feature elimination | Training | Wrapper ranking |
| Random search | Validation | Seeded stochastic baseline |
| Bayesian Gaussian surrogate | Validation | Bounded surrogate search |
| Differentiable Gaussian | Train + validation | End-to-end constrained channel layer |

Every independent endpoint returns `test_metrics: null`. Compare routes on validation,
resource cost, stability, and engineering constraints—not on test outcomes.

## Differentiable channel parameterization

The Gaussian layer learns center, FWHM, and exposure. Centers are ordered by a gap-softmax
parameterization, so they cannot cross and retain a declared minimum separation. Widths
remain within declared bounds. Exposure is positive and normalized. The loss includes
overlap and forbidden-region penalties. This is a differentiable virtual response model,
not a filter-stack design.

## Reading a candidate

Record the source band or continuous center, width, exposure, seed, split identity, method,
validation metric, and trace/history. Similar centers from different methods can increase
confidence in an informative region, but do not prove physical detectability or transfer.

## Fair comparisons

- Use the same mapped dataset, task, grouping, split seed, and primary metric.
- Give stochastic methods explicit budgets and seeds.
- Include random and evenly spaced baselines.
- Re-run across seeds and inspect channel stability.
- Keep the held-out test closed until a single final design/model contract is frozen.

The established NSGA-II arena also reports overlap/manufacturability proxies, robustness,
lineage, and baselines. The independent routes are intentionally not disguised as one
optimizer because they have different assumptions and failure modes.
