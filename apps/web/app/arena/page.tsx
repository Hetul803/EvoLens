"use client";

import Link from "next/link";
import { useState } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, EmptyState, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

export default function ArenaPage() {
  const { aggregate, refreshProjectAggregate } = useCompleteLab();
  const designs = aggregate?.versions.sensor_designs ?? [];
  const selected = aggregate?.selected_sensor_design;
  const [selectedId, setSelectedId] = useState<string>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const shown = designs.find((item) => item.id === selectedId) ?? selected ?? designs[0];
  const trace = shown?.result?.trace ?? [];
  const activeJob = aggregate?.jobs.find((job) => job.job_type === "sensor_design" && ["queued", "running", "cancelling"].includes(job.status));

  async function cancel() {
    if (!activeJob) return;
    setBusy(true);
    setError(undefined);
    try {
      await labJson(`/lab/jobs/${encodeURIComponent(activeJob.id)}/cancel`, { method: "POST" });
      await refreshProjectAggregate();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Persistent Design Lab run evidence</div><h1>Design runs</h1><p>Inspect saved configurations, validation traces, response specifications, status, and provenance. Completed results reload from the project database; held-out test evidence is not used for design selection.</p></div><div className="page-actions">{activeJob && <Button disabled={busy} onClick={() => void cancel()} variant="danger">Request cancellation</Button>}<Link className="button button-secondary" href="/design">Configure a new design</Link><Link className="button button-primary" href="/candidate">Inspect selected candidate</Link></div></header>
    {error && <Notice tone="error">{error}</Notice>}
    {!aggregate ? <Card><EmptyState icon="database" title="Choose a project" description="Design runs are project-scoped and cannot be recovered from browser memory alone." action={<Link className="button button-primary" href="/projects">Open projects</Link>}/></Card> : !shown ? <Card><EmptyState icon="arena" title="No persistent design runs" description="Start in Design Lab. Public reference evidence is available separately and is never presented as your live run." action={<Link className="button button-primary" href="/design">Open Design Lab</Link>}/></Card> : <>
      <Card><div className="card-header"><div><h3>Run version</h3><p>Select any immutable design version.</p></div><Badge tone={shown.id === selected?.id ? "success" : "neutral"}>{shown.id === selected?.id ? "Selected candidate" : "Historical version"}</Badge></div><div className="card-body"><label className="sr-only" htmlFor="design-version">Design version</label><select className="select" id="design-version" onChange={(event) => setSelectedId(event.target.value)} value={shown.id}>{designs.map((design) => <option key={design.id} value={design.id}>{design.created_at} · {design.method.replaceAll("_", " ")} · {design.id.slice(0, 8)}</option>)}</select><div className="manifest-grid section-tight"><div><span>Design ID</span><code>{shown.id}</code></div><div><span>Dataset version</span><code>{shown.dataset_version_id}</code></div><div><span>Split version</span><code>{shown.split_version_id}</code></div><div><span>Relationship</span><strong>{shown.relationship_status.replaceAll("_", " ")}</strong></div><div><span>Method</span><strong>{shown.method.replaceAll("_", " ")}</strong></div><div><span>Status</span><strong>{shown.status}</strong></div></div></div></Card>
      {activeJob && <Notice tone="info"><strong>{activeJob.stage.replaceAll("_", " ")}</strong> · {Math.round(activeJob.progress * 100)}%. Interrupted work is never shown as completed.</Notice>}
      <section className="section grid-2"><Card><div className="card-header"><div><h3>Validation trace</h3><p>Method-specific saved search evidence.</p></div><Badge>Test sealed</Badge></div><div className="table-wrap">{trace.length ? <table className="data-table"><thead><tr><th>Step</th><th>Measured values</th></tr></thead><tbody>{trace.map((item, index) => <tr key={index}><td>{index + 1}</td><td><code>{JSON.stringify(item)}</code></td></tr>)}</tbody></table> : <EmptyState title="Trace not reported" description="This method returned a final measured design but no step-level trace."/>}</div></Card><Card><div className="card-header"><div><h3>Selected response specification</h3><p>Exact compact-measurement transform.</p></div><Badge tone="accent">{shown.result?.channels?.length ?? 0} channels</Badge></div><div className="card-body stack">{shown.result?.channels?.map((channel, index) => <div className="channel-result" key={`${channel.center}-${index}`}><i style={{background:`hsl(${195 + index * 36} 70% 62%)`}}/><span><strong>Channel {index + 1}</strong><small>Exposure {channel.exposure.toFixed(3)}</small></span><b>{channel.center.toFixed(2)}</b><em>Bandwidth {channel.fwhm.toFixed(2)}</em></div>)}<div className="key-value"><span>Transformed-input checksum</span><code>{shown.transformed_input_checksum}</code></div></div></Card></section>
      <section className="section"><SectionHeading eyebrow="Provenance" title="Frozen run payload"/><Card><div className="result-json"><span>Measured result</span><code>{JSON.stringify(shown.result, null, 2)}</code><span>Response manifest</span><code>{JSON.stringify(shown.response_curve, null, 2)}</code></div></Card></section>
    </>}
  </LabShell>;
}
