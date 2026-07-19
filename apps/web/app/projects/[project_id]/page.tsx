"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { LabShell } from "@/components/lab-shell";
import { useCompleteLab, type LabProject } from "@/components/complete-lab-provider";
import { Badge, Button, Card, EmptyState, LoadingDots, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

const STAGES = [
  ["Define question", "/projects"],
  ["Prepare data", "/data"],
  ["Configure constraints", "/design"],
  ["Discover sensor", "/design"],
  ["Compare models", "/models"],
  ["Verify evidence", "/verification"],
  ["Apply to new data", "/inference"],
  ["Export", "/export"],
] as const;

const STAGE_INDEX: Record<string, number> = {
  prepare_data: 1,
  discover_sensor: 2,
  compare_models: 4,
  verify_evidence: 5,
  review_evidence: 5,
  apply_model: 6,
  export: 7,
  complete: 8,
};

function statusTone(status?: string): "success" | "warning" | "neutral" | "accent" {
  if (!status) return "neutral";
  if (status.includes("Strong") || status.includes("Promising") || status === "completed") return "success";
  if (status.includes("Fragile") || status.includes("Uncertain") || status.includes("Failed")) return "warning";
  return "accent";
}

export default function ProjectOverviewPage() {
  const params = useParams<{ project_id: string }>();
  const router = useRouter();
  const projectId = params.project_id;
  const { projects, aggregate, projectId: activeProjectId, selectProject, aggregateLoading, refreshProjects, refreshProjectAggregate } = useCompleteLab();
  const [name, setName] = useState("");
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState<string>();
  const [error, setError] = useState<string>();
  const project = aggregate?.id === projectId ? aggregate : undefined;

  useEffect(() => {
    if (activeProjectId === projectId) return;
    const found = projects.find((item) => item.id === projectId);
    if (found) selectProject(found);
  }, [activeProjectId, projectId, projects, selectProject]);

  const currentIndex = STAGE_INDEX[project?.current_stage ?? ""] ?? 0;
  const reference = useMemo(
    () => project?.selected_model?.reference_model_id
      ? project.versions.models.find((item) => item.id === project.selected_model?.reference_model_id)
      : undefined,
    [project],
  );

  async function mutate(label: string, path: string, init: RequestInit = {}) {
    setBusy(label);
    setError(undefined);
    try {
      const value = await labJson<LabProject>(path, init);
      await refreshProjects();
      await refreshProjectAggregate(projectId);
      return value;
    } catch (caught) {
      setError(readableError(caught));
      return undefined;
    } finally {
      setBusy(undefined);
    }
  }

  async function rename() {
    const value = await mutate("rename", `/lab/projects/${encodeURIComponent(projectId)}`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    });
    if (value) setEditing(false);
  }

  async function duplicate() {
    const copy = await mutate("duplicate", `/lab/projects/${encodeURIComponent(projectId)}/duplicate`, { method: "POST" });
    if (copy) {
      selectProject(copy);
      router.push(`/projects/${copy.id}`);
    }
  }

  async function remove() {
    if (!window.confirm("Delete this local project? Results remain recoverable in the local database until storage cleanup.")) return;
    setBusy("delete");
    try {
      await labJson(`/lab/projects/${encodeURIComponent(projectId)}?confirm=true`, { method: "DELETE" });
      selectProject(undefined);
      await refreshProjects();
      router.push("/projects");
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(undefined);
    }
  }

  return <LabShell>
    {aggregateLoading && !project ? <Card><LoadingDots label="Loading project evidence"/></Card> : !project ? <Card><EmptyState icon="database" title="Project not found" description="The project may be archived, deleted, or unavailable." action={<Link className="button button-primary" href="/projects">Open projects</Link>}/></Card> : <>
      <header className="page-header"><div className="page-header-main"><div className="eyebrow">Scientific command center</div>{editing ? <div className="inline-edit"><label className="sr-only" htmlFor="rename-project">Project name</label><input className="input" id="rename-project" onChange={(event) => setName(event.target.value)} value={name}/><Button disabled={!name.trim() || busy === "rename"} onClick={() => void rename()}>{busy === "rename" ? "Saving…" : "Save"}</Button><Button onClick={() => setEditing(false)} variant="secondary">Cancel</Button></div> : <h1>{project.name}</h1>}<p>{project.objective}</p></div><div className="page-actions"><Button onClick={() => { setName(project.name); setEditing(true); }} variant="secondary">Rename</Button><Button disabled={Boolean(busy)} onClick={() => void duplicate()} variant="secondary">Duplicate</Button><Button disabled={Boolean(busy)} onClick={() => void mutate(project.archived ? "restore" : "archive", `/lab/projects/${project.id}/${project.archived ? "restore" : "archive"}`, { method: "POST" })} variant="secondary">{project.archived ? "Restore" : "Archive"}</Button><Button disabled={Boolean(busy)} onClick={() => void remove()} variant="danger">Delete</Button></div></header>
      {error && <Notice tone="error">{error}</Notice>}
      {project.warnings.map((warning) => <Notice key={warning} tone="warning">{warning}</Notice>)}
      <Card className="project-command-card"><div className="card-header"><div><h3>Current scientific state</h3><p>Calculated from persisted artifacts, never from route order.</p></div><Badge tone="accent">{project.current_stage.replaceAll("_", " ")}</Badge></div><div className="card-body"><div className="grid-4"><div className="metric"><span>Task</span><strong>{project.task_type ?? "Not defined"}</strong></div><div className="metric"><span>Dataset</span><strong>{project.data_readiness.dataset?.name ?? "Not attached"}</strong><small>{project.data_readiness.ready ? "Ready" : "Preparation required"}</small></div><div className="metric"><span>Selected eye</span><strong>{project.selected_sensor_design ? `${(project.selected_sensor_design.result?.channels ?? []).length} channels` : "Not selected"}</strong></div><div className="metric metric-accent"><span>Evidence status</span><strong>{project.selected_verification?.assessment?.status ?? "Not evaluated"}</strong></div></div><div className="next-action"><span>Recommended next action</span><strong>{project.recommended_next_action.label}</strong><Link className="button button-primary" href={project.recommended_next_action.href}>Continue</Link></div></div></Card>

      <section className="section"><SectionHeading eyebrow="Guided, iterative workflow" title="Project journey" description="You can revisit any stage; changing an upstream choice creates a new version and invalidates only downstream selections."/><div className="workflow-rail">{STAGES.map(([label, href], index) => <Link className={index < currentIndex ? "complete" : index === currentIndex ? "active" : ""} href={href} key={label}><span>{String(index + 1).padStart(2, "0")}</span><strong>{label}</strong><small>{index < currentIndex ? "Evidence saved" : index === currentIndex ? "Current stage" : "Not completed"}</small></Link>)}</div><Notice><strong>Iteration is expected:</strong> a verification weakness can return to Design Lab or Model Lab; a data-quality problem can return to Data Lab without overwriting prior evidence.</Notice></section>

      <section className="section grid-2"><Card><div className="card-header"><div><h3>Selected virtual sensor</h3><p>Immutable response specification and compact-input checksum.</p></div><Badge tone={project.selected_sensor_design ? "success" : "neutral"}>{project.selected_sensor_design?.relationship_status ?? "Unavailable"}</Badge></div><div className="card-body stack">{project.selected_sensor_design ? <><div className="key-value"><span>Design ID</span><code>{project.selected_sensor_design.id}</code></div><div className="key-value"><span>Dataset version</span><code>{project.selected_sensor_design.dataset_version_id}</code></div><div className="key-value"><span>Split version</span><code>{project.selected_sensor_design.split_version_id}</code></div><div className="key-value"><span>Compact checksum</span><code>{project.selected_sensor_design.transformed_input_checksum}</code></div><Link className="button button-secondary" href="/candidate">Inspect selected candidate</Link></> : <EmptyState title="No selected design" description="Design Lab will create the first immutable sensor version."/>}</div></Card>
      <Card><div className="card-header"><div><h3>Model comparison</h3><p>Selected-eye and full-spectrum models remain distinct.</p></div><Badge tone={project.selected_model ? "success" : "neutral"}>{project.selected_model ? "Linked" : "Unavailable"}</Badge></div><div className="card-body stack">{project.selected_model ? <><div className="key-value"><span>Selected-eye model</span><code>{project.selected_model.id}</code></div><div className="key-value"><span>Input mode</span><strong>Model trained on selected virtual sensor</strong></div><div className="key-value"><span>Sensor design</span><code>{project.selected_model.sensor_design_id}</code></div><div className="key-value"><span>Full-spectrum reference</span><code>{reference?.id ?? "Not trained"}</code></div><div className="key-value"><span>Same split</span><strong>{reference?.split_version_id === project.selected_model.split_version_id ? "Yes" : "Not established"}</strong></div><Link className="button button-secondary" href="/models">Review model evidence</Link></> : <EmptyState title="No selected model" description="Train using the selected eye, then compare against all eligible source bands."/>}</div></Card></section>

      <section className="section grid-2"><Card><div className="card-header"><div><h3>Verification and application</h3><p>Exact downstream relationships.</p></div><Badge tone={statusTone(project.selected_verification?.assessment?.status)}>{project.selected_verification?.assessment?.status ?? "Not evaluated"}</Badge></div><div className="card-body stack"><div className="key-value"><span>Verification report</span><code>{project.selected_verification?.id ?? "Not run"}</code></div><div className="key-value"><span>Latest inference</span><code>{project.latest_inference?.id ?? "Not run"}</code></div><div className="key-value"><span>Selected export</span><code>{project.selected_export?.id ?? "Not created"}</code></div>{project.selected_verification?.assessment?.reasons.map((reason) => <Notice key={reason} tone="warning">{reason}</Notice>)}</div></Card>
      <Card><div className="card-header"><div><h3>Reproducibility</h3><p>Version counts and durable jobs.</p></div><Badge>{project.jobs.filter((job) => job.status === "running").length} running</Badge></div><div className="card-body"><div className="grid-3"><div className="metric"><span>Design versions</span><strong>{project.versions.sensor_designs.length}</strong></div><div className="metric"><span>Model versions</span><strong>{project.versions.models.length}</strong></div><div className="metric"><span>Reports</span><strong>{project.versions.verification_reports.length}</strong></div></div><div className="job-list">{project.jobs.slice(0, 5).map((job) => <div key={job.id}><span><strong>{job.job_type.replaceAll("_", " ")}</strong><small>{job.stage.replaceAll("_", " ")}</small></span><Badge tone={statusTone(job.status)}>{job.status}</Badge></div>)}</div></div></Card></section>

      <section className="section"><SectionHeading eyebrow="Append-only history" title="Recent activity"/><Card><div className="activity-list">{project.recent_activity.length ? project.recent_activity.map((item) => <div key={item.id}><span><strong>{item.event_type.replaceAll("_", " ")}</strong><small>{new Date(item.created_at).toLocaleString()}</small></span><code>{String(item.entity_id ?? "")}</code></div>) : <EmptyState title="No activity yet" description="Scientific version events will appear here."/>}</div></Card></section>
    </>}
  </LabShell>;
}
