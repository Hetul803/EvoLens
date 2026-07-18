"use client";

import Link from "next/link";
import { useMemo, useState, type FormEvent } from "react";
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

  return (
    <LabShell>
      <header className="page-header"><div className="page-header-main"><div className="eyebrow">Inspect → map → validate</div><h1>Data Lab</h1><p>Bring tables, matrices, or hyperspectral cubes. EvoLens previews safe metadata first and requires explicit axis, target, group, and wavelength decisions before materializing a training dataset.</p></div><div className="page-actions"><Link className="button button-secondary" href="/models">Model Lab</Link></div></header>
      {!projectId && <Notice tone="warning">Choose or create a <Link href="/projects"><u>project</u></Link> first so this import is attached to a persistent workflow.</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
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
