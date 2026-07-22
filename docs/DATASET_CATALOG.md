# Dataset catalog

## Registry contract

EvoLens has no generated product dataset and does not bundle raw third-party data. The
catalog is backed by versioned JSON manifests in `datasets/manifests/`. A registry entry
is not merely a download URL: it declares source/version, expected files and checksums,
rights, citation, task, target/classes, groups, spectral coordinate status, preparation
version, and public-reference eligibility.

The local readiness states are:

| State | Meaning |
| --- | --- |
| Registered | A reviewable manifest exists; no local data is implied. |
| Fetched | All expected source files exist locally and pass verification. |
| Prepared | A deterministic derivative and provenance manifest exist locally. |
| Reference-ready | A completed engine run points to that prepared manifest and contains no untraceable metric. |

The Dataset Gallery must report the actual local state. It cannot silently substitute a
fixture, generated array, or different dataset when a source is unavailable.

## Verified public reference datasets

### HYPSO-1 Sea–Land–Cloud

| Field | Registered value |
| --- | --- |
| EvoLens ID | `hypso1-sea-land-cloud` |
| Manifest | `datasets/manifests/hypso1_sea_land_cloud_v1.json` |
| Version | DataverseNO V1 |
| Task | Three-class pixel classification: sea, land, cloud |
| Domain | Satellite hyperspectral Earth/ocean observation |
| Source | [NTNU DataverseNO record](https://doi.org/10.18710/ZR0MVS) |
| Source scope | 179 scenes in the reformatted archive; 38 labeled scenes |
| EvoLens scope | Five explicitly named labeled captures; never described as the full archive |
| Source format | Compressed netCDF4/HDF5 L1A scenes plus binary label rasters |
| Bands | 120 in the registered source representation |
| Prepared reference | 8,400 sampled labeled pixels, 5 scene groups, 112 retained bands |
| Prepared coordinate range | 404.637–801.959 nm from the pinned calibration output |
| Coordinates | Verified sensor calibration required before displaying nanometers |
| Top-level group | Capture/scene identifier |
| Split | Complete scene holdout |
| Registered fetch | Approximately 455 MB for the selected source files |
| Rights | CC BY-NC-SA 4.0; attribution, noncommercial, ShareAlike |
| Hardware-readiness grade | B: verified calibration path, still a virtual design |

The official record states that the reformatted archive contains 179 calibrated
hyperspectral images, with pixel labels for 38, and that raw L1A data is stored in
compressed netCDF4/HDF5. The related publication describes the original release and
classification task. EvoLens records the selected file IDs, sizes, and Dataverse MD5s in
the manifest.

Scientific cautions:

- Five scenes are enough for an auditable product path, not a broad deployment claim.
- Labels were supplied by the dataset authors; EvoLens does not present them as newly
  collected ground truth.
- Scene isolation is mandatory. Random pixel splitting would materially overstate
  generalization and is prohibited.
- Conversion from L1A to radiance must use a pinned calibration implementation and record
  its version/resources.

### Open Soil Spectral Library — ICRAF–ISRIC VisNIR

| Field | Registered value |
| --- | --- |
| EvoLens ID | `ossl-icraf-isric-visnir` |
| Manifest | `datasets/manifests/ossl_icraf_isric_visnir_v1_2.json` |
| Version | OSSL v1.2 source tables |
| Task | Regression: soil organic carbon, weight percent |
| Target | `oc_usda.c729_w.pct` |
| Domain | Laboratory soil VisNIR reflectance spectroscopy |
| Sources | [OSSL manual](https://docs.soilspectroscopy.org/), [v1.2 archive](https://doi.org/10.5281/zenodo.7599269) |
| EvoLens scope | Only records whose source component is `ICRAF.ISRIC` |
| Source format | Gzip-compressed wide CSV tables for spectra, laboratory results, and sites |
| Bands | 1,076 exact wavelength columns in the registered VisNIR table |
| Prepared reference | 1,979 complete samples in 670 source-site groups |
| Coordinate range | 350–2,500 nm |
| Coordinates | Exact per-band nanometer columns |
| Group | Source site/location identity; related layers remain together |
| Split | Grouped train/validation/test |
| Registered fetch | Approximately 198.2 MB for three official tables |
| Rights | Selected component's site and scan license fields identify CC BY 4.0 |
| Hardware-readiness grade | A: exact spectral grid; still requires hardware validation |

OSSL is a heterogeneous compilation. Its sources do not become uniformly licensed merely
because they share one table. The adapter filters to `ICRAF.ISRIC`, checks both site and
scan source-license fields, and retains source DOI and OSSL citations. Missing or
conflicting rights metadata must fail preparation.

The current preprocessing manifest records 1,979 complete target/spectrum rows across 670
source-site groups after deterministic filtering and a maximum of three layers per site.
Those counts describe the prepared EvoLens derivative, not the whole OSSL compilation.

Scientific cautions:

- The filtered component is not representative of all OSSL geographies, instruments, or
  soil-property distributions.
- Only complete, finite reflectance/target rows enter the prepared derivative; exclusion
  counts are part of provenance.
- Multiple scans or layers connected to one location must not cross partitions.
- Organic-carbon units and any transformations must be visible in metrics and exports.

## Guided-import dataset

### Indian Pines AVIRIS

`indian-pines` is registered as a guided local import, not a bundled public reference. Authoritative
raw redistribution terms and per-band wavelength calibration are not sufficiently clear
in the registered source. EvoLens therefore does not auto-download or bundle it and shows
candidate channels as band indices. It remains useful for users who already have an
authorized source copy and retain its citation.

Place `Indian_pines_corrected.mat` and `Indian_pines_gt.mat` in
`data/raw/indian-pines/`, then run:

```bash
make dataset-prepare DATASET=indian-pines
```

The adapter verifies numeric shapes, retains zero-valued background only for spatial
rendering, groups labeled pixels by spatial block, records both source hashes, and writes
the ignored local derivative to `data/processed/indian-pines-v1.npz`.

## Commands

Install first so the pinned environment exists:

```bash
make install
make dataset-list
```

Then choose one exact ID:

```bash
make dataset-fetch DATASET=hypso1-sea-land-cloud
make dataset-prepare DATASET=hypso1-sea-land-cloud
make showcase-build DATASET=hypso1-sea-land-cloud
```

or:

```bash
make dataset-fetch DATASET=ossl-icraf-isric-visnir
make dataset-prepare DATASET=ossl-icraf-isric-visnir
make showcase-build DATASET=ossl-icraf-isric-visnir
```

Equivalent direct commands are:

```bash
.venv/bin/python scripts/datasets.py list
.venv/bin/python scripts/datasets.py fetch --dataset <id>
.venv/bin/python scripts/datasets.py prepare --dataset <id>
.venv/bin/python scripts/datasets.py showcase --dataset <id>
```

Downloads are user-initiated and may be slow. A checksum mismatch or changed source
version stops the command and requires manifest review; it is never accepted automatically.

## Adding a dataset

A new catalog entry must supply:

1. an authoritative stable source and exact version;
2. reviewed rights for download, local use, derivative generation, and redistribution;
3. expected files, sizes, and checksums or a documented stronger verification method;
4. target definition with units/class mapping;
5. a defensible independent grouping key and split strategy;
6. exact spectral coordinates or an explicit `band_index_only` status;
7. a deterministic adapter and preparation manifest;
8. tests for corruption, filtering, group isolation, and repeated preparation;
9. a source-specific limitations statement and required citation.

Showcase eligibility is a scientific/review decision, not a boolean added to bypass these
requirements.
