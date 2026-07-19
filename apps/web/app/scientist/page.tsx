"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Icon } from "@/components/icons";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, EmptyState, LoadingDots, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

type Purpose =
  | "explain_page"
  | "recommend_settings"
  | "explain_channel"
  | "explain_generalization_gap"
  | "propose_next_experiment"
  | "explain_result_status"
  | "review_dataset_fit"
  | "explain_channel_count"
  | "suggest_data_collection"
  | "interpret_verification_failure"
  | "custom_question";

type ScientistResponse = {
  id: string;
  project_id: string;
  purpose: Purpose;
  status: string;
  mode: "live" | "offline_sample";
  label: string;
  model: string;
  response_id?: string;
  context_checksum: string;
  created_at: string;
  approval: { approved?: boolean; approved_at?: string; execution_available?: boolean };
  usage: { input_tokens: number; output_tokens: number };
  answer: {
    response_kind: "explanation" | "experiment_proposal";
    answer: string;
    evidence_used: string[];
    uncertainty: string;
    next_action: string;
    proposed_experiment?: {
      experiment_type: string;
      parameters: Record<string, unknown>;
      control: string;
      expected_observation: string;
      falsification_condition: string;
      stop_condition: string;
    };
  };
  validation: { approved: boolean; reasons: string[]; validator: string };
  execution: { available: boolean; reason: string };
  context_manifest: {
    current_page: string;
    raw_data_sent: false;
    private_summary: boolean;
    private_summary_approved: boolean;
  };
};

const ACTIONS: Array<{ purpose: Purpose; label: string; description: string }> = [
  { purpose: "explain_page", label: "Explain this page", description: "Purpose, evidence, and next action." },
  { purpose: "recommend_settings", label: "Recommend settings", description: "Grounded in the active task and stored plan." },
  { purpose: "explain_channel", label: "Why did a channel matter?", description: "Separates observed evidence from a testable hypothesis." },
  { purpose: "explain_generalization_gap", label: "Explain the validation gap", description: "Uses linked validation and held-out metrics." },
  { purpose: "explain_result_status", label: "Explain the evidence status", description: "Explains—but never changes—the deterministic status." },
  { purpose: "propose_next_experiment", label: "Propose the next experiment", description: "One bounded, falsifiable, allowlisted proposal." },
  { purpose: "review_dataset_fit", label: "Review dataset fit", description: "Checks metadata against the scientific goal." },
  { purpose: "explain_channel_count", label: "Explain channel count", description: "Interprets matched-validation K evidence." },
  { purpose: "suggest_data_collection", label: "Suggest a collection plan", description: "When existing data cannot support the goal." },
  { purpose: "interpret_verification_failure", label: "Interpret verification failure", description: "Routes the next iteration without hiding the failure." },
];

