"use client";

import Link from "next/link";
import { useState } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, EmptyState, LoadingDots, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

type ChannelResult = {
  id: string;
  method: string;
  channels: Array<{ center: number; fwhm: number; exposure: number; source_band_index?: number }>;
  validation_score: number;
  validation_metrics: Record<string, number>;
  test_metrics: null;
  selection_split: string;
  trace?: Array<Record<string, unknown>>;
  seed: number;
};

export default function DesignLabPage() {
  const { capabilities, projectId, datasetId, currentProject } = useCompleteLab();
  const [method, setMethod] = useState("mutual_information");
  const [channels, setChannels] = useState(4);
  const [trials, setTrials] = useState(8);
  const [seed, setSeed] = useState(42);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [result, setResult] = useState<ChannelResult>();
  const methods = capabilities?.channel_methods ?? [];

  async function discover() {
    if (!datasetId) return;
    setBusy(true);
    setError(undefined);
    try {
      const value = await labJson<ChannelResult>("/lab/channels", {
        method: "POST",
        body: JSON.stringify({
          project_id: projectId ?? null,
          dataset_id: datasetId,
          method,
          task_type: currentProject?.task_type ?? "classification",
          channels,
          seed,
          trials,
          budget: { epochs: 8, patience: 3, batch_size: 64, maximum_training_samples: 8000, maximum_trials: trials, device: "cpu" },
        }),
      });
      setResult(value);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Compact sensing search</div><h1>Design Lab</h1><p>Compare evolutionary, greedy, filter, embedded, surrogate, random, and differentiable routes. Every independent design selects on the validation split only; the held-out test remains unavailable here.</p></div><div className="page-actions"><Link className="button button-secondary" href="/arena">Open NSGA-II arena</Link></div></header>
    {!datasetId && <Notice tone="warning">Map data in the <Link href="/data"><u>Data Lab</u></Link> or attach a public showcase before channel discovery.</Notice>}
    {error && <Notice tone="error">{error}</Notice>}
    <div className="split-main section-tight">
      <Card>
        <div className="card-header"><div><h3>Independent discovery route</h3><p>One fixed method and deterministic seed per experiment.</p></div><Badge tone="accent">Validation only</Badge></div>
        <div className="card-body lab-form">
          <div className="field"><label htmlFor="design-method">Method</label><select className="select" id="design-method" onChange={(event) => setMethod(event.target.value)} value={method}>{methods.filter((item) => item.id !== "nsga2_gaussian").map((item) => <option key={item.id} value={item.id}>{item.id.replaceAll("_", " ")} · {item.family}</option>)}</select></div>
          <div className="grid-3"><div className="field"><label htmlFor="channel-count">Channels</label><input className="input" id="channel-count" max={12} min={1} onChange={(event) => setChannels(Number(event.target.value))} type="number" value={channels}/></div><div className="field"><label htmlFor="design-trials">Trials</label><input className="input" id="design-trials" max={50} min={3} onChange={(event) => setTrials(Number(event.target.value))} type="number" value={trials}/></div><div className="field"><label htmlFor="design-seed">Seed</label><input className="input" id="design-seed" min={0} onChange={(event) => setSeed(Number(event.target.value))} type="number" value={seed}/></div></div>
          <Notice tone="warning">Channel centers are candidate virtual-sensor parameters derived in software. Physical detectability, calibration, optical tolerances, and hardware validation remain out of scope.</Notice>
          <Button disabled={!datasetId || busy} icon="spark" onClick={() => void discover()}>{busy ? <LoadingDots label="Discovering channels"/> : "Run validation-safe discovery"}</Button>
        </div>
      </Card>
      <Card>
        <div className="card-header"><div><h3>Method catalog</h3><p>{methods.length} routes, including the established evolutionary engine.</p></div></div>
        <div className="method-list">{methods.map((item) => <div key={item.id}><span><strong>{item.id.replaceAll("_", " ")}</strong><small>{String(item.implementation ?? "trusted engine")}</small></span><Badge>{item.family}</Badge></div>)}</div>
      </Card>
    </div>

    <section className="section"><SectionHeading eyebrow="Experiment output" title="Candidate virtual channels" description="No test metric is returned by this endpoint by design."/>
      {!result ? <Card><EmptyState icon="eye" title="No discovery result yet" description="Choose a route and run a deterministic validation experiment."/></Card> : <Card>
        <div className="card-header"><div><h3>{result.method.replaceAll("_", " ")}</h3><p>Seed {result.seed} · selection split {result.selection_split}</p></div><Badge tone="success">Test sealed</Badge></div>
        <div className="card-body"><div className="grid-4">{result.channels.map((channel, index) => <div className="channel-result" key={`${channel.center}-${index}`}><i style={{background:`hsl(${200 + index * 35} 70% 65%)`}}/><span><strong>C{index + 1}</strong><small>{channel.source_band_index === undefined ? "Differentiable Gaussian" : `Source band ${channel.source_band_index}`}</small></span><b>{channel.center.toFixed(2)}</b><em>FWHM {channel.fwhm.toFixed(2)}</em></div>)}</div><div className="result-banner"><span>Validation score</span><strong>{result.validation_score.toFixed(4)}</strong><small>{JSON.stringify(result.validation_metrics)}</small></div><div className="card-footer-inline"><Link className="button button-primary" href="/models">Compare predictive models</Link><Link className="button button-secondary" href="/candidate">Inspect evolutionary candidate</Link></div></div>
      </Card>}
    </section>
  </LabShell>;
}
