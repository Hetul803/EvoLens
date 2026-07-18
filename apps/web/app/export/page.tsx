"use client";

import { useState } from "react";
import Link from "next/link";
import { LabShell } from "@/components/lab-shell";
import { useLab } from "@/components/lab-provider";
import { Badge, Button, Card, EmptyState, Notice, SectionHeading } from "@/components/ui";
import { Icon } from "@/components/icons";

const FILES = [
  ["sensor_spec.json", "Versioned Gaussian channel genome"],
  ["task_spec.json", "Task type, target, and primary metric"],
  ["dataset_manifest.json", "Pinned dataset identity and rights"],
  ["dataset_citation.txt", "Citation retained as plain text"],
  ["data_provenance.json", "Derivative and raw-source checksums"],
  ["response_curves.csv", "Portable channel response specification"],
  ["metrics_validation.json", "Candidate-selection validation metrics"],
  ["metrics_test.json", "Post-selection held-out metrics"],
  ["baseline_comparison.json", "Identical-split measured baselines"],
  ["robustness_report.json", "Returned stress-test results"],
  ["split_manifest.json", "Group-isolated partition membership"],
  ["preprocessing_manifest.json", "Versioned preparation decisions"],
  ["deployment_profile.json", "Measured local CPU/model profile"],
  ["run_manifest.json", "Dataset, split, seed, and configuration"],
  ["model_card.md", "Intended use and evidence boundary"],
  ["limitations.md", "Physical and statistical limitations"],
  ["calibration_example.py", "Safe calibration starting point"],
  ["inference_example.py", "Inference integration guidance"],
  ["experiment_lineage.json", "Parents, mutations, and scientist trials"],
  ["README.md", "Package map and reproducibility notes"],
] as const;