function ExpertExperimentBuilder() {
  const { projectId, datasetId, currentProject } = useCompleteLab();
  const [block, setBlock] = useState("conv1d");
  const [validated, setValidated] = useState<Record<string, unknown>>();
  const [measured, setMeasured] = useState<Record<string, unknown>>();
  const [busy, setBusy] = useState<"validate" | "execute">();
  const [error, setError] = useState<string>();
  const specification = {
    name: "Expert experiment candidate",
    task_type: currentProject?.task_type ?? "classification",
    preprocessing: ["scaling"],
    blocks: [{ type: block, width: 24, depth: 1, kernel_size: 3, channels: block === "gaussian_channels" ? 4 : null }],
    loss: currentProject?.task_type === "regression" ? "mse" : "cross_entropy",
    optimizer: "adamw",
    scheduler: "reduce_on_plateau",
    uncertainty_ensemble: 1,
    epochs: 8,
    batch_size: 64,
    seed: 42,
  };

  async function validate() {
    setBusy("validate"); setError(undefined);
    try {
      setValidated(await labJson<Record<string, unknown>>("/lab/forge/validate", { method: "POST", body: JSON.stringify(specification) }));
    } catch (caught) { setError(readableError(caught)); } finally { setBusy(undefined); }
  }

  async function execute() {
    if (!datasetId) return;
    setBusy("execute"); setError(undefined);
    try {
      setMeasured(await labJson<Record<string, unknown>>("/lab/forge/execute", { method: "POST", body: JSON.stringify({ project_id: projectId, dataset_id: datasetId, spec: specification }) }));
    } catch (caught) { setError(readableError(caught)); } finally { setBusy(undefined); }
  }

  return <section className="section"><SectionHeading eyebrow="Expert only" title="Experiment Builder (Algorithm Forge)" description="Compile and execute only declarative trusted components. Model-authored source code is never executable."/>{error && <Notice tone="error">{error}</Notice>}<Card><div className="card-header"><div><h3>Trusted registry specification</h3><p>Bounded width, depth, epochs, batch size, device, and seed.</p></div><Badge tone="accent">Allowlisted</Badge></div><div className="card-body lab-form"><div className="field"><label htmlFor="forge-block">Primary model block</label><select className="select" id="forge-block" onChange={(event) => { setBlock(event.target.value); setValidated(undefined); setMeasured(undefined); }} value={block}><option value="conv1d">1D spectral CNN</option><option value="conv2d">2D patch CNN</option><option value="conv3d">3D cube CNN</option><option value="gaussian_channels">Differentiable Gaussian channels</option><option value="mlp">Multilayer perceptron</option><option value="pls">PLS / linear fallback</option></select></div><div className="card-footer-inline"><Button disabled={Boolean(busy)} onClick={() => void validate()} variant="secondary">{busy === "validate" ? "Validating…" : "Validate specification"}</Button><Button disabled={!validated || !datasetId || Boolean(busy)} onClick={() => void execute()}>{busy === "execute" ? <LoadingDots label="Running trusted experiment"/> : "Execute trusted experiment"}</Button></div>{validated && <div className="result-json"><span>Compiled specification</span><code>{JSON.stringify(validated, null, 2)}</code></div>}{measured && <Notice><strong>Trusted computation completed.</strong> Measurements came from registered deterministic code, not GPT-authored source.</Notice>}</div></Card></section>;
}

