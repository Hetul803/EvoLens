# Data rights and attribution

This document is an engineering checklist, not legal advice. Verify current upstream
terms and the planned use before downloading, adapting, hosting, or redistributing data.

## Separate licenses

| Material | Governing terms |
| --- | --- |
| EvoLens source and original documentation | Repository `LICENSE` (Apache-2.0) |
| HYPSO-1 source and adaptations | Dataset record: CC BY-NC-SA 4.0 |
| Selected OSSL `ICRAF.ISRIC` records | OSSL v1.2 site and scan source fields: CC BY 4.0; attribution required |
| Other OSSL components | Their own per-source terms; not automatically approved |
| User/private datasets | Terms supplied by the user/data controller |
| GPT output and API use | Applicable OpenAI service terms and user agreement |

The Apache-2.0 license does not relicense any dataset, source label, preview, prepared derivative,
or fitted artifact containing protected data.

## HYPSO-1 obligations

The registered DataverseNO V1 record displays CC BY-NC-SA 4.0. A redistributed source or
adaptation must:

1. give appropriate credit, provide the license link, and indicate changes;
2. be used only for a purpose permitted by the NonCommercial restriction;
3. apply the same license to shared adaptations;
4. avoid additional legal or technical restrictions that prevent license rights.

Recommended attribution:

> HYPSO-1 data: Alvarez Justo et al., NTNU, *HYPSO-1 Sea-Land-Cloud Labeled Dataset*,
> DataverseNO V1, doi:10.18710/ZR0MVS, CC BY-NC-SA 4.0. Prepared by EvoLens; preprocessing
> and selected files are identified in the accompanying provenance manifest.

Also cite the related publication listed in `THIRD_PARTY_DATA.md` when reporting scientific
results. Record every selected Dataverse file ID and checksum. Do not present source labels
as annotations created by EvoLens.

## OSSL / ICRAF–ISRIC obligations

OSSL is an aggregation, so rights are evaluated at the source-component level. The
adapter accepts only `ICRAF.ISRIC` rows whose site and scan license title/URL identify
CC BY 4.0 and whose source DOI is `10.34725/DVN/MFHA9C`. It retains source layer IDs and
rights fields. If the join is missing, non-unique, or contradicts the rights filter, that
row is excluded and the count is reported.

Recommended scientific attribution:

> ICRAF–ISRIC VisNIR spectra and measurements accessed through OSSL v1.2; source DOI
> 10.34725/DVN/MFHA9C, CC BY 4.0. OSSL: Safanelli et al. (2025), PLOS ONE
> 20(1):e0296545, doi:10.1371/journal.pone.0296545. Preparation details are listed in the
> accompanying provenance manifest.

Do not assign one license to all OSSL data. Do not remove `dataset.code_ascii_txt`, source DOI, license,
or layer/site identifiers before the preparation manifest has captured them.

## Required provenance record

Every prepared derivative and reference artifact must include:

- EvoLens dataset ID and manifest version/hash;
- official source URL and persistent identifier;
- retrieved timestamp and exact file names/IDs;
- publisher checksum plus locally computed SHA-256;
- license name/reference and component-level rights decision;
- citation and attribution text;
- adapter/preparation version and code commit;
- all filters, joins, invalid-row exclusions, sampling rules, and resulting counts;
- task, target/classes, units, group definition, and coordinate status;
- output content hashes.

The exact committed-artifact decisions and release checksums are maintained in
[`DATA_LICENSES.md`](../DATA_LICENSES.md).

Exports include this record or a lossless reference to it. A screenshot or metric table
without a run/source manifest is not acceptable showcase evidence.

## Redistribution decision checklist

Before sharing data, an artifact, a container image, or a hosted demo:

- identify whether it contains raw values, labels, previews, predictions tied to source
  geography, a fitted model, or only aggregate metrics;
- re-open the exact upstream version's terms rather than relying on memory;
- confirm the intended use satisfies noncommercial or other field-of-use restrictions;
- include required notices, source citations, license text/link, and change statements;
- apply ShareAlike where required and do not impose incompatible downstream terms;
- verify component-level rights for every OSSL record included;
- avoid committing or baking third-party data into a generally distributed image;
- record the review date and reviewer in the release evidence.

If rights remain unclear, distribute the adapter and reproduction instructions—not the
data or derivative—and require the recipient to fetch from the official source.

## Source changes

A new upstream version, changed checksum, new license, moved file, or modified calibration
resource requires manifest review. The downloader fails closed instead of following a
redirect to unreviewed content or replacing a checksum. Old run manifests retain their
historical source/version record and are never silently relabeled as current.
