# Dataset and reference-artifact licenses

This file records the release decision for data integrated with EvoLens. It is not legal
advice. Verify the exact upstream version and intended use before redistribution or
commercial deployment. Apache-2.0 applies to EvoLens software only.

| Dataset / material | Version and source | License | Commercial use | Repository content | Redistribution decision |
| --- | --- | --- | --- | --- | --- |
| HYPSO-1 Sea–Land–Cloud | DataverseNO V1, NTNU, [doi:10.18710/ZR0MVS](https://doi.org/10.18710/ZR0MVS) | CC BY-NC-SA 4.0 | Prohibited by the NonCommercial term | Manifest, compact prepared derivative, preparation record, measured reference result, license notice | Publish only with attribution, change notice, NonCommercial use, and ShareAlike; do not use the HYPSO material in a commercial hosted service |
| OSSL ICRAF–ISRIC VisNIR | OSSL v1.2; archive [doi:10.5281/zenodo.7599269](https://doi.org/10.5281/zenodo.7599269); component source DOI `10.34725/DVN/MFHA9C` | CC BY 4.0 for the rights-filtered `ICRAF.ISRIC` component | Permitted with attribution | Manifest, compact prepared derivative, preparation record, measured reference result | Publish with OSSL and ICRAF–ISRIC attribution; do not imply all OSSL components have the same license |
| Indian Pines AVIRIS | User-supplied conventional benchmark files; authoritative redistribution terms not established | Unclear | Unclear | Adapter metadata only; no raw data, derivative, screenshot, or result | Guided local import only; user records source checksums and retained citation |
| User/private data | User-selected | User-controlled | User-controlled | Excluded by Git policy | Local-full mode only unless the data controller establishes a separate lawful deployment process |

## Committed reference artifacts

The repository intentionally contains two compact, real-data derivatives and their
measured results. They are not generated substitutes and are not Apache-2.0 software.

| File | SHA-256 | Governing terms |
| --- | --- | --- |
| `data/showcases/hypso1-sea-land-cloud-v1.npz` | `84a949c2966094312ab34246249947b598ce21d61f17aa0c77236557a58bc2e5` | CC BY-NC-SA 4.0 |
| `data/showcases/hypso1-sea-land-cloud-v1.preprocessing.json` | `348bfa82fe18456f3bb824a8ef2ffc877f936187a53ffc14640a61959bf71b02` | HYPSO attribution plus EvoLens preparation metadata |
| `data/showcases/hypso1-sea-land-cloud-showcase.json` | `ea153e6502daee4e4530c7a9e4480ef80fb84c13019c14d729cf6dde5d4d9f89` | Measured derivative evidence; retain HYPSO CC BY-NC-SA terms and EvoLens provenance |
| `data/showcases/ossl-icraf-isric-visnir-v1.npz` | `3c85b8a38074a902101110fbbc809f8d0dddd91ddced2166e95bef7d9cadeb8a` | CC BY 4.0 |
| `data/showcases/ossl-icraf-isric-visnir-v1.preprocessing.json` | `6521ed98370778f998ed7730330f4ef3d26926d525d9b4f968abcd12ef6cb27f` | OSSL / ICRAF–ISRIC attribution plus EvoLens preparation metadata |
| `data/showcases/ossl-icraf-isric-visnir-showcase.json` | `e144bab04670a54ff665d25bf583ab7b53fa9e2af0016dc603c4f04bf19090bb` | Measured derivative evidence; retain CC BY attribution and EvoLens provenance |

Raw upstream files are not committed. `make dataset-fetch` downloads exact registered
files only after an explicit user action and verifies the published metadata. Preparation
is deterministic:

```bash
make dataset-fetch DATASET=hypso1-sea-land-cloud
make dataset-prepare DATASET=hypso1-sea-land-cloud
make reference-build DATASET=hypso1-sea-land-cloud

make dataset-fetch DATASET=ossl-icraf-isric-visnir
make dataset-prepare DATASET=ossl-icraf-isric-visnir
make reference-build DATASET=ossl-icraf-isric-visnir
```

## Required attribution

**HYPSO-1:** Alvarez Justo, Jon (2026), *HYPSO-1 Sea-Land-Cloud Labeled
Dataset*, DataverseNO V1, doi:10.18710/ZR0MVS, CC BY-NC-SA 4.0. EvoLens uses a documented
five-scene selection and deterministic preparation; it does not represent that selection
as the full archive.

**OSSL / ICRAF–ISRIC:** ICRAF–ISRIC Soil Spectral Library measurements accessed through
OSSL v1.2; source DOI 10.34725/DVN/MFHA9C, CC BY 4.0. Cite Safanelli et al. (2025),
*Open Soil Spectral Library (OSSL)*, PLOS ONE 20(1):e0296545,
doi:10.1371/journal.pone.0296545.

## Hosted deployment boundary

The included HYPSO reference can be hosted only where the use satisfies CC BY-NC-SA
4.0. A commercial deployment should omit that artifact or obtain separate permission.
The OSSL reference remains subject to attribution. Railway configuration does not decide
license eligibility; the deployer does.
