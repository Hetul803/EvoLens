"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Card, EmptyState, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

type Raster = number[][] | number[][][];
type EvidenceRow = {
  sample_index: number;
  group?: string;
  actual: string | number;
  selected_eye_prediction: string | number;
  full_spectrum_prediction: string | number;
  selected_eye_error?: boolean;
  full_spectrum_error?: boolean;
  selected_eye_residual?: number;
  full_spectrum_residual?: number;
  uncertainty_indicator?: number;
  ood_indicator?: boolean;
};
type Evidence = {
  schema: string;
  project_id: string;
  task_type: "classification" | "regression";
  dataset_version_id: string;
  split_version_id: string;
  sensor_design_id: string;
  selected_eye_model_id: string;
  full_spectrum_reference_model_id: string;
  wavelengths: number[];
  channels: Array<{ center: number; fwhm: number; exposure: number }>;
  representative_spectra: Array<{ sample_index: number; split: string; group?: string; target: string; spectrum: number[] }>;
  held_out_rows: EvidenceRow[];
  robustness?: Array<Record<string, unknown>>;
  calibration?: Record<string, unknown>;
  channel_ablation: { status: string; explanation: string };
  image_evidence?: {
    rgb_like_reference: number[][][];
    selected_source_bands: Array<{ center: number; source_band: number; image: number[][] }>;
    selected_eye_false_color: number[][][];
    ground_truth?: number[][];
    full_spectrum_prediction?: number[][];
    selected_eye_prediction?: number[][];
    uncertainty_or_ood?: number[][];
    error_or_disagreement?: number[][];
    spatial_split: { map: number[][]; labels: Record<string, string>; explanation: string };
  };
  evidence_checksum: string;
  physical_validation: false;
};

function color(value: number): [number, number, number] {
  const palette: Array<[number, number, number]> = [[28, 43, 68], [48, 105, 145], [67, 177, 143], [231, 193, 67], [221, 82, 91]];
  const scaled = Math.max(0, Math.min(0.999, value)) * (palette.length - 1);
  const index = Math.floor(scaled);
  const fraction = scaled - index;
  return palette[index].map((channel, channelIndex) => Math.round(channel + (palette[index + 1][channelIndex] - channel) * fraction)) as [number, number, number];
}

function EvidenceRaster({ data, label, mode = "scalar" }: { data?: Raster; label: string; mode?: "rgb" | "scalar" | "classes" | "binary" }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas || !data?.length || !data[0]?.length) return;
    const height = data.length;
    const width = data[0].length;
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) return;
    const pixels = context.createImageData(width, height);
    const scalar = mode === "rgb" ? undefined : data as number[][];
    const values = scalar ? scalar.flat().filter(Number.isFinite) : [];
    const minimum = values.length ? Math.min(...values) : 0;
    const maximum = values.length ? Math.max(...values) : 1;
    const span = Math.max(maximum - minimum, Number.EPSILON);
    const classes = [...new Set(values)].sort((a, b) => a - b);
    const classColors: Array<[number, number, number]> = [[42, 77, 118], [70, 181, 145], [236, 193, 66], [213, 88, 106], [135, 111, 207]];
    for (let row = 0; row < height; row += 1) for (let column = 0; column < width; column += 1) {
      let pixel: [number, number, number];
      if (mode === "rgb") pixel = (data as number[][][])[row][column].slice(0, 3).map((item) => Math.round(Math.max(0, Math.min(1, item)) * 255)) as [number, number, number];
      else {
        const value = (data as number[][])[row][column];
        pixel = mode === "binary" ? (value ? [225, 74, 88] : [27, 43, 61]) : mode === "classes" ? classColors[Math.max(0, classes.indexOf(value)) % classColors.length] : color((value - minimum) / span);
      }
      const offset = (row * width + column) * 4;
      pixels.data.set([...pixel, 255], offset);
    }
    context.putImageData(pixels, 0, 0);
  }, [data, mode]);
  return <div className="artifact-image">{data ? <canvas aria-label={label} className="raster-canvas" ref={ref} role="img"/> : <div className="artifact-missing">Unavailable</div>}<span className="artifact-label-overlay">{label}</span></div>;
}

