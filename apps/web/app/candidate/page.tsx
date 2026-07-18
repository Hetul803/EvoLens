"use client";

import { useState } from "react";
import Link from "next/link";
import { LabShell } from "@/components/lab-shell";
import { useLab } from "@/components/lab-provider";
import { SpectralResponseChart } from "@/components/charts";
import { Badge, Button, Card, EmptyState, Metric, Notice, SectionHeading } from "@/components/ui";
import { Icon } from "@/components/icons";
import { api, getNumber, getObject } from "@/lib/api";
import type { Candidate, Channel, Metrics } from "@/lib/types";

function overlap(a: Channel, b: Channel) {
  const sigmaA = a.fwhm / 2.355;
  const sigmaB = b.fwhm / 2.355;
  const combined = 2 * (sigmaA ** 2 + sigmaB ** 2);
  return Math.exp(-((a.center - b.center) ** 2) / combined);
}

function format(value?: number) { return value === undefined ? "Not reported" : value.toFixed(3); }

function MetricSet({ candidate }: { candidate: Candidate }) {
  return <div className="grid-4 candidate-metrics">
    <Metric accent label={candidate.validation.primaryLabel} value={format(candidate.validation.primary)} detail="Candidate-selection validation split"/>
    {candidate.validation.secondary.slice(0,2).map((metric)=><Metric key={metric.label} label={metric.label} value={format(metric.value)} detail="Same frozen validation split"/>)}
    <Metric label="Robustness" value={format(candidate.validation.robustness)} detail="Separate objective; never blended into score"/>
    {candidate.test && <Metric label={`Final test · ${candidate.test.primaryLabel}`} value={format(candidate.test.primary)} detail="Opened once after selection was frozen"/>}
  </div>;
}

function ClassificationEvidence({ label, metrics }: { label: string; metrics?: Metrics }) {
  if (!metrics?.perClass?.length || !metrics.confusionMatrix?.length) return null;
  return <Card><div className="card-header"><div><h3>{label} class evidence</h3><p>Per-class precision, recall, F1, support, and confusion counts</p></div><Badge tone={label === "Held-out test" ? "warning" : "success"}>Measured</Badge></div><div className="card-body classification-evidence"><div className="class-metric-table"><div className="class-metric-head"><span>Class</span><span>Precision</span><span>Recall</span><span>F1</span><span>N</span></div>{metrics.perClass.map(item=><div key={item.label}><strong>{item.label}</strong><span>{item.precision.toFixed(3)}</span><span>{item.recall.toFixed(3)}</span><span>{item.f1.toFixed(3)}</span><span>{item.support}</span></div>)}</div><div className="confusion-block"><span>Confusion matrix · rows true / columns predicted</span><div className="confusion-grid" style={{gridTemplateColumns:`repeat(${metrics.confusionMatrix.length},1fr)`}}>{metrics.confusionMatrix.flatMap((row,rowIndex)=>row.map((value,columnIndex)=><b key={`${rowIndex}-${columnIndex}`} className={rowIndex===columnIndex?"diagonal":""}>{value}</b>))}</div></div></div></Card>;
}

