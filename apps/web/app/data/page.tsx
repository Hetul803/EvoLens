"use client";

import Link from "next/link";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, EmptyState, LoadingDots, Notice, SectionHeading } from "@/components/ui";
import { labJson, labUpload, readableError } from "@/lib/lab-api";

type ArrayDescriptor = {
  key: string;
  source: string;
  shape: number[];
  dtype: string;
  ndim: number;
  numeric: boolean;
  suggested_axes?: string[];
  axis_mapping_ambiguous: boolean;
  preview: unknown[];
};
type TableDescriptor = {
  source: string;
  rows: number;
  columns: string[];
  detected_spectral_columns: Array<{ column: string; wavelength: number }>;
  preview: Array<Record<string, unknown>>;
};
type Inspection = {
  id: string;
  arrays: ArrayDescriptor[];
  tables: TableDescriptor[];
  warnings: string[];
  ambiguous_axes: boolean;
  files: string[];
};
type MappingResult = {
  id: string;
  status: string;
  samples: number;
  bands: number;
  groups?: number;
  wavelength_min: number;
  wavelength_max: number;
  wavelength_metadata: { can_display_nm: boolean; status: string };
  target_distribution: Array<{ value: string; count: number }>;
  warnings: string[];
};

type PublicDataset = {
  id: string;
  name: string;
  description?: string;
  task_type: "classification" | "regression";
  target?: string;
  license?: string;
  commercial_use_status?: string;
  installed: boolean;
  number_of_bands?: number;
  samples?: number;
  bands?: number;
  wavelength_min?: number;
  wavelength_max?: number;
  availability: {
    status: string;
    ready: boolean;
    explanation: string;
    recovery_action?: string;
  };
};

type DatasetSearchSpec = {
  phenomenon: string;
  target: string;
  task_type: "classification" | "regression" | "segmentation" | "inference";
  sensing_geometry: string;
  sample_or_scene_unit: string;
  required_wavelength_min_nm: number | null;
  required_wavelength_max_nm: number | null;
  ground_truth_requirement: string;
  environment: string;
  deployment_conditions: string;
  grouping_needs: string[];
  search_terms: string[];
  unresolved_questions: string[];
};

type DatasetCandidate = {
  id: string;
  source: "curated_registry" | "datacite" | "nasa_cmr";
  institution: string;
  title: string;
  persistent_identifier?: string;
  retrieved_at: string;
  landing_page?: string;
  license?: string;
  license_url?: string;
  commercial_use_status: string;
  redistribution_status: string;
  description: string;
  wavelength_metadata: { range_nm?: number[]; machine_readable_coordinates_verified?: boolean };
  adapter_readiness: string;
  states: Record<string, boolean | null>;
  limitations: string[];
  compatibility: Record<string, number>;
  compatibility_score: number;
  hard_rejections: string[];
  usable: boolean;
};

type DatasetScoutResults = {
  candidates: DatasetCandidate[];
  usable_candidate_count: number;
  source_errors: Array<{ source: string; error: string }>;
  data_collection_plan?: {
    status: string;
    required_measurements: string[];
    sampling: string[];
    validation: string[];
    warning: string;
  };
};

