"use client";

import Link from "next/link";
import { useState } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Card, EmptyState, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

type MeasuredModel = {
  validation_metrics?: Record<string, number>;
  test_metrics?: Record<string, number>;
  validation_primary?: number;
  test_primary?: number;
  source_bands?: number;
  input_dimensionality?: number;
  model_size_bytes?: number;
  training_seconds?: number;
};

function finalResult(result?: Record<string, unknown>): MeasuredModel {
  const final = result?.final;
  return (final && typeof final === "object" ? final : result ?? {}) as MeasuredModel;
}

export default function CandidatePage() {
  const { aggregate, projectId, refreshProjectAggregate } = useCompleteLab();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const design = aggregate?.selected_sensor_design;
  const model = aggregate?.selected_model;
  const selectedMetrics = finalResult(model?.result);
  const reference = model?.reference_model_id ? aggregate?.versions.models.find((item) => item.id === model.reference_model_id) : undefined;
  const referenceMetrics = finalResult(reference?.result);
  const channels = design?.result?.channels ?? [];
  const sourceBands = selectedMetrics.source_bands;
  const assessment = aggregate?.selected_verification?.assessment ?? design?.assessment;

  async function selectDesign(id: string) {
    if (!projectId || id === design?.id) return;
    if (!window.confirm("Selecting another design creates a new active version and clears downstream model, verification, inference, and export selections. Continue?")) return;
    setBusy(true);
    setError(undefined);
    try {
      await labJson(`/lab/projects/${encodeURIComponent(projectId)}/channels/${encodeURIComponent(id)}/select`, { method: "POST" });
      await refreshProjectAggregate();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  if (!design) return <LabShell><header className="page-header"><div className="page-header-main"><div className="eyebrow">Candidate virtual sensor</div><h1>Inspect selected design evidence.</h1></div></header><Card><EmptyState icon="eye" title="No selected candidate" description="Run or select a persistent design version first. Public reference candidates remain clearly separated from your projects." action={<Link className="button button-primary" href="/design">Open Design Lab</Link>}/></Card></LabShell>;

  const validation = selectedMetrics.validation_primary ?? design.result?.validation_score;
  const heldOut = selectedMetrics.test_primary;
  const generalizationGap = validation !== undefined && heldOut !== undefined ? validation - heldOut : undefined;
  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Selected candidate virtual sensor</div><h1>Measured evidence and limitations.</h1><p>This page combines the immutable design specification with downstream model and verification evidence only when those records point to this exact design.</p></div><div className="page-actions"><label className="sr-only" htmlFor="candidate-version">Candidate version</label><select className="select candidate-select-control" disabled={busy} id="candidate-version" onChange={(event) => void selectDesign(event.target.value)} value={design.id}>{aggregate?.versions.sensor_designs.filter((item) => item.relationship_status === "linked").map((item) => <option key={item.id} value={item.id}>{item.method.replaceAll("_", " ")} · {item.id.slice(0, 8)}</option>)}</select><Link className="button button-primary" href="/vision">Open visual evidence</Link></div></header>
    {error && <Notice tone="error">{error}</Notice>}
    <div className="candidate-identity"><div><span className="candidate-aperture">{channels.length}</span><div><span>Selected candidate</span><h2>{design.method.replaceAll("_", " ")}</h2><code>{design.id}</code></div></div><div className="candidate-tags"><Badge tone={assessment?.status === "Fragile" ? "warning" : "success"}>{assessment?.status ?? "Not evaluated"}</Badge><Badge tone="accent">{channels.length} channels</Badge><Badge>Virtual sensor · physical validation pending</Badge></div></div>

    <section className="section"><SectionHeading eyebrow="Compact scientific summary" title="What this candidate currently supports"/><Card><div className="card-body"><div className="grid-4"><div className="metric"><span>Original bands</span><strong>{sourceBands ?? "Unavailable"}</strong></div><div className="metric"><span>Selected channels</span><strong>{channels.length}</strong></div><div className="metric"><span>Validation performance</span><strong>{validation?.toFixed(4) ?? "Unavailable"}</strong></div><div className="metric metric-accent"><span>Held-out performance</span><strong>{heldOut?.toFixed(4) ?? "Unavailable"}</strong></div></div><div className="grid-4 section-tight"><div className="metric"><span>Compression</span><strong>{sourceBands ? `${((1 - channels.length / sourceBands) * 100).toFixed(1)}%` : "Unavailable"}</strong></div><div className="metric"><span>Generalization gap</span><strong>{generalizationGap?.toFixed(4) ?? "Unavailable"}</strong></div><div className="metric"><span>Full-spectrum held-out</span><strong>{referenceMetrics.test_primary?.toFixed(4) ?? "Unavailable"}</strong></div><div className="metric"><span>Verification</span><strong>{aggregate?.selected_verification?.assessment?.status ?? "Not run"}</strong></div></div>{assessment?.reasons.map((reason) => <Notice tone="warning" key={reason}>{reason}</Notice>)}</div></Card></section>

    <section className="section grid-2"><Card><div className="card-header"><div><h3>Spectral response specification</h3><p>Gaussian responses applied to every source spectrum.</p></div><Badge>{design.response_curve ? "Persisted response matrix" : "Specification only"}</Badge></div><div className="card-body"><div className="channel-stack">{channels.map((channel, index) => <div className="channel-result" key={`${channel.center}-${index}`}><i style={{background:`hsl(${195 + index * 36} 72% 62%)`}}/><span><strong>Channel {index + 1}</strong><small>Exposure {channel.exposure.toFixed(3)}</small></span><b>{channel.center.toFixed(2)}</b><em>Bandwidth {channel.fwhm.toFixed(2)}</em></div>)}</div><div className="key-value"><span>Compact-input checksum</span><code>{design.transformed_input_checksum}</code></div><div className="key-value"><span>Split version</span><code>{design.split_version_id}</code></div></div></Card>
    <Card><div className="card-header"><div><h3>Baseline comparison</h3><p>Missing comparisons are explicit.</p></div><Badge tone="accent">Identical split required</Badge></div><div className="card-body"><div className="baseline-list"><div className="key-value"><span>Selected-eye model</span><strong>{heldOut?.toFixed(4) ?? "Unavailable"}</strong></div><div className="key-value"><span>Full-spectrum reference</span><strong>{referenceMetrics.test_primary?.toFixed(4) ?? "Unavailable"}</strong></div><div className="key-value"><span>Random channels</span><strong>Unavailable for this run</strong></div><div className="key-value"><span>Evenly spaced channels</span><strong>Unavailable for this run</strong></div><div className="key-value"><span>RGB-like channels</span><strong>Unavailable for this run</strong></div></div><Notice>Unavailable values are not inferred from another artifact. Run a compatible baseline experiment to add them.</Notice></div></Card></section>

    <section className="section grid-2"><Card><div className="card-header"><div><h3>Verification and robustness</h3><p>Post-selection challenges of the exact model/design pair.</p></div></div><div className="card-body">{aggregate?.selected_verification?.report ? <div className="result-json"><code>{JSON.stringify({ robustness: aggregate.selected_verification.report.robustness, statistical_evidence: aggregate.selected_verification.report.statistical_evidence, calibration: aggregate.selected_verification.report.calibration }, null, 2)}</code></div> : <EmptyState title="Verification unavailable" description="Run Verification Lab after comparing models." action={<Link className="button button-secondary" href="/verification">Open Verification Lab</Link>}/>}</div></Card><Card><div className="card-header"><div><h3>Channel ablation</h3><p>Scientific evidence, not a browser estimate.</p></div></div><div className="card-body"><EmptyState title="Ablation not measured for this candidate" description="The selected model remains usable, but channel importance must remain unavailable until a deterministic ablation job is stored."/></div></Card></section>

    <section className="section"><SectionHeading eyebrow="Reproducibility" title="Immutable identities"/><Card className="manifest-grid"><div><span>Project</span><code>{projectId}</code></div><div><span>Dataset version</span><code>{design.dataset_version_id}</code></div><div><span>Preprocessing version</span><code>{design.preprocessing_version_id}</code></div><div><span>Split version</span><code>{design.split_version_id}</code></div><div><span>Design ID</span><code>{design.id}</code></div><div><span>Selected model</span><code>{model?.id ?? "Not trained"}</code></div><div><span>Full-spectrum reference</span><code>{reference?.id ?? "Not trained"}</code></div><div><span>Physical validation</span><strong>Not performed</strong></div></Card></section>
  </LabShell>;
}
