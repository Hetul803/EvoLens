# Independent verification

This path lets a reviewer verify that EvoLens calculations, rather than browser text or a
language model, produce the sensor candidates and evidence.

## Fast verification

```bash
cp .env.example .env
make install
make dataset-list
make start
make status
```

Open `http://127.0.0.1:3000`, choose a named public reference, and confirm the UI reports
the dataset version, source, license, grouping unit, artifact hash, selected virtual
sensor, validation metric, sealed held-out metric, baselines, and robustness result.
Download the reference export and match its candidate hash and metrics to the API record.

## Reproduce an experiment

OSSL is the rights-portable lane; HYPSO adds image evidence but carries NonCommercial and
ShareAlike obligations.

```bash
make dataset-fetch DATASET=ossl-icraf-isric-visnir
make dataset-prepare DATASET=ossl-icraf-isric-visnir
make reference-build DATASET=ossl-icraf-isric-visnir
```

The fetch verifies registered source metadata. Preparation records input hashes, filters,
counts, target units, grouping semantics, wavelength status, and output hash. The reference
build records seeds, configuration, engine version, candidate genome, validation-only
selection, and the subsequent held-out evaluation.

## Scientific checks

- Train, validation, and test group intersections are empty.
- HYPSO pixels from one capture do not cross top-level splits.
- Related OSSL layers from one site remain together.
- Preprocessing is fitted on training records only.
- Candidates and stopping decisions never see held-out test values.
- Baselines reuse the identical split and estimator protocol.
- Nanometer labels appear only for verified coordinates.
- Verification reports fragility instead of promoting a weak candidate.
- GPT receives compact aggregate evidence, proposes only a typed experiment, and cannot
  create measured results.

## Automated gates

```bash
make test
make check
make release-check
```

No OpenAI key or public-data download is required. Corrupting a source hash, requesting an
unknown experiment, uploading an unsupported file, or trying to mutate hosted canonical
references must fail closed.
