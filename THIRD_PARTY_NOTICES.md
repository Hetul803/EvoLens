# Third-party notices

EvoLens software is licensed under Apache-2.0. That license covers the original source
and documentation in this repository; it does not relicense datasets, prepared dataset
derivatives, measured reference artifacts, screenshots containing dataset evidence, or
third-party packages.

## Runtime and development packages

Python and JavaScript packages retain their own licenses. Exact Python production
versions are recorded in `requirements.lock`; exact JavaScript versions and integrity
hashes are recorded in `apps/web/package-lock.json`. Before redistribution, review the
license metadata produced by:

```bash
.venv/bin/python -m pip list
npm --prefix apps/web ls --all
```

The direct dependencies are predominantly permissively licensed, but the lockfiles—not
this summary—are the source of truth for the release dependency graph. EvoLens does not
copy dependency source into the repository.

## Public scientific sources

- **HYPSO-1 Sea–Land–Cloud:** NTNU / DataverseNO V1,
  [doi:10.18710/ZR0MVS](https://doi.org/10.18710/ZR0MVS), CC BY-NC-SA 4.0.
- **OSSL v1.2, ICRAF–ISRIC component:** Soil Spectroscopy for Global Good, ICRAF, and
  ISRIC; OSSL archive [doi:10.5281/zenodo.7599269](https://doi.org/10.5281/zenodo.7599269),
  selected source component CC BY 4.0 with attribution.
- **Indian Pines:** guided local import only. Redistribution and commercial-use status
  are unresolved, so no raw or processed Indian Pines data is included.

The complete rights table, redistribution decision, citations, and artifact checksums
are in [DATA_LICENSES.md](DATA_LICENSES.md) and
[Data rights and attribution](docs/DATA_RIGHTS_AND_ATTRIBUTION.md).

## OpenAI

The optional GPT-5.6 Scientist integration uses the OpenAI API. The OpenAI SDK is a
dependency; model output is not a measured result and remains subject to the applicable
OpenAI terms. API credentials are supplied only through the server environment and are
never included in the browser bundle or repository.

## Documentation images

Images in `docs/assets/` are EvoLens interface captures. When a capture visualizes a
public reference dataset, the dataset attribution and license continue to apply to the
scientific content shown. `docs/assets/social-preview.png` is composed from the EvoLens UI
and measured public reference evidence; it contains no invented chart.
