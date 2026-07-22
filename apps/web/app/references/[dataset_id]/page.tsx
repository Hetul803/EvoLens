"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { LabShell } from "@/components/lab-shell";
import { Badge, Card, EmptyState, Notice, SectionHeading } from "@/components/ui";
import { API_URL } from "@/lib/api";
import { HOSTED_REFERENCE } from "@/lib/deployment";
import { labJson, readableError } from "@/lib/lab-api";

type MetricSet = Record<string, number | string | number[][] | unknown[]>;
type Reference = {
  schema: string;
  dataset: {
    id: string;
    name: string;
    description: string;
    source: string;
    provenance: string;
    license: string;
    commercial_use_status: string;
    checksum_sha256: string;
    samples: number;
    bands: number;
    groups: number;
    availability: { status: string; explanation: string };
  };
  candidate: {
    id: string;
    genome_hash: string;
    genome: { channels: Array<{ center: number; fwhm: number; exposure: number }> };
    validation_metrics: MetricSet;
    test_metrics: MetricSet;
    overlap: number;
    manufacturing_penalty: number;
  };
  assessment: { policy_version: string; status: string; reasons: string[]; recommended_action?: string };
  baselines: Array<{ name?: string; kind?: string; test_metrics?: MetricSet; metrics?: MetricSet; detail?: string }>;
  robustness: {
    center_calibration_drift?: { original: number; perturbed: number; confidence_interval_95?: number[] };
    additive_sensor_noise?: Record<string, { original: number; perturbed: number; confidence_interval_95?: number[] }>;
    channel_ablation?: Array<{ channel_index: number; channel: { center: number; fwhm: number }; original: number; perturbed: number; absolute_degradation: number }>;
  };
  spatial: {
    shape?: [number, number];
    reference_label?: string;
    false_color_notice?: string;
    reference_rendering?: number[][][];
    evolens_false_color?: number[][][];
    ground_truth?: number[][];
    prediction?: number[][];
    error_mask?: number[][];
  };
  generations: Array<{ generation: number; primary_metric?: number; robustness?: number; evaluated?: number }>;
  artifact_sha256: string;
  source_file_sha256?: string;
  precomputed_reference: true;
  live_run: false;
  physical_validation: false;
  claims_boundary: string;
};

type HostedScientistAnswer = {
  mode: "live" | "offline_sample";
  answer: string;
  scientific_boundary: string;
  usage: { calls_remaining: number };
};

function EvidenceCanvas({ data, mode, label }: { data: number[][] | number[][][]; mode: "rgb" | "labels" | "error"; label: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const height = data.length;
    const width = data[0]?.length ?? 0;
    const context = canvas.current?.getContext("2d");
    if (!context || !width || !height) return;
    const pixels = context.createImageData(width, height);
    const palette = [[37, 112, 170], [74, 164, 110], [218, 223, 228], [221, 130, 53]];
    for (let row = 0; row < height; row += 1) {
      for (let column = 0; column < width; column += 1) {
        const value = data[row][column];
        let color: number[];
        if (mode === "rgb" && Array.isArray(value)) {
          color = value.slice(0, 3).map((item) => Math.round(Math.max(0, Math.min(1, item)) * 255));
        } else if (mode === "error") {
          color = Number(value) ? [224, 78, 75] : [32, 43, 51];
        } else {
          color = palette[Math.max(0, Math.min(palette.length - 1, Number(value)))] ?? palette[0];
        }
        const offset = (row * width + column) * 4;
        pixels.data[offset] = color[0];
        pixels.data[offset + 1] = color[1];
        pixels.data[offset + 2] = color[2];
        pixels.data[offset + 3] = 255;
      }
    }
    context.putImageData(pixels, 0, 0);
  }, [data, mode]);
  const width = data[0]?.length ?? 1;
  return <canvas ref={canvas} width={width} height={data.length} className="evidence-canvas" role="img" aria-label={label}/>;
}

function primary(metrics?: MetricSet) {
  const value = metrics?.balanced_accuracy ?? metrics?.r2;
  return typeof value === "number" ? value : undefined;
}

