# Data import guide

## Supported formats

| Format | Typical mapping |
| --- | --- |
| CSV / TSV | Rows are samples; explicitly named spectral columns |
| NPZ / NPY | Select a 2D spectral matrix or 3D cube and companion arrays |
| ENVI | Upload `.hdr` with paired `.img`, `.dat`, or `.raw` |
| HDF5 | Select a numeric dataset path |
| NetCDF | Select a variable and explicit axis order |
| MATLAB | Select numeric arrays; v7.3 is read as HDF5 |
| TIFF / GeoTIFF | Map the resulting array axes explicitly |
| zipped Zarr | Select a numeric array within the hierarchy |

The combined upload guard defaults to 250 MB. Parsing uses data-only readers and NumPy
pickle loading is disabled. Unsupported files, ambiguous mapping, missing targets,
non-finite values, invalid wavelengths, and insufficient data fail with typed errors.

## Table workflow

1. Inspect the table and review column types/preview.
2. Select at least three numeric spectral columns.
3. Select the target, optional sample ID, and group/scene column.
4. Confirm classification or regression.
5. Approve nanometer units only if the column coordinates are physically supported.

Names such as `wl_450` or `wavelength_450.5` can be detected, but detection is still shown
for approval. A group column is strongly recommended. Missing groups produce a visibly
warned random fallback and cannot support a group-isolated claim.

## Matrix and cube workflow

For a matrix, choose `samples,bands` or `bands,samples`. For a cube, choose each of
`rows,columns,bands` exactly once. Select a 1D wavelength vector and a target vector or 2D
label map. When no group vector exists for a cube, EvoLens creates deterministic spatial
block groups so neighboring pixels do not trivially cross partitions.

Background/ignored labels may be excluded from supervised fitting when declared. Retain
their meaning in provenance and spatial visualization. Do not convert an unlabeled pixel
into a negative class silently.

## Wavelength honesty

Coordinates must be finite, strictly increasing, unique, and match the spectral axis.
Choose **Use band indices** when calibration is absent. EvoLens then labels coordinates as
index-only and does not display `nm`. Exact wavelengths cannot be inferred from array
shape, file name, detector family, or a similar public dataset.

## Canonical artifact

Approved imports become a pickle-free NPZ containing `X`, `wavelengths`, `y`, optional
`groups`/`sample_ids`, optional `cube`/`spatial_target`, and JSON provenance. The API stores
a checksum and mapping manifest. This local artifact is ignored by Git.

## Troubleshooting

- **Ambiguous axes:** inspect the dimensions and enter the actual semantic order.
- **ENVI pair missing:** upload header and binary together with matching stems.
- **Target mismatch:** target length must equal samples, or a label map must match rows × columns.
- **Too few groups:** collect/declare a defensible grouping unit; do not duplicate group IDs.
- **Non-finite values:** correct the upstream preparation and document any imputation plan.