export default function DataLabPage() {
  const { projectId, currentProject, datasetId, setDatasetId, setError, error, refreshProjects } = useCompleteLab();
  const [files, setFiles] = useState<File[]>([]);
  const [inspection, setInspection] = useState<Inspection>();
  const [mapped, setMapped] = useState<MappingResult>();
  const [busy, setBusy] = useState(false);
  const [taskType, setTaskType] = useState<"classification" | "regression">(
    currentProject?.task_type ?? "classification",
  );
  const [tableName, setTableName] = useState("");
  const [arrayKey, setArrayKey] = useState("");
  const [axisOrder, setAxisOrder] = useState("");
  const [targetName, setTargetName] = useState("target");
  const [groupName, setGroupName] = useState("group_id");
  const [sampleName, setSampleName] = useState("");
  const [wavelengthName, setWavelengthName] = useState("");
  const [allowIndices, setAllowIndices] = useState(false);
  const [publicDatasets, setPublicDatasets] = useState<PublicDataset[]>([]);
  const [scoutGoal, setScoutGoal] = useState("");
  const [scoutSpec, setScoutSpec] = useState<DatasetSearchSpec>();
  const [scoutMode, setScoutMode] = useState<string>();
  const [scoutResults, setScoutResults] = useState<DatasetScoutResults>();
  const [scoutBusy, setScoutBusy] = useState<"specify" | "search" | "dataset">();

  useEffect(() => {
    labJson<PublicDataset[]>("/datasets")
      .then(setPublicDatasets)
      .catch((caught: unknown) => setError(readableError(caught)));
  }, [setError]);

  const table = inspection?.tables.find((item) => item.source === tableName);
  const selectedArray = inspection?.arrays.find((item) => item.key === arrayKey);
  const targetArrays = useMemo(
    () => inspection?.arrays.filter((item) => item.key !== arrayKey && item.ndim <= 2) ?? [],
    [arrayKey, inspection],
  );

  async function inspect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(undefined);
    setMapped(undefined);
    try {
      const body = new FormData();
      files.forEach((file) => body.append("files", file));
      if (projectId) body.append("project_id", projectId);
      const value = await labUpload<Inspection>("/lab/imports/inspect", body);
      setInspection(value);
      const firstTable = value.tables[0];
      const firstArray = value.arrays.find((item) => item.numeric && [2, 3].includes(item.ndim));
      setTableName(firstTable?.source ?? "");
      setArrayKey(firstTable ? "" : firstArray?.key ?? "");
      setAxisOrder(firstArray?.suggested_axes?.join(",") ?? "");
      if (firstTable) {
        const lower = new Map(firstTable.columns.map((column) => [column.toLowerCase(), column]));
        setTargetName(lower.get("target") ?? lower.get("label") ?? "");
        setGroupName(lower.get("group_id") ?? lower.get("group") ?? lower.get("scene") ?? "");
        setSampleName(lower.get("sample_id") ?? "");
      } else if (firstArray) {
        const alternatives = value.arrays.filter((item) => item.key !== firstArray.key);
        const named = (patterns: string[]) =>
          alternatives.find((item) => patterns.some((pattern) => item.key.toLowerCase().includes(pattern)))?.key ?? "";
        setWavelengthName(named(["wave", "band"]));
        setTargetName(named([":y", "target", "label", "class"]));
        setGroupName(named(["group", "scene", "subject", "batch"]));
      }
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function mapData(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!inspection) return;
    setBusy(true);
    setError(undefined);
    try {
      const isTable = Boolean(tableName);
      const spectralColumns = table?.detected_spectral_columns.map((item) => item.column) ?? [];
      const payload = {
        project_id: projectId ?? null,
        table: isTable ? tableName : null,
        array_key: isTable ? null : arrayKey,
        axis_order: isTable ? [] : axisOrder.split(",").map((item) => item.trim()).filter(Boolean),
        spectral_columns: isTable ? spectralColumns : [],
        target_column: isTable ? targetName || null : null,
        group_column: isTable ? groupName || null : null,
        sample_id_column: isTable ? sampleName || null : null,
        wavelength_array: isTable ? null : wavelengthName || null,
        target_array: isTable ? null : targetName || null,
        group_array: isTable ? null : groupName || null,
        wavelength_unit: allowIndices ? "band_index" : "nm",
        allow_index_wavelengths: allowIndices,
        task_type: taskType,
        ignored_labels: [],
        spatial_block_height: 8,
        spatial_block_width: 8,
      };
      const result = await labJson<MappingResult>(`/lab/imports/${inspection.id}/mapping`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setMapped(result);
      setDatasetId(result.id);
      await refreshProjects();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function structureGoal(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setScoutBusy("specify");
    setScoutResults(undefined);
    setError(undefined);
    try {
      const value = await labJson<{ mode: string; specification: DatasetSearchSpec }>(
        "/lab/dataset-scout/specifications",
        {
          method: "POST",
          body: JSON.stringify({
            project_id: projectId ?? null,
            scientific_goal: scoutGoal,
            task_hint: currentProject?.task_type ?? null,
          }),
        },
      );
      setScoutMode(value.mode);
      setScoutSpec(value.specification);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setScoutBusy(undefined);
    }
  }

  async function searchDatasets() {
    if (!scoutSpec) return;
    setScoutBusy("search");
    setScoutResults(undefined);
    setError(undefined);
    try {
      const value = await labJson<DatasetScoutResults>("/lab/dataset-scout/searches", {
        method: "POST",
        body: JSON.stringify({
          project_id: projectId ?? null,
          specification: scoutSpec,
          include_external_sources: true,
          limit_per_source: 6,
        }),
      });
      setScoutResults(value);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setScoutBusy(undefined);
    }
  }

  async function attachPublicDataset(dataset: PublicDataset) {
    if (!projectId || !dataset.availability.ready) return;
    setScoutBusy("dataset");
    setError(undefined);
    try {
      await labJson(`/lab/projects/${encodeURIComponent(projectId)}`, {
        method: "PATCH",
        body: JSON.stringify({ dataset_id: dataset.id, task_type: dataset.task_type }),
      });
      setDatasetId(dataset.id);
      await refreshProjects();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setScoutBusy(undefined);
    }
  }

  function updateScoutSpec<K extends keyof DatasetSearchSpec>(key: K, value: DatasetSearchSpec[K]) {
    setScoutSpec((current) => current ? { ...current, [key]: value } : current);
  }

  return (
    <LabShell>
      <header className="page-header"><div className="page-header-main"><div className="eyebrow">Inspect → map → validate</div><h1>Data Lab</h1><p>Bring tables, matrices, or hyperspectral cubes. EvoLens previews safe metadata first and requires explicit axis, target, group, and wavelength decisions before materializing a training dataset.</p></div><div className="page-actions"><Link className="button button-secondary" href="/models">Model Lab</Link></div></header>
      {!projectId && <Notice tone="warning">Choose or create a <Link href="/projects"><u>project</u></Link> first so this import is attached to a persistent workflow.</Notice>}
      {error && <Notice tone="error">{error}</Notice>}

      <section className="section-tight">
        <SectionHeading eyebrow="Public data" title="Start from a verified reference dataset" description="Availability, rights, wavelength metadata, and task fit remain separate facts. Selecting a dataset changes the project context but never reuses an incompatible sensor or model."/>
        <div className="dataset-gallery">
          {publicDatasets.map((dataset) => <Card className="dataset-record" key={dataset.id}>
            <div className="card-header"><div><h3>{dataset.name}</h3><p>{dataset.description}</p></div><Badge tone={dataset.availability.ready ? "success" : "warning"}>{dataset.availability.status.replaceAll("_", " ")}</Badge></div>
            <div className="card-body stack">
              <div className="metadata-strip"><span><small>Task</small><strong>{dataset.task_type}</strong></span><span><small>Target</small><strong>{dataset.target ?? "Review manifest"}</strong></span><span><small>Spectral extent</small><strong>{dataset.wavelength_min != null ? `${dataset.wavelength_min.toFixed(0)}–${dataset.wavelength_max?.toFixed(0)} nm` : `${dataset.number_of_bands ?? dataset.bands ?? "—"} bands`}</strong></span></div>
              <p className="faint-copy">{dataset.license ?? "License unresolved"} · commercial use {dataset.commercial_use_status ?? "unclear"}</p>
              <Notice tone={dataset.availability.ready ? "info" : "warning"}>{dataset.availability.explanation}{dataset.availability.recovery_action && <> Recovery: <code>{dataset.availability.recovery_action}</code></>}</Notice>
              <div className="card-footer-inline"><Button disabled={!projectId || !dataset.availability.ready || scoutBusy === "dataset"} onClick={() => void attachPublicDataset(dataset)} variant="secondary">{datasetId === dataset.id ? "Current project dataset" : "Use in current project"}</Button>{dataset.id.includes("hypso1") && <Link className="button button-secondary" href="/references/hypso1-sea-land-cloud">Open reference evidence</Link>}</div>
            </div>
          </Card>)}
        </div>
      </section>

      <section className="section">
        <SectionHeading eyebrow="Dataset Scout" title="Search from a scientific requirement—not a dataset name" description="GPT-5.6 may structure the goal. EvoLens then queries authoritative metadata sources and applies deterministic compatibility and rights checks. No file is downloaded or added automatically."/>
        <Card>
          <form className="card-body lab-form" onSubmit={(event) => void structureGoal(event)}>
            <div className="field"><label htmlFor="scout-goal">Scientific sensing goal</label><textarea className="textarea" id="scout-goal" onChange={(event) => setScoutGoal(event.target.value)} placeholder="Example: Detect harmful algal blooms from a compact spectral camera mounted on a small boat, with independent field measurements as ground truth." required rows={4} value={scoutGoal}/><small>Describe the phenomenon, target, acquisition geometry, environment, and intended deployment when known. Raw spectra are not sent.</small></div>
            <Button disabled={scoutBusy === "specify" || scoutGoal.trim().length < 10} icon="spark" type="submit">{scoutBusy === "specify" ? <LoadingDots label="Structuring requirement"/> : "Structure search requirement"}</Button>
          </form>
          {scoutSpec && <div className="scout-review">
            <div className="card-header"><div><h3>Review before searching</h3><p>Edit every inferred requirement. Unknown values must remain explicit.</p></div><Badge tone={scoutMode === "live" ? "live" : "warning"}>{scoutMode === "live" ? "GPT-5.6 proposal" : "Offline sample"}</Badge></div>
            <div className="card-body lab-form">
              <div className="grid-2"><div className="field"><label htmlFor="scout-phenomenon">Phenomenon</label><input className="input" id="scout-phenomenon" onChange={(event) => updateScoutSpec("phenomenon", event.target.value)} value={scoutSpec.phenomenon}/></div><div className="field"><label htmlFor="scout-target">Prediction target</label><input className="input" id="scout-target" onChange={(event) => updateScoutSpec("target", event.target.value)} value={scoutSpec.target}/></div></div>
              <div className="grid-2"><div className="field"><label htmlFor="scout-task">Task type</label><select className="select" id="scout-task" onChange={(event) => updateScoutSpec("task_type", event.target.value as DatasetSearchSpec["task_type"])} value={scoutSpec.task_type}><option value="classification">Classification</option><option value="regression">Regression</option><option value="segmentation">Segmentation</option><option value="inference">Inference with an existing model</option></select></div><div className="field"><label htmlFor="scout-unit">Independent sample or scene</label><input className="input" id="scout-unit" onChange={(event) => updateScoutSpec("sample_or_scene_unit", event.target.value)} value={scoutSpec.sample_or_scene_unit}/></div></div>
              <div className="field"><label htmlFor="scout-geometry">Sensing geometry</label><input className="input" id="scout-geometry" onChange={(event) => updateScoutSpec("sensing_geometry", event.target.value)} value={scoutSpec.sensing_geometry}/></div>
              <div className="grid-2"><div className="field"><label htmlFor="scout-ground-truth">Ground truth</label><input className="input" id="scout-ground-truth" onChange={(event) => updateScoutSpec("ground_truth_requirement", event.target.value)} value={scoutSpec.ground_truth_requirement}/></div><div className="field"><label htmlFor="scout-environment">Operating environment</label><input className="input" id="scout-environment" onChange={(event) => updateScoutSpec("environment", event.target.value)} value={scoutSpec.environment}/></div></div>
              <div className="field"><label htmlFor="scout-deployment">Deployment and rights requirements</label><input className="input" id="scout-deployment" onChange={(event) => updateScoutSpec("deployment_conditions", event.target.value)} placeholder="Include commercial use when applicable" value={scoutSpec.deployment_conditions}/></div>
              <div className="grid-2"><div className="field"><label htmlFor="scout-min-wave">Minimum wavelength (nm)</label><input className="input" id="scout-min-wave" min={100} onChange={(event) => updateScoutSpec("required_wavelength_min_nm", event.target.value ? Number(event.target.value) : null)} type="number" value={scoutSpec.required_wavelength_min_nm ?? ""}/></div><div className="field"><label htmlFor="scout-max-wave">Maximum wavelength (nm)</label><input className="input" id="scout-max-wave" min={100} onChange={(event) => updateScoutSpec("required_wavelength_max_nm", event.target.value ? Number(event.target.value) : null)} type="number" value={scoutSpec.required_wavelength_max_nm ?? ""}/></div></div>
              <div className="grid-2"><div className="field"><label htmlFor="scout-groups">Required grouping units</label><input className="input" id="scout-groups" onChange={(event) => updateScoutSpec("grouping_needs", event.target.value.split(",").map((item) => item.trim()).filter(Boolean))} value={scoutSpec.grouping_needs.join(", ")}/></div><div className="field"><label htmlFor="scout-terms">Metadata search terms</label><input className="input" id="scout-terms" onChange={(event) => updateScoutSpec("search_terms", event.target.value.split(",").map((item) => item.trim()).filter(Boolean))} value={scoutSpec.search_terms.join(", ")}/></div></div>
              {scoutSpec.unresolved_questions.length > 0 && <Notice tone="warning"><strong>Resolve if possible:</strong> {scoutSpec.unresolved_questions.join(" ")}</Notice>}
              <Button disabled={scoutBusy === "search"} icon="database" onClick={() => void searchDatasets()} type="button">{scoutBusy === "search" ? <LoadingDots label="Checking authoritative metadata"/> : "Search authoritative sources"}</Button>
            </div>
          </div>}
        </Card>
        {scoutResults && <div className="scout-results">
          <div className="card-header"><div><h3>{scoutResults.candidates.length} metadata candidates</h3><p>{scoutResults.usable_candidate_count} currently pass all recorded checks. Ranking never overrides a hard rejection.</p></div><Badge tone={scoutResults.usable_candidate_count ? "success" : "warning"}>{scoutResults.usable_candidate_count ? "Compatible metadata found" : "No usable dataset established"}</Badge></div>
          {scoutResults.source_errors.map((item) => <Notice key={item.source} tone="warning">{item.source} was unavailable: {item.error}. Results from other sources remain valid.</Notice>)}
          <div className="scout-candidate-list">{scoutResults.candidates.map((candidate) => <Card className="scout-candidate" key={candidate.id}>
            <div className="card-header"><div><div className="eyebrow">{candidate.source.replaceAll("_", " ")} · {candidate.institution}</div><h3>{candidate.title}</h3><p>{candidate.description.slice(0, 260) || "No repository description was supplied."}</p></div><div className="score-orb"><strong>{Math.round(candidate.compatibility_score * 100)}</strong><small>fit score</small></div></div>
            <div className="card-body stack"><div className="metadata-strip"><span><small>Provenance</small><strong>{candidate.persistent_identifier ?? "Unresolved"}</strong></span><span><small>License</small><strong>{candidate.license ?? "Unresolved"}</strong></span><span><small>Adapter</small><strong>{candidate.adapter_readiness.replaceAll("_", " ")}</strong></span></div>
              <div className="state-row"><Badge tone={candidate.states.discoverable ? "success" : "warning"}>Discoverable</Badge><Badge tone={candidate.states.downloadable ? "success" : "warning"}>{candidate.states.downloadable ? "Download located" : "Download unresolved"}</Badge><Badge tone={candidate.states.redistributable ? "success" : "warning"}>{candidate.states.redistributable ? "Redistributable" : "Rights restricted or unclear"}</Badge><Badge tone={candidate.usable ? "success" : "warning"}>{candidate.usable ? "Usable with review" : "Not established as usable"}</Badge></div>
              {candidate.hard_rejections.length > 0 && <Notice tone="warning"><strong>Hard checks:</strong><ul>{candidate.hard_rejections.map((reason) => <li key={reason}>{reason}</li>)}</ul></Notice>}
              <div className="card-footer-inline">{candidate.landing_page && <a className="button button-secondary" href={candidate.landing_page} rel="noreferrer" target="_blank">Open authoritative record</a>}<span className="faint-copy">Metadata retrieved {new Date(candidate.retrieved_at).toLocaleString()}</span></div>
            </div>
          </Card>)}</div>
          {scoutResults.data_collection_plan && <Card className="card-pad"><h3>No compatible dataset is established</h3><p>Collect evidence before searching for channels:</p><ul>{scoutResults.data_collection_plan.required_measurements.map((item) => <li key={item}>{item}</li>)}</ul><Notice tone="warning">{scoutResults.data_collection_plan.warning}</Notice></Card>}
        </div>}
      </section>

      <SectionHeading eyebrow="Private data" title="Inspect and map your own measurements" description="File inspection is local. EvoLens materializes a canonical dataset only after you approve axes, wavelengths, targets, and grouping."/>
      <div className="split-main section-tight">
        <Card>
          <div className="card-header"><div><h3>1 · Inspect files</h3><p>Multi-file uploads support paired ENVI headers/binaries and separate arrays.</p></div><Badge tone="accent">Local only</Badge></div>
          <form className="card-body lab-form" onSubmit={(event) => void inspect(event)}>
            <div className="field"><label htmlFor="data-files">Scientific files</label><input className="input file-input" id="data-files" multiple onChange={(event) => setFiles(Array.from(event.target.files ?? []))} required type="file"/><small>CSV/TSV, NPZ/NPY, ENVI, HDF5, NetCDF, MAT, TIFF/GeoTIFF, or zipped Zarr · 250 MB combined guard.</small></div>
            {files.length > 0 && <div className="file-chips">{files.map((file) => <span key={`${file.name}-${file.size}`}>{file.name}<small>{(file.size / 1024).toFixed(1)} KB</small></span>)}</div>}
            <Button disabled={busy || files.length === 0} icon="upload" type="submit">{busy && !inspection ? <LoadingDots label="Inspecting"/> : "Inspect safely"}</Button>
          </form>
          {inspection && <div className="inspection-block">
            <div className="inspection-summary"><Badge tone="success">Inspected</Badge><strong>{inspection.files.length} file{inspection.files.length === 1 ? "" : "s"}</strong><span>{inspection.arrays.length} arrays · {inspection.tables.length} tables</span></div>
            <div className="table-wrap"><table className="data-table"><thead><tr><th>Key</th><th>Shape</th><th>Type</th><th>Axis suggestion</th></tr></thead><tbody>{inspection.arrays.map((item) => <tr key={item.key}><td><code>{item.key}</code></td><td className="value">{item.shape.join(" × ")}</td><td>{item.dtype}</td><td>{item.axis_mapping_ambiguous ? <Badge tone="warning">Explicit mapping</Badge> : item.suggested_axes?.join(" · ")}</td></tr>)}</tbody></table></div>
            {inspection.warnings.map((warning) => <Notice key={warning} tone="warning">{warning}</Notice>)}
          </div>}
        </Card>

        <Card>
          <div className="card-header"><div><h3>2 · Approve mapping</h3><p>No silent transposes or invented wavelength calibration.</p></div><Badge>{taskType}</Badge></div>
          {!inspection ? <EmptyState icon="database" title="Inspect files first" description="Shape and column evidence will populate the mapping controls."/> : <form className="card-body lab-form" onSubmit={(event) => void mapData(event)}>
            <div className="field"><label htmlFor="mapping-source">Source</label><select className="select" id="mapping-source" onChange={(event) => { const value = event.target.value; if (value.startsWith("table:")) { setTableName(value.slice(6)); setArrayKey(""); } else { setArrayKey(value.slice(6)); setTableName(""); const descriptor = inspection.arrays.find((item) => item.key === value.slice(6)); setAxisOrder(descriptor?.suggested_axes?.join(",") ?? ""); } }} value={tableName ? `table:${tableName}` : `array:${arrayKey}`}>
              {inspection.tables.map((item) => <option key={item.source} value={`table:${item.source}`}>Table · {item.source} · {item.rows} rows</option>)}
              {inspection.arrays.filter((item) => item.numeric && [2, 3].includes(item.ndim)).map((item) => <option key={item.key} value={`array:${item.key}`}>Array · {item.key} · {item.shape.join("×")}</option>)}
            </select></div>
            <div className="field"><label htmlFor="mapping-task">Task</label><select className="select" id="mapping-task" onChange={(event) => setTaskType(event.target.value as typeof taskType)} value={taskType}><option value="classification">Classification / pixel classification</option><option value="regression">Regression</option></select></div>
            {table ? <>
              <Notice>{table.detected_spectral_columns.length} numeric wavelength columns detected by explicit column names.</Notice>
              <div className="field"><label htmlFor="table-target">Target column</label><select className="select" id="table-target" onChange={(event) => setTargetName(event.target.value)} required value={targetName}><option value="">Choose target</option>{table.columns.map((column) => <option key={column}>{column}</option>)}</select></div>
              <div className="grid-2"><div className="field"><label htmlFor="table-group">Group / scene</label><select className="select" id="table-group" onChange={(event) => setGroupName(event.target.value)} value={groupName}><option value="">Unavailable — warned fallback</option>{table.columns.map((column) => <option key={column}>{column}</option>)}</select></div><div className="field"><label htmlFor="table-sample">Sample ID</label><select className="select" id="table-sample" onChange={(event) => setSampleName(event.target.value)} value={sampleName}><option value="">Optional</option>{table.columns.map((column) => <option key={column}>{column}</option>)}</select></div></div>
            </> : <>
              <div className="field"><label htmlFor="axis-order">Axis order</label><input className="input" id="axis-order" onChange={(event) => setAxisOrder(event.target.value)} placeholder={selectedArray?.ndim === 3 ? "rows,columns,bands" : "samples,bands"} required value={axisOrder}/><small>Use samples,bands for matrices or rows,columns,bands for cubes.</small></div>
              <div className="field"><label htmlFor="wavelength-array">Wavelength array</label><select className="select" disabled={allowIndices} id="wavelength-array" onChange={(event) => setWavelengthName(event.target.value)} value={wavelengthName}><option value="">Choose wavelength coordinates</option>{targetArrays.filter((item) => item.ndim === 1 && item.numeric).map((item) => <option key={item.key}>{item.key}</option>)}</select></div>
              <label className="check-row"><input checked={allowIndices} onChange={(event) => setAllowIndices(event.target.checked)} type="checkbox"/><span><strong>Use band indices</strong><small>Explicitly acknowledges that exact physical wavelengths cannot be claimed.</small></span></label>
              <div className="field"><label htmlFor="target-array">Target array / label map</label><select className="select" id="target-array" onChange={(event) => setTargetName(event.target.value)} required value={targetName}><option value="">Choose target</option>{targetArrays.map((item) => <option key={item.key}>{item.key} · {item.shape.join("×")}</option>)}</select></div>
              <div className="field"><label htmlFor="group-array">Group array</label><select className="select" id="group-array" onChange={(event) => setGroupName(event.target.value)} value={groupName}><option value="">Auto spatial blocks for cubes / warned fallback</option>{targetArrays.filter((item) => item.ndim === 1).map((item) => <option key={item.key}>{item.key}</option>)}</select></div>
            </>}
            <Button disabled={busy || (!table && !wavelengthName && !allowIndices)} icon="check" type="submit">{busy ? <LoadingDots label="Validating mapping"/> : "Approve and materialize"}</Button>
          </form>}
        </Card>
      </div>

      {(mapped || datasetId) && <section className="section"><SectionHeading eyebrow="Canonical dataset" title="Ready for isolated experiments"/><Card className="card-pad">{mapped ? <><div className="grid-4"><div className="metric"><span>Samples</span><strong>{mapped.samples}</strong></div><div className="metric"><span>Bands</span><strong>{mapped.bands}</strong></div><div className="metric"><span>Groups</span><strong>{mapped.groups ?? "Not supplied"}</strong></div><div className="metric metric-accent"><span>Wavelength status</span><strong>{mapped.wavelength_metadata.can_display_nm ? `${mapped.wavelength_min}–${mapped.wavelength_max} nm` : mapped.wavelength_metadata.status}</strong></div></div><div className="distribution-row">{mapped.target_distribution.map((item) => <span key={item.value}><strong>{item.value}</strong>{item.count}</span>)}</div></> : <Notice>Current project dataset: <code>{datasetId}</code></Notice>}<div className="card-footer-inline"><Link className="button button-primary" href="/models">Continue to Model Lab</Link><Link className="button button-secondary" href="/design">Discover compact channels</Link></div></Card></section>}
    </LabShell>
  );
}
