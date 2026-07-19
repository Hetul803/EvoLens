"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { LabShell } from "@/components/lab-shell";
import { Badge, Card, EmptyState, Notice, SectionHeading } from "@/components/ui";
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
  generations: Array<{ generation: number; primary_metric?: number; robustness?: number; evaluated?: number }>;
  artifact_sha256: string;
  source_file_sha256?: string;
  precomputed_reference: true;
  live_run: false;
  physical_validation: false;
  claims_boundary: string;
};

function primary(metrics?: MetricSet) {
  const value = metrics?.balanced_accuracy ?? metrics?.r2;
  return typeof value === "number" ? value : undefined;
}

export default function PublicReferencePage() {
  const params = useParams<{ dataset_id: string }>();
  const [reference, setReference] = useState<Reference>();
  const [error, setError] = useState<string>();
  useEffect(() => {
    labJson<Reference>(`/references/${encodeURIComponent(params.dataset_id)}`)
      .then(setReference)
      .catch((caught: unknown) => setError(readableError(caught)));
  }, [params.dataset_id]);

  return <LabShell>
    {error ? <Card><EmptyState icon="shield" title="Reference evidence unavailable" description={error} action={<Link className="button button-primary" href="/data">Open Data Lab</Link>}/></Card> : !reference ? <Card><div className="card-body">Loading public reference evidence…</div></Card> : <>
      <header className="page-header"><div className="page-header-main"><div className="eyebrow">Verified public experiment</div><h1>{reference.dataset.name}</h1><p>{reference.dataset.description}</p></div><div className="page-actions"><Badge tone="accent">Precomputed reference result</Badge><Badge tone={reference.assessment.status === "Fragile" ? "warning" : "success"}>{reference.assessment.status}</Badge></div></header>
      <Notice tone="warning"><strong>This is not a live run and not a project you created.</strong> {reference.claims_boundary}</Notice>
      <Card><div className="card-header"><div><h3>Compact scientific summary</h3><p>All values come from the pinned measured artifact.</p></div><Badge>{reference.assessment.policy_version}</Badge></div><div className="card-body"><div className="grid-4"><div className="metric"><span>Original bands</span><strong>{reference.dataset.bands}</strong></div><div className="metric"><span>Selected channels</span><strong>{reference.candidate.genome.channels.length}</strong></div><div className="metric"><span>Validation performance</span><strong>{primary(reference.candidate.validation_metrics)?.toFixed(4) ?? "Unavailable"}</strong></div><div className="metric metric-accent"><span>Held-out performance</span><strong>{primary(reference.candidate.test_metrics)?.toFixed(4) ?? "Unavailable"}</strong></div></div><div className="grid-3 section-tight"><div className="metric"><span>Compression</span><strong>{((1 - reference.candidate.genome.channels.length / reference.dataset.bands) * 100).toFixed(1)}%</strong></div><div className="metric"><span>Groups / scenes</span><strong>{reference.dataset.groups}</strong></div><div className="metric"><span>Physical validation</span><strong>Not performed</strong></div></div>{reference.assessment.reasons.map((reason) => <Notice key={reason} tone="warning">{reason}</Notice>)}</div></Card>

      <section className="section grid-2"><Card><div className="card-header"><div><h3>Selected channel responses</h3><p>Candidate Gaussian response specification.</p></div><Badge tone="success">Selected candidate</Badge></div><div className="card-body"><div className="channel-stack">{reference.candidate.genome.channels.map((channel, index) => <div className="channel-result" key={`${channel.center}-${index}`}><i style={{background:`hsl(${190 + index * 38} 72% 62%)`}}/><span><strong>Channel {index + 1}</strong><small>Exposure {channel.exposure.toFixed(3)}</small></span><b>{channel.center.toFixed(2)} nm</b><em>Bandwidth {channel.fwhm.toFixed(2)} nm</em></div>)}</div><div className="key-value"><span>Genome hash</span><code>{reference.candidate.genome_hash}</code></div></div></Card>
      <Card><div className="card-header"><div><h3>Provenance and rights</h3><p>Source identity is separate from local preparation state.</p></div><Badge tone={reference.dataset.availability.status === "ready" ? "success" : "warning"}>{reference.dataset.availability.status}</Badge></div><div className="card-body stack"><p>{reference.dataset.provenance}</p><div className="key-value"><span>License</span><strong>{reference.dataset.license}</strong></div><div className="key-value"><span>Commercial use</span><strong>{reference.dataset.commercial_use_status}</strong></div><div className="key-value"><span>Prepared dataset checksum</span><code>{reference.dataset.checksum_sha256}</code></div><div className="key-value"><span>Reference-result checksum</span><code>{reference.artifact_sha256}</code></div><a className="button button-secondary" href={reference.dataset.source} rel="noreferrer" target="_blank">Open authoritative source</a></div></Card></section>

      <section className="section"><SectionHeading eyebrow="Identical-split comparisons" title="Measured baselines" description="The selected compact sensor is not credited with performance from a separate full-spectrum model."/><Card><div className="table-wrap"><table className="data-table"><thead><tr><th>Design</th><th>Held-out primary</th><th>Interpretation</th></tr></thead><tbody>{reference.baselines.map((baseline, index) => <tr key={`${baseline.name ?? baseline.kind}-${index}`}><td>{String(baseline.name ?? baseline.kind ?? `Baseline ${index + 1}`).replaceAll("_", " ")}</td><td className="value">{primary(baseline.test_metrics ?? baseline.metrics)?.toFixed(4) ?? "Unavailable"}</td><td>{baseline.detail ?? "Measured on the persisted split."}</td></tr>)}</tbody></table></div></Card></section>

      <section className="section"><SectionHeading eyebrow="Search evidence" title="Persisted generation record"/><Card><div className="table-wrap"><table className="data-table"><thead><tr><th>Generation</th><th>Evaluated candidates</th><th>Best validation</th><th>Robustness</th></tr></thead><tbody>{reference.generations.map((generation) => <tr key={generation.generation}><td>{generation.generation}</td><td>{generation.evaluated ?? "Unavailable"}</td><td className="value">{generation.primary_metric?.toFixed(4) ?? "Unavailable"}</td><td>{generation.robustness?.toFixed(4) ?? "Unavailable"}</td></tr>)}</tbody></table></div><div className="card-footer-inline"><Link className="button button-primary" href="/projects">Create a project with your own scientific goal</Link><Link className="button button-secondary" href="/data">Review public datasets</Link></div></Card></section>
    </>}
  </LabShell>;
}