function SpectrumPlot({ evidence }: { evidence: Evidence }) {
  const spectra = evidence.representative_spectra.slice(0, 4);
  const all = spectra.flatMap((item) => item.spectrum);
  const min = Math.min(...all);
  const max = Math.max(...all);
  const x = (wavelength: number) => 36 + (wavelength - evidence.wavelengths[0]) / (evidence.wavelengths.at(-1)! - evidence.wavelengths[0]) * 528;
  const y = (value: number) => 190 - (value - min) / Math.max(max - min, Number.EPSILON) * 160;
  return <><svg aria-label="Representative spectra with selected response centers" className="spectrum-evidence-chart" role="img" viewBox="0 0 600 220">{evidence.channels.map((channel, index) => <g key={`${channel.center}-${index}`}><line className="channel-center-line" x1={x(channel.center)} x2={x(channel.center)} y1="20" y2="195"/><text x={x(channel.center) + 3} y="18">C{index + 1}</text></g>)}{spectra.map((item, index) => <polyline className={`spectrum-line spectrum-${index + 1}`} fill="none" key={item.sample_index} points={item.spectrum.map((value, band) => `${x(evidence.wavelengths[band])},${y(value)}`).join(" ")}/>)}<line className="chart-axis" x1="36" x2="570" y1="195" y2="195"/><text x="250" y="215">Wavelength</text></svg><details><summary>Numeric spectrum alternative</summary><div className="table-wrap"><table className="data-table"><thead><tr><th>Sample</th><th>Split</th><th>Group</th><th>Target</th><th>Spectrum values</th></tr></thead><tbody>{spectra.map((item) => <tr key={item.sample_index}><td>{item.sample_index}</td><td>{item.split}</td><td>{item.group}</td><td>{item.target}</td><td><code>{item.spectrum.map((value) => value.toPrecision(4)).join(", ")}</code></td></tr>)}</tbody></table></div></details></>;
}

