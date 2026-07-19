"use client";

import Link from "next/link";
import { useState } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, EmptyState, LoadingDots, Metric, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

type Verification = {
  id: string;
  status: string;
  report_card: Record<string, string>;
  leakage_checks: { status: string; index_overlap: boolean; group_overlap: Record<string, string[]>; statement: string };
  duplicate_check: { status: string; cross_partition_duplicates: Record<string, number>; within_dataset_duplicate_rows: number };
  shuffled_label_test: { status: string; score: number; chance_reference: number; statement: string };
  repeated_seed_stability: { scores: number[]; mean: number; standard_deviation: number };
  statistical_evidence: { held_out_bootstrap_95_percent_ci: { lower: number; median: number; upper: number }; effect_vs_chance: number; validation_test_gap: number };
  validation_metrics: Record<string, number>;
  test_metrics: Record<string, number>;
  robustness: Array<{ stress: string; primary_score: number; degradation: number }>;
  calibration: Record<string, unknown>;
  physical_validation: false;
  assessment?: {
    policy_version: string;
    status: string;
    reasons: string[];
    recommended_action?: string;
  };
};

function tone(status: string): "success" | "warning" | "neutral" {
  const lower = status.toLowerCase();
  return lower.includes("strong") || lower.includes("promising") || lower === "pass" ? "success" : lower.includes("fragile") || lower.includes("fail") || lower.includes("uncertain") ? "warning" : "neutral";
}