export default function CandidatePage() {
  const { selectedCandidate, candidates, selectCandidate, dataset, baselines, runId, config, source } = useLab();
  const [ablationChannel, setAblationChannel] = useState<string>();
  const [ablationResult, setAblationResult] = useState<{ channel: string; primary?: number; degradation?: number }>();
  const [ablationError, setAblationError] = useState<string>();

  async function runAblation(channelId: string) {
    if (!runId || !selectedCandidate) return;
    setAblationChannel(channelId); setAblationError(undefined); setAblationResult(undefined);
    try {
      const raw = await api.runRobustness(runId, { experiment_type: "channel_ablation", candidate_id: selectedCandidate.id, channel_id: channelId });
      const index = selectedCandidate.channels.findIndex((channel) => channel.id === channelId);
      const ablations = Array.isArray(raw.channel_ablation) ? raw.channel_ablation : [];
      const result = getObject(ablations[index]);
      const metrics = getObject(result.metrics);
      setAblationResult({
        channel: channelId,
        primary: getNumber(result.perturbed ?? metrics.r2 ?? metrics.balanced_accuracy),
        degradation: getNumber(result.absolute_degradation),
      });
    } catch (caught) {
      setAblationError(caught instanceof Error ? caught.message : "The ablation could not be executed.");
    } finally { setAblationChannel(undefined); }
  }

  if (!selectedCandidate) return <LabShell><div className="page-header"><div className="page-header-main"><div className="eyebrow">Stage 03 · Candidate eye</div><h1>Inspect the selected virtual sensor.</h1></div></div><Card><EmptyState icon="eye" title="No measured candidate selected" description="A candidate appears only after the API returns a reproducible artifact or a completed live evolution." action={<Link className="button button-primary" href="/">Launch laboratory</Link>}/></Card></LabShell>;

  const warnings = [
    selectedCandidate.overlap > .25 ? "Pairwise response overlap exceeds the current proxy threshold." : undefined,
    selectedCandidate.channels.some(channel => channel.fwhm <= config.minFwhm + 2) ? "At least one channel is close to the configured minimum FWHM." : undefined,
    selectedCandidate.manufacturingPenalty > .2 ? "Manufacturing-proxy penalty is elevated." : undefined,
  ].filter((warning): warning is string => Boolean(warning));
  const spectralUnit = dataset?.wavelengthVerified ? "nm" : "band index";

  return <LabShell>
    <div className="page-header"><div className="page-header-main"><div className="eyebrow">Stage 03 · Candidate eye</div><h1>A compact eye, measured from every angle.</h1><p>Inspect the selected genome, task-aware validation, final test status, response overlap, baselines, ablation evidence, and reproducibility manifest.</p></div><div className="page-actions"><select aria-label="Select candidate" className="select candidate-select-control" value={selectedCandidate.id} onChange={(event)=>selectCandidate(event.target.value)}>{candidates.map(candidate=><option value={candidate.id} key={candidate.id}>#{candidate.rank} · {candidate.id}</option>)}</select><Link className="button button-primary" href="/vision">See through this eye <Icon name="arrow"/></Link></div></div>
    <div className="candidate-identity"><div><span className="candidate-aperture"><Icon name="eye" size={28}/></span><div><span>Selected Pareto candidate</span><h2>{selectedCandidate.id}</h2><code>{selectedCandidate.genomeHash}</code></div></div><div className="candidate-tags"><Badge tone="success">Rank #{selectedCandidate.rank}</Badge><Badge tone="accent">{selectedCandidate.channels.length} channels</Badge><Badge>{source === "precomputed" ? "Real public · reproducible" : "Live measured"}</Badge></div></div>
    <MetricSet candidate={selectedCandidate}/>

    {selectedCandidate.validation.task === "classification" && <section className="section grid-2"><ClassificationEvidence label="Validation" metrics={selectedCandidate.validation}/><ClassificationEvidence label="Held-out test" metrics={selectedCandidate.test}/></section>}

    <section className="section split-main">
      <Card><div className="card-header"><div><h3>Spectral response geometry</h3><p>Normalized Gaussian channels sampled over the source wavelength grid</p></div><Badge>Genome v1</Badge></div><div className="card-body"><SpectralResponseChart candidate={selectedCandidate} dataset={dataset}/>{!dataset?.wavelengthVerified&&<Notice tone="warning">Band-index sensor design · not yet hardware-ready · exact wavelength calibration required.</Notice>}<div className="channel-legend">{selectedCandidate.channels.map(channel=><div className="channel-pill" key={channel.id}><i style={{color:channel.color,background:channel.color}}/><strong>{channel.id}</strong><span>{channel.center.toFixed(1)} {spectralUnit} · {channel.fwhm.toFixed(1)} FWHM</span></div>)}</div></div></Card>
      <div className="stack"><Card><div className="card-header"><div><h3>Engineering proxy review</h3><p>Simplified checks, not manufacturability certification</p></div><Icon name="shield"/></div><div className="card-body">{warnings.length ? <div className="warning-list">{warnings.map(warning=><Notice key={warning} tone="warning">{warning}</Notice>)}</div> : <Notice>Candidate passes configured virtual response constraints. This does not establish that the design can be fabricated or calibrated.</Notice>}<div className="divider"/><div className="key-value"><span>Spectral overlap objective</span><strong>{selectedCandidate.overlap.toFixed(3)}</strong></div><div className="key-value"><span>Manufacturing proxy penalty</span><strong>{selectedCandidate.manufacturingPenalty.toFixed(3)}</strong></div><div className="key-value"><span>Exposure budget</span><strong>{selectedCandidate.channels.reduce((sum,channel)=>sum+channel.exposure,0).toFixed(2)}</strong></div></div></Card>
      <Card><div className="card-header"><div><h3>Lineage</h3><p>Canonical genome ancestry</p></div><Icon name="spark"/></div><div className="card-body"><div className="key-value"><span>Parents</span><strong>{selectedCandidate.parents.join(" + ") || "Not reported"}</strong></div><div className="key-value"><span>Mutation</span><strong>{selectedCandidate.mutation}</strong></div></div></Card></div>
    </section>

    <section className="section grid-2">
      <Card><div className="card-header"><div><h3>Baseline comparison</h3><p>Identical group-aware split and estimator policy</p></div><Badge tone="success">Measured only</Badge></div><div className="card-body">{baselines.length ? <div className="baseline-bars">{baselines.map(baseline=><div className={`baseline-row ${baseline.accent?"accent":""}`} key={baseline.name}><div><strong>{baseline.name}</strong><span>{baseline.detail}</span></div><div className="baseline-track"><i style={{width:`${Math.max(0,Math.min(100,baseline.primary*100))}%`}}/></div><b>{baseline.primary.toFixed(3)}</b></div>)}</div> : <EmptyState title="Baselines not reported" description="No comparison values are shown until the engine evaluates baselines on the identical frozen split."/>}</div></Card>
      <Card><div className="card-header"><div><h3>Channel overlap matrix</h3><p>Analytic overlap of the returned Gaussian responses</p></div><Badge>Computed from genome</Badge></div><div className="card-body overlap-wrap"><div className="overlap-matrix" style={{gridTemplateColumns:`32px repeat(${selectedCandidate.channels.length},1fr)`}}><span/>{selectedCandidate.channels.map(channel=><strong key={channel.id}>{channel.id}</strong>)}{selectedCandidate.channels.flatMap((row,rowIndex)=>[<strong key={`${row.id}-label`}>{row.id}</strong>,...selectedCandidate.channels.map((column,columnIndex)=>{const value=rowIndex===columnIndex?1:overlap(row,column);return <span key={`${row.id}-${column.id}`} style={{background:`rgba(95,224,175,${.03+value*.45})`}}>{value.toFixed(2)}</span>})])}</div></div></Card>
    </section>

    <section className="section">
      <SectionHeading eyebrow="Robustness laboratory" title="Disable one channel" description="Each action requests a deterministic channel-ablation experiment from the API. The result shown is returned evidence, never a browser estimate."/>
      <Card><div className="card-body ablation-grid">{selectedCandidate.channels.map(channel=><div className={`ablation-card ${ablationResult?.channel===channel.id?"result":""}`} key={channel.id}><div><i style={{background:channel.color}}/><span>{channel.id}</span><strong>{channel.center.toFixed(0)} {spectralUnit}</strong></div><p>{ablationResult?.channel===channel.id ? (ablationResult.primary !== undefined ? `${selectedCandidate.validation.primaryLabel}: ${ablationResult.primary.toFixed(3)}` : "Experiment completed; primary metric was not reported.") : "Measure performance without this response channel."}</p>{ablationResult?.channel===channel.id && ablationResult.degradation !== undefined && <Badge tone="warning">Δ {ablationResult.degradation.toFixed(3)}</Badge>}<Button disabled={!runId||Boolean(ablationChannel)} onClick={()=>void runAblation(channel.id)} variant="secondary">{ablationChannel===channel.id?"Executing…":`Disable ${channel.id}`}</Button></div>)}</div>{ablationError&&<div className="card-body"><Notice tone="error">{ablationError}</Notice></div>}</Card>
    </section>

    <section className="section"><SectionHeading eyebrow="Reproducibility" title="Frozen run manifest"/><Card className="manifest-grid"><div><span>Run ID</span><code>{runId ?? "Not reported"}</code></div><div><span>Dataset</span><strong>{dataset?.name ?? "Not reported"}</strong></div><div><span>Split seed</span><strong>{config.seed}</strong></div><div><span>Estimator</span><strong>{config.estimator.replace("_"," ")}</strong></div><div><span>Genome hash</span><code>{selectedCandidate.genomeHash}</code></div><div><span>Test status</span><strong>{selectedCandidate.test ? "Opened after selection freeze" : "Not reported / remains sealed"}</strong></div></Card></section>
  </LabShell>;
}
