# Third-party data

## Repository policy

EvoLens source code is redistributable under Apache-2.0. Third-party datasets are governed by
their own terms and are not included in that grant. The repository intentionally excludes:

- raw public downloads under `data/raw/`;
- prepared derivatives under `data/processed/`;
- data and evaluation caches under `data/cache/`;
- private inputs under `data/private/`;
- generated databases, run artifacts, and export bundles.

Dataset manifests, adapters, checksums, citations, and preparation recipes are source code
and metadata; they do not contain the third-party spectra themselves.

An intentionally reviewed exception is `data/showcases/`: a compact real-data derivative
may be published there only when redistribution rights, attribution/license files, source
and preparation hashes, size, and privacy have been reviewed. It remains third-party or
adapted data under its source terms; inclusion in the Git repository does not make it MIT.

## Approved sources

### HYPSO-1 Sea-Land-Cloud Labeled Dataset

- Publisher: Norwegian University of Science and Technology (NTNU), DataverseNO.
- Version used by the registry: V1.
- Persistent identifier: [doi:10.18710/ZR0MVS](https://doi.org/10.18710/ZR0MVS).
- Registered license: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
- EvoLens access: selected file downloads through the Dataverse data-file API, verified
  against the file IDs, sizes, and MD5 values published in V1 metadata.
- Citation: Alvarez Justo, Jon (2026), *HYPSO-1 Sea-Land-Cloud Labeled Dataset*,
  DataverseNO, V1, doi:10.18710/ZR0MVS.
- Related work: J. A. Justo et al., *An Open Hyperspectral Dataset with Sea-Land-Cloud
  Ground-Truth from the HYPSO-1 Satellite*, WHISPERS 2023,
  [doi:10.1109/WHISPERS61460.2023.10431177](https://doi.org/10.1109/WHISPERS61460.2023.10431177).

The data is noncommercial. Do not publish an EvoLens derivative, hosted demo, paid
service, or submission bundle containing the data without satisfying attribution,
NonCommercial, and ShareAlike conditions and confirming that the intended use qualifies.
Linking to the source is not a substitute for applying the required license to a shared
adaptation.

### Open Soil Spectral Library v1.2 / ICRAF–ISRIC component

- Compiler: Soil Spectroscopy for Global Good.
- Source documentation: [OSSL manual](https://docs.soilspectroscopy.org/).
- Archive record: [doi:10.5281/zenodo.7599269](https://doi.org/10.5281/zenodo.7599269).
- Primary citation: J. L. Safanelli et al. (2025), *Open Soil Spectral Library (OSSL):
  Building reproducible soil calibration models through open development and community
  engagement*, PLOS ONE 20(1): e0296545,
  [doi:10.1371/journal.pone.0296545](https://doi.org/10.1371/journal.pone.0296545).
- EvoLens scope: only `ICRAF.ISRIC` rows whose site and scan license fields in OSSL v1.2
  identify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with source DOI
  `10.34725/DVN/MFHA9C`.

OSSL combines independent sources with heterogeneous rights. Do not assign one blanket
license based only on the compilation landing page. The adapter retains dataset code,
source layer ID, source DOI, and applicable license metadata. A missing or conflicting
license blocks the row from the showcase. EvoLens retains both the ICRAF–ISRIC source
attribution and OSSL compilation citation.

### Indian Pines guided import

The registry includes a non-showcase guided importer for users who possess an authorized
Indian Pines source copy. EvoLens does not auto-download or redistribute the raw files
because authoritative redistribution rights are unresolved. It also does not label bands
in nanometers because exact per-band calibration is not registered.

The executable adapter expects the conventional corrected-cube and ground-truth MATLAB
files, validates their numeric/spatial contract, removes label-zero background only from
supervised samples, preserves background in the spatial target, and uses atomic spatial
blocks for splitting. Source hashes and the user's retained citation travel with the local
derivative and export.

## Local storage and deletion

`fetch` writes immutable files beneath `data/raw/<dataset>/`. General preparation writes a
new content-addressed derivative without mutating raw files. A specifically reviewed public
derivative may be copied to `data/showcases/` with its preprocessing manifest and source
license; unreviewed/user derivatives remain under ignored local paths. A showcase run
writes metrics and artifacts outside the source tree.

Users may remove a local dataset by deleting its exact dataset-specific raw, processed,
cache, and artifact directories after stopping EvoLens. Verify the target path first;
never use a broad recursive delete against `data/` or the repository root. The operation
does not withdraw upstream data or erase attribution records already exported elsewhere.

## No automatic network access

These actions must not fetch a dataset:

- `make install`;
- `make dev`;
- `make test` or `make check`;
- `docker build` or ordinary container startup;
- opening the Dataset Gallery;
- requesting a GPT proposal.

Only `dataset-fetch` performs the documented data transfer. The UI/API equivalent must
show source, size, license, and destination and require an explicit user action.

## User-provided and private data

An upload remains the user's responsibility. EvoLens validates type and shape but cannot
infer ownership, consent, export-control status, confidentiality, or a lawful basis for
processing. The local-first default does not itself make a dataset safe to use. Do not
send raw inputs to the scientist integration. Before sharing an export, review whether
aggregate metrics, sample slices, maps, or a fitted model could disclose sensitive source
information.