function formatBytes(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KiB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MiB`;
}

export default function ExportPage() {
  const { selectedCandidate, dataset, deployment, runId, config, source, artifactLabel, exportPackage, error, clearError } = useLab();
  const [exporting, setExporting] = useState(false);
  const [result, setResult] = useState<"server">();
  async function download() {
    setExporting(true); const exported = await exportPackage(); if (exported) setResult(exported); setExporting(false);
  }

  if (!selectedCandidate) return <LabShell><div className="page-header"><div className="page-header-main"><div className="eyebrow">Stage 06 · Export</div><h1>Package the evidence, not just the answer.</h1></div></div><Card><EmptyState icon="export" title="No candidate package is available" description="Select a measured candidate before creating a reproducible .evolens.zip export." action={<Link className="button button-primary" href="/">Launch laboratory</Link>}/></Card></LabShell>;

  return <LabShell>
    <div className="page-header"><div className="page-header-main"><div className="eyebrow">Stage 06 · Export</div><h1>Take the candidate eye with you.</h1><p>Export a reviewable virtual-sensor specification, measured run evidence, lineage, safe examples, and explicit physical limitations.</p></div><div className="page-actions"><Button disabled={exporting} icon="download" onClick={()=>void download()}>{exporting?"Building safe package…":"Download .evolens.zip"}</Button></div></div>
    {error && <Notice tone="error"><div>{error} <button className="inline-button" onClick={clearError}>Dismiss</button></div></Notice>}
    {result && <div className="section"><Notice><strong>Server export started.</strong>&nbsp; The complete package contains JSON, CSV, Markdown, and example text only; no arbitrary pickle is loaded in the browser.</Notice></div>}

    <section className="export-hero">
      <div className="export-package"><div className="package-back"/><div className="package-mid"/><div className="package-front"><div className="package-logo"><Icon name="eye" size={26}/></div><span>EvoLens sensor package</span><strong>{selectedCandidate.id}</strong><code>{selectedCandidate.genomeHash}</code><div className="package-spectrum"/></div></div>
      <div className="export-summary"><Badge tone="success">Ready to export</Badge><h2>{dataset?.name ?? "Public dataset"} · {selectedCandidate.channels.length}-channel eye</h2><p>This package is a candidate virtual sensor generated from a measured EvoLens run. It is not a fabrication drawing, calibrated physical instrument, or regulatory certification.</p><div className="export-tags"><span><Icon name="database"/> {source === "precomputed" ? "Real public · reproducible" : "Live measured run"}</span><span><Icon name="shield"/> Safe portable formats</span><span><Icon name="pulse"/> Task-aware metrics</span></div></div>
    </section>

    <section className="section split-main">
      <Card><div className="card-header"><div><h3>Package contents</h3><p>Twenty reviewable files · no unsafe arbitrary model loading</p></div><Badge>{FILES.length} files</Badge></div><div className="export-file-list">{FILES.map(([name,description],index)=><div key={name}><span>{String(index+1).padStart(2,"0")}</span><Icon name={name.endsWith(".json")?"settings":name.endsWith(".csv")?"pulse":"database"}/><div><code>{name}</code><small>{description}</small></div><Icon name="check"/></div>)}</div></Card>
      <div className="stack"><Card><div className="card-header"><div><h3>Sensor specification</h3><p>Canonical channel order</p></div><Badge tone="accent">Genome v1</Badge></div><div className="card-body export-channels">{selectedCandidate.channels.map(channel=><div key={channel.id}><i style={{background:channel.color}}/><strong>{channel.id}</strong><span>{channel.center.toFixed(1)} {dataset?.wavelengthVerified?"nm":"band index"}</span><span>{channel.fwhm.toFixed(1)} FWHM</span></div>)}</div></Card>{deployment&&<Card className="card-pad"><SectionHeading eyebrow="Measured deployment profile" title="Current host CPU"/><div className="key-value"><span>Estimator</span><strong>{deployment.estimatorType}</strong></div><div className="key-value"><span>Serialized size</span><strong>{formatBytes(deployment.serializedModelSizeBytes)}</strong></div><div className="key-value"><span>Median / p95</span><strong>{deployment.medianInferenceLatency.toFixed(3)} / {deployment.p95InferenceLatency.toFixed(3)} ms</strong></div><div className="key-value"><span>Batch</span><strong>{deployment.measuredBatchSize}</strong></div><Notice tone="warning">{deployment.benchmarkNotice}</Notice></Card>}<Card className="card-pad"><SectionHeading eyebrow="Integrity checklist" title="Included by design"/><div className="check-list"><span><Icon name="check"/>Dataset provenance and pinned identity</span><span><Icon name="check"/>Group-aware split seed and model config</span><span><Icon name="check"/>Validation / held-out test boundary</span><span><Icon name="check"/>Measured local deployment profile</span><span><Icon name="check"/>Physical-validation limitations</span></div></Card></div>
    </section>

    <section className="section"><SectionHeading eyebrow="Manifest preview" title="Reproduce this result"/><Card className="manifest-preview"><div className="manifest-code"><span>{`{`}</span><span>&nbsp;&nbsp;<b>&quot;run_id&quot;</b>: &quot;{runId ?? "not-reported"}&quot;,</span><span>&nbsp;&nbsp;<b>&quot;dataset_id&quot;</b>: &quot;{dataset?.id ?? "not-reported"}&quot;,</span><span>&nbsp;&nbsp;<b>&quot;artifact&quot;</b>: &quot;{artifactLabel ?? source}&quot;,</span><span>&nbsp;&nbsp;<b>&quot;split_seed&quot;</b>: {config.seed},</span><span>&nbsp;&nbsp;<b>&quot;candidate_hash&quot;</b>: &quot;{selectedCandidate.genomeHash}&quot;,</span><span>&nbsp;&nbsp;<b>&quot;physical_validation&quot;</b>: false</span><span>{`}`}</span></div><div className="manifest-note"><Icon name="warning"/><div><strong>Candidate virtual sensor</strong><p>Gaussian response functions and manufacturability penalties are simplified engineering proxies. Fabrication, calibration, environmental validation, and optical-engineering review remain necessary.</p></div></div></Card></section>
  </LabShell>;
}
