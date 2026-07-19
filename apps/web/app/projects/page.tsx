"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { useCompleteLab, type LabMode, type LabProject } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, EmptyState, LoadingDots, Notice } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

export default function ProjectsPage() {
  const router = useRouter();
  const { projects, currentProject, selectProject, refreshProjects, loading, error, setError } =
    useCompleteLab();
  const [name, setName] = useState("");
  const [objective, setObjective] = useState("");
  const [taskType, setTaskType] = useState<"classification" | "regression">("classification");
  const [mode, setMode] = useState<LabMode>("simple");
  const [starter, setStarter] = useState("none");
  const [creating, setCreating] = useState(false);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCreating(true);
    setError(undefined);
    try {
      const project = await labJson<LabProject>("/lab/projects", {
        method: "POST",
        body: JSON.stringify({
          name,
          objective,
          mode,
          task_type: taskType,
          dataset_id: starter === "none" ? null : starter,
        }),
      });
      await refreshProjects();
      selectProject(project);
      router.push(`/projects/${project.id}`);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setCreating(false);
    }
  }

  return (
    <LabShell>
      <header className="page-header">
        <div className="page-header-main">
          <div className="eyebrow">Persistent experiment workspace</div>
          <h1>Projects</h1>
          <p>Keep the scientific goal, dataset versions, sensor designs, models, verification, inference, exports, jobs, and warnings in one durable evidence chain.</p>
        </div>
        <div className="page-actions"><Link className="button button-secondary" href="/data">Open Data Lab</Link></div>
      </header>

      {error && <Notice tone="error">{error}</Notice>}
      <div className="split-main section-tight">
        <Card>
          <div className="card-header"><div><h3>Create a project</h3><p>Start blank or attach a verified public reference dataset.</p></div><Badge tone="accent">Local</Badge></div>
          <form className="card-body lab-form" onSubmit={(event) => void create(event)}>
            <div className="field"><label htmlFor="project-name">Name</label><input className="input" id="project-name" onChange={(event) => setName(event.target.value)} placeholder="Leaf stress classifier" required value={name}/></div>
            <div className="field"><label htmlFor="project-objective">Scientific objective</label><textarea className="textarea" id="project-objective" minLength={1} onChange={(event) => setObjective(event.target.value)} placeholder="Describe the target, ground truth, sensing geometry, and deployment constraint." required value={objective}/></div>
            <div className="grid-2">
              <div className="field"><label htmlFor="project-task">Task</label><select className="select" id="project-task" onChange={(event) => setTaskType(event.target.value as typeof taskType)} value={taskType}><option value="classification">Classification</option><option value="regression">Regression</option></select></div>
              <div className="field"><label htmlFor="project-mode">Interface mode</label><select className="select" id="project-mode" onChange={(event) => setMode(event.target.value as LabMode)} value={mode}><option value="simple">Simple</option><option value="expert">Expert</option></select></div>
            </div>
            <div className="field"><label htmlFor="project-starter">Starter data</label><select className="select" id="project-starter" onChange={(event) => setStarter(event.target.value)} value={starter}><option value="none">Blank — import my own data</option><option value="hypso1-sea-land-cloud">HYPSO sea / land / cloud public reference</option><option value="ossl-icraf-isric-visnir">OSSL soil spectroscopy public reference</option></select><small>Reference datasets are measured, versioned public derivatives with explicit provenance and licensing.</small></div>
            <Button disabled={creating} icon="arrow" type="submit">{creating ? <LoadingDots label="Creating"/> : "Create and continue"}</Button>
          </form>
        </Card>

        <Card>
          <div className="card-header"><div><h3>Existing projects</h3><p>{projects.length} local workspaces</p></div>{loading && <LoadingDots label="Loading"/>}</div>
          <div className="project-list">
            {!loading && projects.length === 0 && <EmptyState icon="database" title="No projects yet" description="Create a project to persist a complete scientific workflow."/>}
            {projects.map((project) => <button className={`project-row ${currentProject?.id === project.id ? "active" : ""}`} key={project.id} onClick={() => { selectProject(project); router.push(`/projects/${project.id}`); }}>
              <span><strong>{project.name}</strong><small>{project.objective}</small></span><span><Badge tone={project.status === "verified" ? "success" : "neutral"}>{project.current_stage?.replaceAll("_", " ") ?? project.status.replaceAll("_", " ")}</Badge><small>{project.recommended_next_action?.label}</small><code>{project.id.slice(0, 8)}</code></span>
            </button>)}
          </div>
          {currentProject && <div className="card-footer-actions"><Link className="button button-primary" href={`/projects/${currentProject.id}`}>Open {currentProject.name}</Link></div>}
        </Card>
      </div>
    </LabShell>
  );
}
