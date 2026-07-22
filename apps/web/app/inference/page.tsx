"use client";

import Link from "next/link";
import { useMemo, useState, type FormEvent } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, EmptyState, LoadingDots, Notice, SectionHeading } from "@/components/ui";
import { API_URL } from "@/lib/api";
import { labUpload, readableError } from "@/lib/lab-api";

type InferenceResult = {
  id: string;
  download_url?: string;
  task_type: string;
  model_name: string;
  samples: number;
  sensor_design_id?: string;
  input_mode?: string;
  prediction_checksum?: string;
  compatibility: { status: string; interpolated: boolean; maximum_shift: number; warning?: string; sensor_transform_applied?: boolean; selected_channels?: number };
  rows: Array<Record<string, string | number | boolean | null>>;
  ood: { method: string; threshold: number; flagged: number; statement: string };
  warnings: string[];
  spatial_shape?: number[];
  prediction_map?: unknown[][];
};

export default function InferenceLabPage() {
  const { projectId, aggregate, modelExperimentId, setModelExperimentId, refreshProjects, refreshProjectAggregate } = useCompleteLab();
  const [experimentIdOverride, setExperimentId] = useState<string>();
  const experimentId = experimentIdOverride ?? modelExperimentId ?? "";
  const [files, setFiles] = useState<File[]>([]);
  const [kind, setKind] = useState<"array" | "table">("array");
  const [arrayName, setArrayName] = useState("X");
  const [axisOrder, setAxisOrder] = useState("samples,bands");
  const [wavelengthArray, setWavelengthArray] = useState("wavelengths");
  const [spectralColumns, setSpectralColumns] = useState("");
  const [inlineWavelengths, setInlineWavelengths] = useState("");
  const [approveInterpolation, setApproveInterpolation] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [resultOverride, setResult] = useState<InferenceResult>();
  const savedInference = aggregate?.latest_inference;
  const persistedResult: InferenceResult | undefined = savedInference?.result
    ? { ...(savedInference.result as unknown as InferenceResult), id: savedInference.id, prediction_checksum: savedInference.prediction_checksum }
    : undefined;
  const result = resultOverride?.id === savedInference?.id ? resultOverride : persistedResult;
  const firstFile = files[0]?.name ?? "input.npz";
  const previewColumns = useMemo(() => result?.rows.length ? Object.keys(result.rows[0]) : [], [result]);

  async function predict(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      const body = new FormData();
      files.forEach((file) => body.append("files", file));
      body.append("model_experiment_id", experimentId);
      body.append("project_id", projectId ?? "");
      body.append("approve_interpolation", String(approveInterpolation));
      const waves = inlineWavelengths.split(",").map((item) => Number(item.trim())).filter(Number.isFinite);
      const mapping = kind === "table" ? {
        table: firstFile,
        spectral_columns: spectralColumns.split(",").map((item) => item.trim()).filter(Boolean),
        ...(waves.length ? { wavelengths: waves } : {}),
      } : {
        array_key: `${firstFile}:${arrayName}`,
        axis_order: axisOrder.split(",").map((item) => item.trim()).filter(Boolean),
        wavelength_array: wavelengthArray ? `${firstFile}:${wavelengthArray}` : null,
        ...(waves.length ? { wavelengths: waves } : {}),
      };
      body.append("mapping_json", JSON.stringify(mapping));
      const value = await labUpload<InferenceResult>("/lab/inference", body);
      setResult(value);
      setModelExperimentId(experimentId);
      await refreshProjects();
      await refreshProjectAggregate();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Compatibility before prediction</div><h1>Inference Lab</h1><p>Run saved EvoLens models on spectra or cubes. Exact wavelength grids proceed directly; different grids require explicit interpolation approval and coverage sufficient to prohibit extrapolation.</p></div><div className="page-actions"><Link className="button button-secondary" href="/verification">Verification Lab</Link></div></header>
    {error && <Notice tone="error">{error}</Notice>}
    <div className="split-main section-tight">
      <Card>
        <div className="card-header"><div><h3>Prediction input</h3><p>Only internally generated model bundles are loadable.</p></div><Badge tone="accent">Audited</Badge></div>
        <form className="card-body lab-form" onSubmit={(event) => void predict(event)}>
          <div className="field"><label htmlFor="inference-model">Model experiment ID</label><input className="input" id="inference-model" onChange={(event) => setExperimentId(event.target.value)} required value={experimentId}/></div>
          <div className="field"><label htmlFor="inference-files">Prediction file(s)</label><input className="input file-input" id="inference-files" multiple onChange={(event) => setFiles(Array.from(event.target.files ?? []))} required type="file"/><small>CSV/TSV, NPZ/NPY, ENVI, HDF5, NetCDF, MAT, TIFF/GeoTIFF, or zipped Zarr.</small></div>
          <div className="field"><span className="field-label">Input mapping</span><div className="segmented"><button className={kind === "array" ? "active" : ""} onClick={() => setKind("array")} type="button">Array / cube</button><button className={kind === "table" ? "active" : ""} onClick={() => setKind("table")} type="button">Table</button></div></div>
          {kind === "array" ? <div className="grid-2"><div className="field"><label htmlFor="inference-array">Spectral array name</label><input className="input" id="inference-array" onChange={(event) => setArrayName(event.target.value)} value={arrayName}/><small>For NPZ canonical data this is X; for a cube it may be cube.</small></div><div className="field"><label htmlFor="inference-axis">Axis order</label><input className="input" id="inference-axis" onChange={(event) => setAxisOrder(event.target.value)} value={axisOrder}/></div><div className="field"><label htmlFor="inference-wavelength">Wavelength array name</label><input className="input" id="inference-wavelength" onChange={(event) => setWavelengthArray(event.target.value)} value={wavelengthArray}/></div></div> : <div className="field"><label htmlFor="inference-columns">Spectral columns</label><textarea className="textarea compact" id="inference-columns" onChange={(event) => setSpectralColumns(event.target.value)} placeholder="wl_450, wl_460, wl_470, ..." required value={spectralColumns}/></div>}
          <div className="field"><label htmlFor="inline-waves">Inline wavelengths (optional)</label><textarea className="textarea compact" id="inline-waves" onChange={(event) => setInlineWavelengths(event.target.value)} placeholder="450, 460, 470, ..." value={inlineWavelengths}/><small>Use when the input container has no wavelength coordinate array.</small></div>
          <label className="check-row warning-check"><input checked={approveInterpolation} onChange={(event) => setApproveInterpolation(event.target.checked)} type="checkbox"/><span><strong>Approve interpolation if grids differ</strong><small>EvoLens records the maximum source-grid shift. This never permits extrapolation beyond input coverage.</small></span></label>
          <Button disabled={!experimentId || files.length === 0 || busy} icon="play" type="submit">{busy ? <LoadingDots label="Running inference"/> : "Check compatibility and predict"}</Button>
        </form>
      </Card>
      <Card>
        <div className="card-header"><div><h3>Compatibility contract</h3><p>Failure is safer than silent spectral mismatch.</p></div></div>
        <div className="card-body stack"><div className="compatibility-step"><span>01</span><div><strong>Exact wavelengths</strong><small>Band count, ordering, and coordinates match the training manifest.</small></div></div><div className="compatibility-step"><span>02</span><div><strong>Approved interpolation</strong><small>Only within source coverage, with mismatch recorded.</small></div></div><div className="compatibility-step"><span>03</span><div><strong>Practical uncertainty</strong><small>Probabilities, entropy, tree spread, and spectral-distance OOD indicators where supported.</small></div></div><Notice tone="warning">OOD flags are practical indicators, not guarantees. Predictions are software outputs, not physical sensor validation.</Notice></div>
      </Card>
    </div>

    <section className="section"><SectionHeading eyebrow="Prediction output" title="Measured model inference" description="Downloadable rows retain compatibility and uncertainty context."/>
      {!result ? <Card><EmptyState icon="vision" title="No inference result" description="Choose a saved model and compatible prediction input."/></Card> : <Card>
        <div className="card-header"><div><h3>{result.model_name.replaceAll("_", " ")}</h3><p>{result.samples} samples · {result.task_type}</p></div><div className="badge-row"><Badge tone={result.compatibility.interpolated ? "warning" : "success"}>{result.compatibility.status.replaceAll("_", " ")}</Badge><Badge tone="accent">{result.compatibility.sensor_transform_applied ? `${result.compatibility.selected_channels} selected channels applied` : "Full-spectrum input"}</Badge></div></div>
        <div className="card-body"><div className="grid-3"><div className="metric metric-accent"><span>Predictions</span><strong>{result.samples}</strong></div><div className="metric"><span>OOD indicators</span><strong>{result.ood.flagged}</strong><small>Threshold {result.ood.threshold}</small></div><div className="metric"><span>Maximum grid shift</span><strong>{result.compatibility.maximum_shift.toFixed(4)}</strong></div></div>{result.compatibility.warning && <Notice tone="warning">{result.compatibility.warning}</Notice>}
        <div className="table-wrap section-tight"><table className="data-table"><thead><tr>{previewColumns.map((column) => <th key={column}>{column.replaceAll("_", " ")}</th>)}</tr></thead><tbody>{result.rows.slice(0, 20).map((row, index) => <tr key={index}>{previewColumns.map((column) => <td className={typeof row[column] === "number" ? "value" : ""} key={column}>{typeof row[column] === "number" ? Number(row[column]).toFixed(4) : String(row[column])}</td>)}</tr>)}</tbody></table></div>
        <div className="card-footer-inline"><a className="button button-primary" download href={`${API_URL}${result.download_url ?? `/lab/inference/${result.id}/download`}`}>Download prediction CSV</a><span className="faint-copy">{result.ood.statement}</span></div></div>
      </Card>}
    </section>
  </LabShell>;
}