export default function PublicReferencePage() {
  const params = useParams<{ dataset_id: string }>();
  const [reference, setReference] = useState<Reference>();
  const [error, setError] = useState<string>();
  const [scientistAnswer, setScientistAnswer] = useState<HostedScientistAnswer>();
  const [scientistBusy, setScientistBusy] = useState(false);
  const [scientistError, setScientistError] = useState<string>();
  useEffect(() => {
    labJson<Reference>(`/references/${encodeURIComponent(params.dataset_id)}`)
      .then(setReference)
      .catch((caught: unknown) => setError(readableError(caught)));
  }, [params.dataset_id]);

  async function askScientist(purpose: "explain_result" | "explain_fragility" | "explain_channels" | "recommend_next_experiment") {
    setScientistBusy(true);
    setScientistError(undefined);
    try {
      let session = window.localStorage.getItem("evolens.hosted-session");
      if (!session) {
        session = window.crypto.randomUUID();
        window.localStorage.setItem("evolens.hosted-session", session);
      }
      const answer = await labJson<HostedScientistAnswer>("/hosted/scientist/reference", {
        method: "POST",
        headers: { "X-EvoLens-Session": session },
        body: JSON.stringify({ dataset_id: params.dataset_id, purpose }),
      });
      setScientistAnswer(answer);
    } catch (caught) {
      setScientistError(readableError(caught));
    } finally {
      setScientistBusy(false);
    }
  }

  return <LabShell>
    {error ? <Card><EmptyState icon="shield" title="Reference evidence unavailable" description={error} action={<Link className="button button-primary" href="/data">Open Data Lab</Link>}/></Card> : !reference ? <Card><div className="card-body">Loading public reference evidence…</div></Card> : <>
      <header className="page-header"><div className="page-header-main"><div className="eyebrow">Verified public experiment</div><h1>{reference.dataset.name}</h1><p>{reference.dataset.description}</p></div><div className="page-actions"><Badge tone="accent">Precomputed reference result</Badge><Badge tone={reference.assessment.status === "Fragile" ? "warning" : "success"}>{reference.assessment.status}</Badge></div></header>
      <Notice tone="warning"><strong>This is not a live run and not a project you created.</strong> {reference.claims_boundary}</Notice>
      <Card><div className="card-header"><div><h3>Compact scientific summary</h3><p>All values come from the pinned measured artifact.</p></div><Badge>{reference.assessment.policy_version}</Badge></div><div className="card-body"><div className="grid-4"><div className="metric"><span>Original bands</span><strong>{reference.dataset.bands}</strong></div><div className="metric"><span>Selected channels</span><strong>{reference.candidate.genome.channels.length}</strong></div><div className="metric"><span>Validation performance</span><strong>{primary(reference.candidate.validation_metrics)?.toFixed(4) ?? "Unavailable"}</strong></div><div className="metric metric-accent"><span>Held-out performance</span><strong>{primary(reference.candidate.test_metrics)?.toFixed(4) ?? "Unavailable"}</strong></div></div><div className="grid-3 section-tight"><div className="metric"><span>Compression</span><strong>{((1 - reference.candidate.genome.channels.length / reference.dataset.bands) * 100).toFixed(1)}%</strong></div><div className="metric"><span>Groups / scenes</span><strong>{reference.dataset.groups}</strong></div><div className="metric"><span>Physical validation</span><strong>Not performed</strong></div></div>{reference.assessment.reasons.map((reason) => <Notice key={reason} tone="warning">{reason}</Notice>)}</div></Card>

      <section className="section grid-2" id="design"><Card><div className="card-header"><div><h3>Selected channel responses</h3><p>Candidate Gaussian response specification.</p></div><Badge tone="success">Selected candidate</Badge></div><div className="card-body"><div className="channel-stack">{reference.candidate.genome.channels.map((channel, index) => <div className="channel-result" key={`${channel.center}-${index}`}><i style={{background:`hsl(${190 + index * 38} 72% 62%)`}}/><span><strong>Channel {index + 1}</strong><small>Exposure {channel.exposure.toFixed(3)}</small></span><b>{channel.center.toFixed(2)} nm</b><em>Bandwidth {channel.fwhm.toFixed(2)} nm</em></div>)}</div><div className="key-value"><span>Genome hash</span><code>{reference.candidate.genome_hash}</code></div></div></Card>
      <Card><div className="card-header"><div><h3>Provenance and rights</h3><p>Source identity is separate from local preparation state.</p></div><Badge tone={reference.dataset.availability.status === "ready" ? "success" : "warning"}>{reference.dataset.availability.status}</Badge></div><div className="card-body stack"><p>{reference.dataset.provenance}</p><div className="key-value"><span>License</span><strong>{reference.dataset.license}</strong></div><div className="key-value"><span>Commercial use</span><strong>{reference.dataset.commercial_use_status}</strong></div><div className="key-value"><span>Prepared dataset checksum</span><code>{reference.dataset.checksum_sha256}</code></div><div className="key-value"><span>Reference-result checksum</span><code>{reference.artifact_sha256}</code></div><a className="button button-secondary" href={reference.dataset.source} rel="noreferrer" target="_blank">Open authoritative source</a></div></Card></section>

      <section className="section" id="models"><SectionHeading eyebrow="Identical-split comparisons" title="Measured baselines" description="The selected compact sensor is not credited with performance from a separate full-spectrum model."/><Card><div className="table-wrap"><table className="data-table"><thead><tr><th>Design</th><th>Held-out primary</th><th>Interpretation</th></tr></thead><tbody>{reference.baselines.map((baseline, index) => <tr key={`${baseline.name ?? baseline.kind}-${index}`}><td>{String(baseline.name ?? baseline.kind ?? `Baseline ${index + 1}`).replaceAll("_", " ")}</td><td className="value">{primary(baseline.test_metrics ?? baseline.metrics)?.toFixed(4) ?? "Unavailable"}</td><td>{baseline.detail ?? "Measured on the persisted split."}</td></tr>)}</tbody></table></div></Card></section>

      <section className="section" id="verification"><SectionHeading eyebrow="Verification evidence" title="Robustness and channel ablation" description="These checks challenge the frozen candidate; they do not select a new design on the held-out split."/><div className="grid-2"><Card><div className="card-header"><div><h3>Calibration drift</h3><p>Repeated perturbation of selected response centers.</p></div><Badge tone="warning">Software stress test</Badge></div><div className="card-body stack">{reference.robustness.center_calibration_drift ? <><div className="grid-2"><div className="metric"><span>Original held-out</span><strong>{reference.robustness.center_calibration_drift.original.toFixed(4)}</strong></div><div className="metric"><span>Mean perturbed</span><strong>{reference.robustness.center_calibration_drift.perturbed.toFixed(4)}</strong></div></div><p className="body-copy">95% interval {reference.robustness.center_calibration_drift.confidence_interval_95?.map((value) => value.toFixed(4)).join(" – ") ?? "unavailable"}</p></> : <EmptyState icon="shield" title="Drift result unavailable" description="This reference artifact does not contain the requested stress test."/>}</div></Card><Card><div className="card-header"><div><h3>Remove-one-channel test</h3><p>Positive degradation means the omitted channel reduced performance.</p></div><Badge>Ablation</Badge></div><div className="table-wrap"><table className="data-table"><thead><tr><th>Channel</th><th>Center</th><th>Held-out</th><th>Change</th></tr></thead><tbody>{(reference.robustness.channel_ablation ?? []).map((item) => <tr key={item.channel_index}><td>{item.channel_index + 1}</td><td>{item.channel.center.toFixed(2)} nm</td><td className="value">{item.perturbed.toFixed(4)}</td><td>{item.absolute_degradation >= 0 ? "−" : "+"}{Math.abs(item.absolute_degradation).toFixed(4)}</td></tr>)}</tbody></table></div></Card></div></section>

      {reference.spatial.reference_rendering && reference.spatial.evolens_false_color && reference.spatial.ground_truth && reference.spatial.prediction && reference.spatial.error_mask && <section className="section" id="visual-evidence"><SectionHeading eyebrow="Visual evidence" title="One scene, five linked views" description="Every panel is rendered from arrays stored in the measured public artifact; the analytical false-color view is not literal human vision."/><div className="evidence-grid"><Card><div className="card-header"><div><h3>{reference.spatial.reference_label ?? "Reference rendering"}</h3><p>RGB-like scene context.</p></div></div><div className="card-body"><EvidenceCanvas data={reference.spatial.reference_rendering} mode="rgb" label="RGB-like rendering of the stored hyperspectral scene"/></div></Card><Card><div className="card-header"><div><h3>Evolved-eye false color</h3><p>{reference.spatial.false_color_notice}</p></div></div><div className="card-body"><EvidenceCanvas data={reference.spatial.evolens_false_color} mode="rgb" label="False-color rendering produced from the selected virtual sensor channels"/></div></Card><Card><div className="card-header"><div><h3>Ground truth</h3><p>Stored pixel labels.</p></div></div><div className="card-body"><EvidenceCanvas data={reference.spatial.ground_truth} mode="labels" label="Stored sea land and cloud ground-truth labels"/></div></Card><Card><div className="card-header"><div><h3>Evolved-eye prediction</h3><p>Frozen selected-eye model.</p></div></div><div className="card-body"><EvidenceCanvas data={reference.spatial.prediction} mode="labels" label="Selected-eye model prediction labels"/></div></Card><Card><div className="card-header"><div><h3>Error map</h3><p>Red pixels are held-out prediction errors.</p></div></div><div className="card-body"><EvidenceCanvas data={reference.spatial.error_mask} mode="error" label="Held-out error map with prediction errors in red"/></div></Card></div></section>}

      <section className="section" id="scientist"><SectionHeading eyebrow="Bounded scientific interpretation" title="Ask GPT-5.6 about this evidence" description="The model receives compact metrics, selected channel parameters, verification status, and artifact identity—not raw spectra or server files."/>{HOSTED_REFERENCE ? <Card><div className="card-body stack"><div className="button-row"><button className="button button-secondary" disabled={scientistBusy} onClick={() => void askScientist("explain_result")}>Explain this result</button><button className="button button-secondary" disabled={scientistBusy} onClick={() => void askScientist("explain_fragility")}>Why is it fragile?</button><button className="button button-secondary" disabled={scientistBusy} onClick={() => void askScientist("explain_channels")}>What do the channels mean?</button><button className="button button-primary" disabled={scientistBusy} onClick={() => void askScientist("recommend_next_experiment")}>Recommend the next experiment</button></div>{scientistBusy && <p>Reviewing bounded reference evidence…</p>}{scientistError && <Notice tone="error">{scientistError}</Notice>}{scientistAnswer && <><Notice tone={scientistAnswer.mode === "live" ? "info" : "warning"}><strong>{scientistAnswer.mode === "live" ? "Live GPT-5.6 interpretation" : "Offline sample — live GPT-5.6 disabled"}</strong><br/>{scientistAnswer.answer}</Notice><p className="faint-copy">{scientistAnswer.scientific_boundary} {scientistAnswer.usage.calls_remaining} hosted call(s) remain in this browser session.</p></>}</div></Card> : <Card><div className="card-body"><p>Open the project Scientist to ask contextual questions about a mutable local evidence chain.</p><Link className="button button-primary" href="/scientist">Open GPT-5.6 Scientist</Link></div></Card>}</section>

      <section className="section" id="export"><SectionHeading eyebrow="Reproducible handoff" title="Download the immutable reference package" description="The archive contains the measured result, dataset manifest, checksums, attribution, and the physical-validation boundary."/><Card><div className="card-body"><a className="button button-primary" href={`${API_URL}/hosted/references/${encodeURIComponent(reference.dataset.id)}/export`}>Download public reference export</a></div></Card></section>

      <section className="section"><SectionHeading eyebrow="Search evidence" title="Persisted generation record"/><Card><div className="table-wrap"><table className="data-table"><thead><tr><th>Generation</th><th>Evaluated candidates</th><th>Best validation</th><th>Robustness</th></tr></thead><tbody>{reference.generations.map((generation) => <tr key={generation.generation}><td>{generation.generation}</td><td>{generation.evaluated ?? "Unavailable"}</td><td className="value">{generation.primary_metric?.toFixed(4) ?? "Unavailable"}</td><td>{generation.robustness?.toFixed(4) ?? "Unavailable"}</td></tr>)}</tbody></table></div><div className="card-footer-inline"><Link className="button button-primary" href="/projects">Create a project with your own scientific goal</Link><Link className="button button-secondary" href="/data">Review public datasets</Link></div></Card></section>
    </>}
  </LabShell>;
}
