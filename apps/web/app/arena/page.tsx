"use client";

import Link from "next/link";
import { LabShell } from "@/components/lab-shell";
import { useLab } from "@/components/lab-provider";
import { EvolutionChart, ParetoChart, SpectralResponseChart } from "@/components/charts";
import { Badge, Button, Card, EmptyState, Metric, Notice, SectionHeading } from "@/components/ui";
import { Icon } from "@/components/icons";

function formatMetric(value?: number) {
  return value === undefined ? "Not reported" : value.toFixed(3);
}

export default function ArenaPage() {
  const {
    phase, source, artifactLabel, generations, candidates, dataset, selectedCandidate,
    selectCandidate, config, cancelRun, error, clearError,
  } = useLab();
  const latest = generations.at(-1);
  const progress = latest ? Math.min(100, ((latest.generation + 1) / config.generations) * 100) : 0;
  const hasRun = phase === "running" || generations.length > 0 || candidates.length > 0;

  return <LabShell>
    <div className="page-header">
      <div className="page-header-main"><div className="eyebrow">Stage 02 · Evolution arena</div><h1>Watch candidate eyes compete.</h1><p>Every point is returned by the deterministic engine. Selection uses isolated validation groups; held-out test data stays sealed until the winner is frozen.</p></div>
      <div className="page-actions">{phase === "running" ? <Button icon="pause" onClick={() => void cancelRun()} variant="danger">Cancel run</Button> : <Link className="button button-secondary" href="/">Configure another run</Link>}<Link className="button button-primary" href="/candidate">Inspect winner <Icon name="arrow"/></Link></div>
    </div>

    <div className="arena-status">
      <div className="arena-status-title"><div><Badge tone={phase === "running" ? "live" : source === "precomputed" ? "success" : "neutral"}>{phase === "running" ? "Measured live run" : source === "precomputed" ? "Real public · reproducible" : "No run"}</Badge>{artifactLabel && <span>{artifactLabel}</span>}</div><strong>{phase === "running" ? `Generation ${latest?.generation ?? 0} of ${config.generations}` : phase === "complete" ? "Evolution complete" : "Arena waiting"}</strong></div>
      <div className="progress-track"><div className="progress-fill" style={{ width: `${phase === "complete" ? 100 : progress}%` }}/></div><div className="progress-meta"><span>{latest ? `${latest.evaluated.toLocaleString()} candidates evaluated` : "No evaluations received"}</span><span>{phase === "running" ? `${Math.round(progress)}%` : phase === "complete" ? "Manifest frozen" : "—"}</span></div>
    </div>

    {error && <div className="section"><Notice tone="error"><div>{error} <button className="inline-button" onClick={clearError}>Dismiss</button></div></Notice></div>}

    {!hasRun ? <Card className="arena-empty"><EmptyState icon="arena" title="The arena has no measured run" description="Return to Launch Laboratory to prepare a reproducible public artifact or start a live mini evolution." action={<Link className="button button-primary" href="/">Open Launch Laboratory</Link>}/></Card> : <>
      <div className="grid-4 arena-metrics">
        <Metric label="Current generation" value={latest ? String(latest.generation) : "Not reported"} detail={`Configured maximum ${config.generations}`}/>
        <Metric accent label={latest?.primaryLabel ?? selectedCandidate?.validation.primaryLabel ?? "Primary metric"} value={formatMetric(latest?.primaryMetric ?? selectedCandidate?.validation.primary)} detail="Validation split only during selection"/>
        <Metric label="Robustness" value={formatMetric(latest?.robustness ?? selectedCandidate?.validation.robustness)} detail="Separate measured objective"/>
        <Metric label="Pareto candidates" value={latest ? String(latest.paretoSize) : candidates.length ? String(candidates.length) : "Not reported"} detail="Non-dominated measured designs"/>
      </div>

      <section className="section split-main">
        <Card><div className="card-header"><div><h3>Validation convergence</h3><p>{latest?.primaryLabel ?? "Task-aware primary metric"} across genuine engine generations</p></div><Badge tone={phase === "running" ? "live" : "neutral"}>{phase === "running" ? "Streaming" : `${generations.length} snapshots`}</Badge></div><div className="card-body"><EvolutionChart generations={generations}/></div></Card>
        <Card><div className="card-header"><div><h3>Progress events</h3><p>Stored, auditable engine events</p></div><Icon name="pulse"/></div><div className="card-body event-card">{generations.length === 0 ? <EmptyState title="No events received" description="The stream will list real generation events here."/> : <ul className="event-feed">{generations.slice(-8).reverse().map((generation)=><li key={generation.generation}><time>G{String(generation.generation).padStart(2,"0")}</time><i/><span>{generation.event}</span></li>)}</ul>}</div></Card>
      </section>

      <section className="section grid-2">
        <Card><div className="card-header"><div><h3>Multi-objective Pareto front</h3><p>Predictive performance and robustness stay separate</p></div><Badge>Measured only</Badge></div><div className="card-body"><ParetoChart candidates={candidates}/></div></Card>
        <Card><div className="card-header"><div><h3>Leading spectral eye</h3><p>Normalized Gaussian response functions</p></div>{selectedCandidate && <Badge tone="accent">{selectedCandidate.id}</Badge>}</div><div className="card-body"><SpectralResponseChart candidate={selectedCandidate} dataset={dataset} compact/></div></Card>
      </section>

      <section className="section">
        <SectionHeading eyebrow="Population" title="Leading candidate eyes" description="Select a measured candidate to compare its objectives and response geometry."/>
        {candidates.length ? <div className="candidate-strip">{candidates.slice(0,6).map((candidate)=><button className={`candidate-mini ${candidate.id===selectedCandidate?.id?"selected":""}`} key={candidate.id} onClick={()=>selectCandidate(candidate.id)}><span className="candidate-rank">#{candidate.rank}</span><div><strong>{candidate.id}</strong><small>{candidate.channels.length} channels · {candidate.validation.primaryLabel}</small></div><b>{candidate.validation.primary.toFixed(3)}</b><Icon name="chevron"/></button>)}</div> : <Card><EmptyState title="Candidates not returned yet" description="The run is active, but the API has not published a measured Pareto candidate."/></Card>}
      </section>

      <section className="section grid-2">
        <Card className="card-pad"><SectionHeading eyebrow="Diversity" title="Population pressure"/><div className="diversity-row"><span>Genome diversity</span><strong>{formatMetric(latest?.diversity)}</strong></div><div className="progress-track"><div className="progress-fill diversity-fill" style={{width: `${latest?.diversity !== undefined ? Math.max(0,Math.min(100,latest.diversity*100)) : 0}%`}}/></div><p className="microcopy">This value is shown only when reported by the engine; it is not inferred from candidate count.</p></Card>
        <Card className="card-pad"><SectionHeading eyebrow="Lineage" title="Latest measured winner"/>{selectedCandidate ? <><div className="lineage-flow"><span>{selectedCandidate.parents[0] ?? "Parent not reported"}</span><span>{selectedCandidate.parents[1] ?? "Parent not reported"}</span><i><Icon name="arrow"/></i><strong>{selectedCandidate.id}</strong></div><div className="notice"><Icon name="spark"/><span>{selectedCandidate.mutation}</span></div></> : <EmptyState title="Lineage unavailable" description="No measured candidate has been selected."/>}</Card>
      </section>
    </>}
  </LabShell>;
}
