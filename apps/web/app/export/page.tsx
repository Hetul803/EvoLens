"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { API_URL } from "@/lib/api";
import { labJson, readableError } from "@/lib/lab-api";
import { Badge, Button, Card, EmptyState, LoadingDots, Notice, SectionHeading } from "@/components/ui";

type EvidenceExport = {
  id: string;
  status: string;
  artifact_checksum?: string;
  download_url?: string;
  manifest?: {
    schema: string;
    project_id: string;
    dataset_version_id: string;
    preprocessing_version_id: string;
    split_version_id: string;
    sensor_design_id: string;
    selected_eye_model_id: string;
    full_spectrum_reference_model_id: string;
    verification_report_id: string;
    inference_result_id?: string;
    physical_validation: false;
    claims_boundary: string;
  };
};

export default function ExportPage() {
  const { projectId, aggregate, refreshProjectAggregate } = useCompleteLab();
  const [exported, setExported] = useState<EvidenceExport>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const model = aggregate?.selected_model;
  const report = aggregate?.selected_verification;
  const inference = aggregate?.latest_inference;

  useEffect(() => {
    const selected = aggregate?.selected_export;
    if (!selected) return;
    labJson<EvidenceExport>(`/lab/exports/${encodeURIComponent(selected.id)}`)
      .then(setExported)
      .catch((caught: unknown) => setError(readableError(caught)));
  }, [aggregate?.selected_export]);

  async function createExport() {
    if (!projectId || !model || !report) return;
    setBusy(true);
    setError(undefined);
    try {
      const value = await labJson<EvidenceExport>("/lab/exports", {
        method: "POST",
        body: JSON.stringify({
          project_id: projectId,
          model_experiment_id: model.id,
          verification_report_id: report.id,
          inference_result_id: inference?.id ?? null,
        }),
      });
      setExported(value);
      await refreshProjectAggregate();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  const chainReady = Boolean(
    projectId &&
    aggregate?.selected_sensor_design &&
    model?.input_mode === "selected_virtual_sensor" &&
    model.reference_model_id &&
    report,
  );

  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Immutable evidence package</div><h1>Export the connected scientific chain.</h1><p>EvoLens refuses to combine unrelated designs, models, splits, verification reports, or inference results. Source spectra are never embedded in this evidence package.</p></div><div className="page-actions"><Button disabled={!chainReady || busy} icon="download" onClick={() => void createExport()}>{busy ? <LoadingDots label="Verifying and packaging evidence"/> : "Create .evolens.zip"}</Button></div></header>
    {error && <Notice tone="error">{error}</Notice>}
    {!chainReady ? <Card><EmptyState icon="export" title="A complete linked chain is required" description="Select a sensor design, compare a selected-eye model with a full-spectrum reference, and run verification before export." action={<Link className="button button-primary" href={aggregate?.recommended_next_action.href ?? "/projects"}>{aggregate?.recommended_next_action.label ?? "Open project"}</Link>}/></Card> : <>
      <section className="section"><SectionHeading eyebrow="Preflight" title="Evidence identities" description="Every identifier below is checked again by the API before archive creation."/><Card className="manifest-grid"><div><span>Project</span><code>{projectId}</code></div><div><span>Dataset version</span><code>{model?.dataset_version_id}</code></div><div><span>Split version</span><code>{model?.split_version_id}</code></div><div><span>Sensor design</span><code>{aggregate?.selected_sensor_design?.id}</code></div><div><span>Selected-eye model</span><code>{model?.id}</code></div><div><span>Full-spectrum reference</span><code>{model?.reference_model_id}</code></div><div><span>Verification report</span><code>{report?.id}</code></div><div><span>Latest inference</span><code>{inference?.id ?? "Not included"}</code></div></Card></section>
      {exported ? <section className="section"><Card><div className="card-header"><div><h3>Evidence package ready</h3><p>Checksum-verified, private source data excluded.</p></div><Badge tone="success">{exported.status}</Badge></div><div className="card-body stack"><div className="key-value"><span>Archive checksum</span><code>{exported.artifact_checksum}</code></div>{exported.manifest && <Notice tone="warning"><strong>Physical validation: not performed.</strong> {exported.manifest.claims_boundary}</Notice>}<div className="card-footer-inline"><a className="button button-primary" download href={`${API_URL}${exported.download_url ?? `/lab/exports/${exported.id}/download`}`}>Download .evolens.zip</a><Link className="button button-secondary" href={`/projects/${projectId}`}>Return to project</Link></div></div></Card></section> : <Notice>Creating an export produces a new immutable version. Previous packages remain available in project history.</Notice>}
    </>}
  </LabShell>;
}