export default function VisualEvidencePage() {
  const { projectId, aggregate } = useCompleteLab();
  const [evidenceState, setEvidence] = useState<Evidence>();
  const [error, setError] = useState<string>();
  const evidence = evidenceState?.project_id === projectId ? evidenceState : undefined;
  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    async function loadEvidence() {
      try {
        const value = await labJson<Evidence>(`/lab/projects/${encodeURIComponent(projectId!)}/visual-evidence`);
        if (!cancelled) {
          setEvidence(value);
          setError(undefined);
        }
      } catch (caught) {
        if (!cancelled) setError(readableError(caught));
      }
    }
    void loadEvidence();
    return () => { cancelled = true; };
  }, [projectId, aggregate?.selected_model?.id, aggregate?.selected_verification?.id]);
  const residualSummary = useMemo(() => {
    const values = evidence?.held_out_rows.map((row) => row.selected_eye_residual).filter((value): value is number => typeof value === "number") ?? [];
    if (!values.length) return undefined;
    return { mean: values.reduce((sum, value) => sum + value, 0) / values.length, mae: values.reduce((sum, value) => sum + Math.abs(value), 0) / values.length, maximum: Math.max(...values.map(Math.abs)) };
  }, [evidence]);

  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Project-linked visual evidence</div><h1>Visual Evidence</h1><p>Compare the full-spectrum reference and selected-eye model on the same held-out evidence. Missing scientific artifacts remain explicitly unavailable.</p></div><div className="page-actions"><Link className="button button-secondary" href="/candidate">Candidate details</Link><Link className="button button-primary" href="/verification">Verification Lab</Link></div></header>
    {error && <Notice tone="error">{error}</Notice>}
    {!projectId ? <Card><EmptyState icon="database" title="Choose a project" description="Visual evidence is tied to one immutable project chain." action={<Link className="button button-primary" href="/projects">Open projects</Link>}/></Card> : !evidence ? <Card><EmptyState icon="vision" title="Connected visual evidence is not ready" description="Train a selected-eye model and its full-spectrum reference first." action={<Link className="button button-primary" href="/models">Open Model Lab</Link>}/></Card> : <>
      <Notice><strong>Evidence checksum:</strong> <code>{evidence.evidence_checksum}</code>. Selected-eye model <code>{evidence.selected_eye_model_id}</code> and full-spectrum reference <code>{evidence.full_spectrum_reference_model_id}</code> use split <code>{evidence.split_version_id}</code>.</Notice>
      {evidence.image_evidence ? <>
        <section className="section"><SectionHeading eyebrow="Synchronized scene evidence" title="Reference, compact measurements, predictions, and error" description="The selected-eye false color is an analytical rendering of virtual measurements, not literal human vision or hardware validation."/><div className="vision-grid"><Card><EvidenceRaster data={evidence.image_evidence.rgb_like_reference} label="RGB-like reference" mode="rgb"/></Card><Card><EvidenceRaster data={evidence.image_evidence.selected_eye_false_color} label="Selected-eye false color" mode="rgb"/></Card><Card><EvidenceRaster data={evidence.image_evidence.ground_truth} label="Ground truth" mode="classes"/></Card><Card><EvidenceRaster data={evidence.image_evidence.full_spectrum_prediction} label="Full-spectrum prediction" mode="classes"/></Card><Card><EvidenceRaster data={evidence.image_evidence.selected_eye_prediction} label="Selected-eye prediction" mode="classes"/></Card><Card><EvidenceRaster data={evidence.image_evidence.uncertainty_or_ood} label="OOD indicator" mode="binary"/></Card><Card><EvidenceRaster data={evidence.image_evidence.error_or_disagreement} label="Selected-eye error" mode="binary"/></Card><Card><EvidenceRaster data={evidence.image_evidence.spatial_split.map} label="Spatial split" mode="classes"/></Card></div><Notice>{evidence.image_evidence.spatial_split.explanation}</Notice></section>
        <section className="section"><SectionHeading eyebrow="Source-band evidence" title="Bands nearest the selected channel centers"/><div className="vision-grid">{evidence.image_evidence.selected_source_bands.map((item) => <Card key={`${item.center}-${item.source_band}`}><EvidenceRaster data={item.image} label={`${item.center.toFixed(1)} nm · source band ${item.source_band}`} mode="scalar"/></Card>)}</div></section>
      </> : <>
        <section className="section grid-2"><Card><div className="card-header"><div><h3>Representative spectra</h3><p>Train, validation, and held-out groups.</p></div><Badge>{evidence.channels.length} response centers</Badge></div><div className="card-body"><SpectrumPlot evidence={evidence}/></div></Card><Card><div className="card-header"><div><h3>Residual summary</h3><p>Selected-eye held-out predictions.</p></div></div><div className="card-body">{residualSummary ? <div className="grid-3"><div className="metric"><span>Mean residual</span><strong>{residualSummary.mean.toFixed(4)}</strong></div><div className="metric"><span>Mean absolute error</span><strong>{residualSummary.mae.toFixed(4)}</strong></div><div className="metric"><span>Maximum absolute residual</span><strong>{residualSummary.maximum.toFixed(4)}</strong></div></div> : <EmptyState title="Residuals do not apply" description="This classification project uses error and uncertainty indicators instead."/>}</div></Card></section>
      </>}

      <section className="section"><SectionHeading eyebrow="Held-out numeric evidence" title={evidence.task_type === "regression" ? "Actual, predicted, residual, and uncertainty" : "Actual class, predictions, disagreement, and uncertainty"} description="This table is the accessible numeric alternative to graphical evidence."/><Card><div className="table-wrap"><table className="data-table"><thead><tr><th>Sample</th><th>Group</th><th>Actual</th><th>Selected eye</th><th>Full spectrum</th><th>{evidence.task_type === "regression" ? "Selected residual" : "Selected error"}</th><th>Uncertainty</th><th>OOD</th></tr></thead><tbody>{evidence.held_out_rows.slice(0, 200).map((row) => <tr key={row.sample_index}><td>{row.sample_index}</td><td>{row.group ?? "Unavailable"}</td><td>{String(row.actual)}</td><td>{String(row.selected_eye_prediction)}</td><td>{String(row.full_spectrum_prediction)}</td><td>{row.selected_eye_residual?.toFixed(4) ?? String(row.selected_eye_error ?? "Unavailable")}</td><td>{row.uncertainty_indicator?.toFixed(4) ?? "Unavailable"}</td><td>{String(row.ood_indicator ?? "Unavailable")}</td></tr>)}</tbody></table></div></Card></section>

      <section className="section grid-2"><Card><div className="card-header"><div><h3>Robustness and calibration</h3><p>Linked Verification Lab evidence.</p></div></div><div className="result-json"><code>{JSON.stringify({ robustness: evidence.robustness, calibration: evidence.calibration }, null, 2)}</code></div></Card><Card><div className="card-header"><div><h3>Channel ablation</h3><p>Unavailable evidence stays visible.</p></div><Badge tone="warning">{evidence.channel_ablation.status}</Badge></div><div className="card-body"><Notice tone="warning">{evidence.channel_ablation.explanation}</Notice></div></Card></section>
      <Notice tone="warning"><strong>Physical readiness: not evaluated.</strong> These views compare software measurements from exact saved transforms and models; they do not establish fabrication or field readiness.</Notice>
    </>}
  </LabShell>;
}
