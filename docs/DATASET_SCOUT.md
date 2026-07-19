# Dataset Scout

Dataset Scout is a conservative discovery workflow inside Data Lab. GPT-5.6 may structure a
user's goal into phenomenon, target, task, geometry, sample unit, wavelength needs, ground
truth, environment, deployment, grouping, search terms, and unresolved questions. The user
edits that specification before any search.

Deterministic connectors query the public DataCite REST API and NASA Earthdata CMR collection
API. One connector failure does not invalidate results from another source. EvoLens does not
scrape search-result pages, download files, or add datasets to the curated gallery
automatically. DataCite documents its public API at <https://support.datacite.org/docs/api>;
NASA documents CMR search at
<https://cmr.earthdata.nasa.gov/search/site/docs/search/api.html>.

Compatibility components cover target/labels, geometry, wavelength coverage, ground truth,
group structure, rights, and adapter readiness. Unresolved provenance, license, wavelength
metadata, target, geometry, ground truth, or grouping are hard rejections. A commercial goal
also hard-rejects prohibited or unclear commercial rights. Discoverable, downloadable,
redistributable, and usable remain separate states.

Repository metadata is discovery evidence, not proof that files can be modeled. Supported
curated datasets may be attached only when locally prepared and validated. External results
remain metadata-only or guided-declarative-import candidates until file inspection verifies
checksums, coordinates, labels, geometry, grouping, and rights. If nothing is usable, EvoLens
returns a collection plan and explicitly does not invent sensor channels.
