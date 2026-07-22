"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { LabShell } from "@/components/lab-shell";
import { Icon } from "@/components/icons";
import { Badge, Card, Notice, SectionHeading } from "@/components/ui";
import { DEFAULT_REFERENCE_PATH, HOSTED_REFERENCE } from "@/lib/deployment";
import { labJson } from "@/lib/lab-api";

type ReferenceSummary = {
  candidate: {
    genome: { channel_count: number };
    validation_metrics: { balanced_accuracy?: number };
    test_metrics: { balanced_accuracy?: number };
  };
  assessment: { status: string; reasons: string[]; recommended_action?: string };
  dataset: { name: string; bands: number; samples: number };
  artifact_sha256: string;
  physical_validation: false;
};

const WORKFLOW = [
  ["Prepare data", "Map spectra, ground truth, groups, wavelengths, and provenance."],
  ["Discover a sensor", "Search candidate response functions using validation-only selection."],
  ["Compare models", "Train on the selected eye and compare a distinct full-spectrum reference."],
  ["Challenge evidence", "Measure leakage, uncertainty, robustness, calibration, and ablation."],
  ["Apply and export", "Check input compatibility, predict, and package the immutable chain."],
] as const;

export default function HomePage() {
  const [reference, setReference] = useState<ReferenceSummary>();
  const [referenceError, setReferenceError] = useState<string>();

  useEffect(() => {
    labJson<ReferenceSummary>("/references/hypso1-sea-land-cloud")
      .then(setReference)
      .catch((caught: unknown) => setReferenceError(caught instanceof Error ? caught.message : "Reference evidence is unavailable."));
  }, []);

  const validation = reference?.candidate.validation_metrics.balanced_accuracy;
  const heldOut = reference?.candidate.test_metrics.balanced_accuracy;
  return <LabShell>
    <section className="launch-hero compact-hero">
      <div className="hero-copy"><div className="eyebrow">Task-specific spectral engineering</div><h1 className="hero-title">Design a compact spectral sensor for your task.</h1><p>EvoLens uses spectra and ground truth to discover candidate channels, compare models, challenge the result, and export reproducible evidence.</p><div className="hero-actions">{HOSTED_REFERENCE ? <><Link className="button button-primary" href={DEFAULT_REFERENCE_PATH}>Explore measured evidence</Link><Link className="button button-secondary" href="/references/ossl-icraf-isric-visnir">Compare another sensing task</Link></> : <><Link className="button button-primary" href="/projects">Create a project</Link><Link className="button button-secondary" href={DEFAULT_REFERENCE_PATH}>Explore a verified reference</Link><Link className="button button-secondary" href="/projects">Open projects</Link></>}</div></div>
      <div className="optic-summary" aria-label="Full-spectrum data is transformed by a candidate virtual sensor into compact measurements used by a prediction model"><span><Icon name="pulse"/><strong>Full spectrum</strong><small>Real data + ground truth</small></span><i>→</i><span><Icon name="eye"/><strong>Selected eye</strong><small>Exact response functions</small></span><i>→</i><span><Icon name="shield"/><strong>Verified evidence</strong><small>Held-out + robustness</small></span></div>
    </section>

    <section className="section"><SectionHeading eyebrow="One connected evidence trail" title="From scientific question to reproducible package" description="The workflow is guided, not rigid. Verification, data, or model weaknesses can send a project back to the appropriate lab without overwriting previous versions."/><div className="workflow-rail home-workflow">{WORKFLOW.map(([title, description], index) => <div key={title}><span>{String(index + 1).padStart(2, "0")}</span><strong>{title}</strong><small>{description}</small></div>)}</div></section>

    <section className="section grid-2"><Card><div className="card-header"><div><h3>{HOSTED_REFERENCE ? "Safe public reference" : "Your data stays local"}</h3><p>{HOSTED_REFERENCE ? "This hosted site is read-only and contains public evidence only." : "Private spectra remain in the configured local workspace."}</p></div><Icon name="database"/></div><div className="card-body stack"><p>{HOSTED_REFERENCE ? "Uploads, custom projects, arbitrary compute, server paths, and canonical-record mutation are disabled. Install EvoLens locally for private data and full expert controls." : "EvoLens performs deterministic sensor search, training, verification, and inference in the local engine. GPT receives bounded project context—not raw private spectra—unless a separate explicit data-sharing path is approved."}</p>{!HOSTED_REFERENCE && <Link className="button button-secondary" href="/settings">Review local data and security</Link>}</div></Card><Card><div className="card-header"><div><h3>Virtual sensor, not validated hardware</h3><p>Scientific depth without an inflated claim.</p></div><Icon name="shield"/></div><div className="card-body"><p>Selected channels are candidate Gaussian response functions. Fabrication, filter tolerances, optical throughput, calibration, environmental validation, and regulatory review remain separate physical work.</p></div></Card></section>

    <section className="section"><SectionHeading eyebrow="Representative measured result" title="HYPSO orbital scene classification evidence" description="A precomputed public reference result, shown with its actual scientific status—not as a promise of deployment readiness."/>
      {referenceError ? <Notice tone="error">{referenceError}</Notice> : !reference ? <Card><div className="card-body">Loading measured reference evidence…</div></Card> : <Card><div className="card-header"><div><h3>{reference.dataset.name}</h3><p>{reference.dataset.samples.toLocaleString()} samples · {reference.dataset.bands} source bands → {reference.candidate.genome.channel_count} selected channels</p></div><Badge tone={reference.assessment.status === "Fragile" ? "warning" : "success"}>{reference.assessment.status}</Badge></div><div className="card-body"><div className="grid-4"><div className="metric"><span>Source bands</span><strong>{reference.dataset.bands}</strong></div><div className="metric"><span>Selected channels</span><strong>{reference.candidate.genome.channel_count}</strong></div><div className="metric"><span>Validation</span><strong>{validation?.toFixed(4) ?? "Unavailable"}</strong></div><div className="metric metric-accent"><span>Held-out test</span><strong>{heldOut?.toFixed(4) ?? "Unavailable"}</strong></div></div><Notice tone="warning"><strong>{reference.assessment.recommended_action ?? "Review measured limitations"}.</strong> {reference.assessment.reasons.join(" ")}</Notice><div className="card-footer-inline"><Link className="button button-primary" href="/references/hypso1-sea-land-cloud">Explore measured evidence</Link><span className="faint-copy">Artifact <code>{reference.artifact_sha256.slice(0, 16)}…</code></span></div></div></Card>}
    </section>
  </LabShell>;
}