export default function ScientistPage() {
  const { projectId, aggregate, mode, refreshProjectAggregate } = useCompleteLab();
  const [purpose, setPurpose] = useState<Purpose>("explain_page");
  const [currentPage, setCurrentPage] = useState("project_overview");
  const [question, setQuestion] = useState("");
  const [privateApproved, setPrivateApproved] = useState(false);
  const [result, setResult] = useState<ScientistResponse>();
  const [history, setHistory] = useState<ScientistResponse[]>([]);
  const [busy, setBusy] = useState<"ask" | "approve">();
  const [error, setError] = useState<string>();
  const privateDataset = aggregate?.data_readiness.dataset?.kind === "private_import";

  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    async function loadHistory() {
      try {
        const values = await labJson<ScientistResponse[]>(`/lab/projects/${encodeURIComponent(projectId!)}/scientist/responses`);
        if (!cancelled) setHistory(values);
      } catch (caught) {
        if (!cancelled) setError(readableError(caught));
      }
    }
    void loadHistory();
    return () => { cancelled = true; };
  }, [projectId]);

  async function ask(selectedPurpose = purpose) {
    if (!projectId) return;
    setPurpose(selectedPurpose); setBusy("ask"); setError(undefined);
    try {
      const value = await labJson<ScientistResponse>(`/lab/projects/${encodeURIComponent(projectId)}/scientist/responses`, {
        method: "POST",
        body: JSON.stringify({ purpose: selectedPurpose, current_page: currentPage, question: selectedPurpose === "custom_question" ? question : null, explicit_private_summary_approval: privateApproved }),
      });
      setResult(value); setHistory((items) => [value, ...items.filter((item) => item.id !== value.id)]);
      await refreshProjectAggregate();
    } catch (caught) { setError(readableError(caught)); } finally { setBusy(undefined); }
  }

  async function approve() {
    if (!projectId || !result) return;
    setBusy("approve"); setError(undefined);
    try {
      const value = await labJson<ScientistResponse>(`/lab/projects/${encodeURIComponent(projectId)}/scientist/responses/${encodeURIComponent(result.id)}/approve`, { method: "POST" });
      setResult(value); setHistory((items) => items.map((item) => item.id === value.id ? value : item));
      await refreshProjectAggregate();
    } catch (caught) { setError(readableError(caught)); } finally { setBusy(undefined); }
  }

  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Contextual scientific collaborator</div><h1>GPT-5.6 Scientist</h1><p>Ask about the active project, page, dataset, linked metrics, verification status, and limitations. GPT explains and proposes; deterministic EvoLens code measures and assigns evidence status.</p></div><div className="page-actions"><Link className="button button-secondary" href={projectId ? `/projects/${projectId}` : "/projects"}>Project overview</Link></div></header>
    {error && <Notice tone="error">{error}</Notice>}
    <div className="science-boundary"><div><Icon name="shield"/><span><strong>Hard scientific boundary</strong><small>Bounded summaries only. GPT cannot calculate channels, alter evidence status, open the held-out test for selection, or claim physical validation.</small></span></div><Badge tone="success">Structured · separately stored</Badge></div>
    {!aggregate ? <Card><EmptyState icon="scientist" title="Choose an active project" description="Contextual explanations require a durable project rather than unrelated browser-memory state." action={<Link className="button button-primary" href="/projects">Open projects</Link>}/></Card> : <>
      <section className="grid-3"><Card className="card-pad stack"><span className="eyebrow">Active context</span><strong>{aggregate.name}</strong><small className="faint-copy">{aggregate.objective}</small></Card><Card className="card-pad stack"><span className="eyebrow">Current evidence</span><strong>{aggregate.selected_verification?.assessment?.status ?? "Not evaluated"}</strong><small className="faint-copy">{aggregate.selected_model ? `${aggregate.selected_model.input_mode.replaceAll("_", " ")} · ${aggregate.selected_model.model_name.replaceAll("_", " ")}` : "No selected model"}</small></Card><Card className="card-pad stack"><span className="eyebrow">Stored next action</span><strong>{aggregate.recommended_next_action.label}</strong><small className="faint-copy">Calculated from persisted project state.</small></Card></section>
      <section className="section"><SectionHeading eyebrow="Structured questions" title="What should the Scientist help with?" description="Each action receives the same bounded project context and cites the stored evidence it used."/><div className="scientist-action-grid">{ACTIONS.map((action) => <button className={purpose === action.purpose ? "active" : ""} disabled={Boolean(busy)} key={action.purpose} onClick={() => void ask(action.purpose)} type="button"><Icon name={action.purpose.includes("experiment") ? "pulse" : action.purpose.includes("dataset") || action.purpose.includes("collection") ? "database" : "scientist"}/><span><strong>{action.label}</strong><small>{action.description}</small></span></button>)}</div></section>
      <section className="section grid-2"><Card><div className="card-header"><div><h3>Context and custom question</h3><p>Select the page whose controls or evidence you want explained.</p></div><Badge tone="accent">No raw records</Badge></div><div className="card-body lab-form"><div className="field"><label htmlFor="scientist-page">Current page context</label><select className="select" id="scientist-page" onChange={(event) => setCurrentPage(event.target.value)} value={currentPage}><option value="project_overview">Project overview</option><option value="data_lab">Data Lab</option><option value="design_lab">Design Lab</option><option value="model_lab">Model Lab</option><option value="verification_lab">Verification Lab</option><option value="inference_lab">Inference Lab</option><option value="visual_evidence">Visual Evidence</option><option value="export">Export</option><option value="settings">Settings</option></select></div><div className="field"><label htmlFor="scientist-question">Ask a bounded project question</label><textarea className="textarea" id="scientist-question" onChange={(event) => setQuestion(event.target.value)} placeholder="What evidence would make this result more trustworthy?" value={question}/></div>{privateDataset && <label className="private-consent"><input checked={privateApproved} onChange={(event) => setPrivateApproved(event.target.checked)} type="checkbox"/><span><strong>Approve this bounded private-data summary</strong><small>Only goal, metadata, aggregate metrics, selected channel specifications, and verification summaries are sent. Raw spectra and target records are excluded.</small></span></label>}<Button disabled={question.trim().length < 3 || Boolean(busy) || (privateDataset && !privateApproved)} onClick={() => void ask("custom_question")}>{busy === "ask" ? <LoadingDots label="Building bounded response"/> : "Ask project question"}</Button></div></Card>
      <Card><div className="card-header"><div><h3>Context manifest</h3><p>What the active response is allowed to use.</p></div><Badge tone={result?.mode === "live" ? "success" : "warning"}>{result?.mode === "live" ? "Live GPT-5.6" : "Offline sample"}</Badge></div><div className="card-body stack"><div className="key-value"><span>Project</span><code>{aggregate.id}</code></div><div className="key-value"><span>Dataset</span><strong>{aggregate.data_readiness.dataset?.name ?? "Not assigned"}</strong></div><div className="key-value"><span>Selected design</span><code>{aggregate.selected_sensor_design?.id ?? "Not selected"}</code></div><div className="key-value"><span>Selected model</span><code>{aggregate.selected_model?.id ?? "Not selected"}</code></div><div className="key-value"><span>Verification</span><code>{aggregate.selected_verification?.id ?? "Not run"}</code></div><div className="key-value"><span>Raw spectra sent</span><strong>Never</strong></div><Notice tone="warning">An offline response is an unmistakably labeled interface sample. It has not called GPT-5.6.</Notice></div></Card></section>
      {result && <section className="section"><SectionHeading eyebrow={result.answer.response_kind === "experiment_proposal" ? "Model-authored proposal" : "Evidence-grounded explanation"} title="Scientist response"/><Card className="scientist-response"><div className="card-header"><div><h3>{result.label}</h3><p>{result.model}{result.response_id ? ` · ${result.response_id}` : ""}</p></div><Badge tone={result.mode === "live" ? "accent" : "warning"}>{result.status.replaceAll("_", " ")}</Badge></div><div className="card-body stack"><blockquote>{result.answer.answer}</blockquote><div className="grid-2"><div><h3>Evidence used</h3><ul>{result.answer.evidence_used.map((item) => <li key={item}>{item}</li>)}</ul></div><div><h3>Uncertainty</h3><p>{result.answer.uncertainty}</p><h3>Recommended next action</h3><p>{result.answer.next_action}</p></div></div>{result.answer.proposed_experiment && <div className="experiment-proposal"><div className="card-header"><div><h3>{result.answer.proposed_experiment.experiment_type.replaceAll("_", " ")}</h3><p>Unmeasured until a dedicated deterministic project executor is available and launched.</p></div><Badge tone={result.validation.approved ? "success" : "warning"}>{result.validation.approved ? "Allowlist passed" : "Rejected"}</Badge></div><div className="card-body"><div className="parameter-grid">{Object.entries(result.answer.proposed_experiment.parameters).map(([key, value]) => <div key={key}><span>{key.replaceAll("_", " ")}</span><code>{JSON.stringify(value)}</code></div>)}</div><div className="proposal-columns"><div><h3>Control</h3><p>{result.answer.proposed_experiment.control}</p><h3>Expected observation</h3><p>{result.answer.proposed_experiment.expected_observation}</p></div><div><h3>Falsification</h3><p>{result.answer.proposed_experiment.falsification_condition}</p><h3>Stop condition</h3><p>{result.answer.proposed_experiment.stop_condition}</p></div></div>{result.validation.reasons.map((reason) => <Notice key={reason} tone={result.validation.approved ? "info" : "warning"}>{reason}</Notice>)}<div className="card-footer-inline"><Button disabled={!result.validation.approved || result.approval.approved || Boolean(busy)} onClick={() => void approve()}>{busy === "approve" ? "Recording approval…" : result.approval.approved ? "Proposal approved" : "Approve proposal"}</Button><Button disabled title={result.execution.reason} variant="secondary">Execution unavailable</Button></div><Notice>{result.execution.reason}</Notice></div></div>}<div className="audit-row"><span>Context checksum <code>{result.context_checksum}</code></span><span>Raw data sent <code>{String(result.context_manifest.raw_data_sent)}</code></span><span>Tokens <code>{result.usage.input_tokens}/{result.usage.output_tokens}</code></span></div></div></Card></section>}
      <section className="section"><SectionHeading eyebrow="Separate proposal history" title="Recent Scientist responses" description="These records never appear as measured evidence or deterministic status."/><Card>{history.length ? <div className="activity-list">{history.map((item) => <button className="scientist-history-row" key={item.id} onClick={() => setResult(item)} type="button"><span><strong>{ACTIONS.find((action) => action.purpose === item.purpose)?.label ?? item.purpose.replaceAll("_", " ")}</strong><small>{new Date(item.created_at).toLocaleString()} · {item.mode.replaceAll("_", " ")}</small></span><Badge tone={item.status === "approved" ? "success" : item.status === "rejected" ? "warning" : "neutral"}>{item.status}</Badge></button>)}</div> : <EmptyState title="No stored Scientist responses" description="Choose a structured question above. Responses are stored separately from scientific artifacts."/>}</Card></section>
      {mode === "expert" ? <ExpertExperimentBuilder/> : <Notice tone="info"><strong>Experiment Builder is Expert-only.</strong> Switch modes in <Link href="/settings"><u>Settings</u></Link> to inspect declarative model architecture controls. Scientific safeguards remain identical.</Notice>}
    </>}
  </LabShell>;
}