export default function VerificationLabPage() {
  const { projectId, aggregate, modelExperimentId, setModelExperimentId, setVerificationReportId, refreshProjects, refreshProjectAggregate } = useCompleteLab();
  const [experimentIdOverride, setExperimentId] = useState<string>();
  const experimentId = experimentIdOverride ?? modelExperimentId ?? "";
  const [repeatedSeeds, setRepeatedSeeds] = useState(3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [reportOverride, setReport] = useState<Verification>();
  const savedReport = aggregate?.selected_verification;
  const persistedReport: Verification | undefined = savedReport?.report
    ? { ...(savedReport.report as unknown as Verification), id: savedReport.id, status: savedReport.status, assessment: savedReport.assessment }
    : undefined;
  const report = reportOverride?.id === savedReport?.id ? reportOverride : persistedReport;

  async function verify() {
    setBusy(true);
    setError(undefined);
    try {
      const value = await labJson<Verification>("/lab/verification", {
        method: "POST",
        body: JSON.stringify({ project_id: projectId ?? null, model_experiment_id: experimentId, repeated_seeds: repeatedSeeds }),
      });
      setReport(value);
      setModelExperimentId(experimentId);
      setVerificationReportId(value.id);
      await refreshProjects();
      await refreshProjectAggregate();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  const ci = report?.statistical_evidence.held_out_bootstrap_95_percent_ci;
  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Challenge the claim</div><h1>Verification Lab</h1><p>Run leakage, duplicate, shuffled-label, seed-stability, bootstrap, robustness, and calibration checks after selection. This lab can downgrade evidence; it cannot establish physical readiness.</p></div><div className="page-actions"><Link className="button button-secondary" href="/inference">Inference Lab</Link></div></header>
    {error && <Notice tone="error">{error}</Notice>}
    {report?.assessment && <Notice tone={report.assessment.status === "Strong evidence" || report.assessment.status === "Promising" ? "info" : "warning"}><strong>{report.assessment.status}.</strong> {report.assessment.reasons.join(" ")} {report.assessment.recommended_action}</Notice>}
    <Card>
      <div className="card-header"><div><h3>Verification target</h3><p>Only internally generated completed classical bundles are accepted in this prototype path.</p></div><Badge tone="accent">Post-selection</Badge></div>
      <div className="card-body verify-controls"><div className="field"><label htmlFor="verify-model">Model experiment ID</label><input className="input" id="verify-model" onChange={(event) => setExperimentId(event.target.value)} placeholder="Train a model first" value={experimentId}/></div><div className="field"><label htmlFor="verify-seeds">Repeated seeds</label><input className="input" id="verify-seeds" max={10} min={2} onChange={(event) => setRepeatedSeeds(Number(event.target.value))} type="number" value={repeatedSeeds}/></div><Button disabled={!experimentId || busy} icon="shield" onClick={() => void verify()}>{busy ? <LoadingDots label="Challenging model"/> : "Run verification battery"}</Button></div>
    </Card>

    <section className="section"><SectionHeading eyebrow="Evidence report card" title="Decision-oriented scientific checks" description="Statuses are summaries of explicit measurements and declared non-evaluations."/>
      {!report ? <Card><EmptyState icon="shield" title="No verification report" description="Train a model, then run the post-selection battery." action={<Link className="button button-secondary" href="/models">Train in Model Lab</Link>}/></Card> : <>
        <Card className="report-card-grid">{Object.entries(report.report_card).map(([name, status]) => <div key={name}><span>{name.replaceAll("_", " ")}</span><Badge tone={tone(status)}>{status}</Badge></div>)}</Card>
        <div className="grid-4 section-tight"><Metric accent label="Held-out CI" value={ci ? `${ci.lower.toFixed(3)}–${ci.upper.toFixed(3)}` : "Not reported"} detail="Bootstrap 95%"/><Metric label="Validation-test gap" value={report.statistical_evidence.validation_test_gap.toFixed(4)}/><Metric label="Seed stability σ" value={report.repeated_seed_stability.standard_deviation.toFixed(4)}/><Metric label="Shuffled labels" value={report.shuffled_label_test.score.toFixed(4)} detail={`Chance reference ${report.shuffled_label_test.chance_reference.toFixed(3)}`}/></div>
        <div className="grid-2 section-tight">
          <Card><div className="card-header"><div><h3>Integrity controls</h3><p>Critical split isolation fails closed.</p></div><Badge tone={tone(report.leakage_checks.status)}>{report.leakage_checks.status}</Badge></div><div className="card-body stack"><Notice>{report.leakage_checks.statement}</Notice><div className="key-value"><span>Index overlap</span><strong>{report.leakage_checks.index_overlap ? "Detected" : "None"}</strong></div><div className="key-value"><span>Cross-partition duplicate rows</span><strong>{Object.values(report.duplicate_check.cross_partition_duplicates).reduce((sum, value) => sum + value, 0)}</strong></div><div className="key-value"><span>Within-dataset duplicate rows</span><strong>{report.duplicate_check.within_dataset_duplicate_rows}</strong></div><Notice tone={report.shuffled_label_test.status === "pass" ? "info" : "warning"}>{report.shuffled_label_test.statement}</Notice></div></Card>
          <Card><div className="card-header"><div><h3>Calibration / intervals</h3><p>Classification calibration or regression residual diagnostic.</p></div></div><div className="card-body result-json"><code>{JSON.stringify(report.calibration, null, 2)}</code></div></Card>
        </div>
        <Card className="section-tight"><div className="card-header"><div><h3>Robustness degradation</h3><p>Noise, illumination, offset, bit depth, and saturation challenges on the fixed model.</p></div></div><div className="table-wrap"><table className="data-table"><thead><tr><th>Stress</th><th>Primary score</th><th>Degradation</th><th>Status</th></tr></thead><tbody>{report.robustness.map((item) => <tr key={item.stress}><td>{item.stress.replaceAll("_", " ")}</td><td className="value">{item.primary_score.toFixed(4)}</td><td>{item.degradation.toFixed(4)}</td><td><Badge tone={item.degradation < 0.08 ? "success" : "warning"}>{item.degradation < 0.08 ? "Promising" : "Fragile"}</Badge></td></tr>)}</tbody></table></div></Card>
        <Notice tone="warning"><strong>Physical readiness: Not evaluated.</strong> These are software challenges of a candidate virtual sensor. Bench calibration, optical tolerances, environmental validation, and hardware integration remain required.</Notice>
      </>}
    </section>
  </LabShell>;
}
