"use client";

import { useState } from "react";
import Link from "next/link";
import { LabShell } from "@/components/lab-shell";
import { useLab } from "@/components/lab-provider";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { Badge, Button, Card, EmptyState, LoadingDots, Notice, SectionHeading } from "@/components/ui";
import { Icon } from "@/components/icons";
import { labJson, readableError } from "@/lib/lab-api";

type OnboardingResult = {
  mode: "live" | "offline_sample";
  label: string;
  model: string;
  response_id: string | null;
  usage: { input_tokens: number; output_tokens: number };
  estimated_cost_usd: number | null;
  draft: Record<string, unknown> & { requires_user_approval: true };
};

function GuidedOnboardingAndForge() {
  const { projectId, datasetId, currentProject, mode } = useCompleteLab();
  const [goal, setGoal] = useState(currentProject?.objective ?? "");
  const [target, setTarget] = useState("");
  const [onboarding, setOnboarding] = useState<OnboardingResult>();
  const [block, setBlock] = useState("conv1d");
  const [algorithm, setAlgorithm] = useState<Record<string, unknown>>();
  const [forgeResult, setForgeResult] = useState<Record<string, unknown>>();
  const [researchDraft, setResearchDraft] = useState<Record<string, unknown>>();
  const [busy, setBusy] = useState<"onboarding" | "validate" | "execute" | "draft">();
  const [error, setError] = useState<string>();

  async function onboard() {
    setBusy("onboarding"); setError(undefined);
    try {
      setOnboarding(await labJson<OnboardingResult>("/lab/gpt/onboarding", { method: "POST", body: JSON.stringify({ project_id: projectId ?? null, goal, target: target || null, sensing_geometry: null, deployment_constraints: null }) }));
    } catch (caught) { setError(readableError(caught)); } finally { setBusy(undefined); }
  }
  function spec() {
    const task = currentProject?.task_type ?? "classification";
    return { name: "Forge candidate", task_type: task, preprocessing: ["scaling"], blocks: [{ type: block, width: 24, depth: 1, kernel_size: 3, channels: block === "gaussian_channels" ? 4 : null }], loss: task === "classification" ? "cross_entropy" : "mse", optimizer: "adamw", scheduler: "reduce_on_plateau", uncertainty_ensemble: 1, epochs: 8, batch_size: 64, seed: 42 };
  }
  async function validateForge() {
    setBusy("validate"); setError(undefined);
    try { setAlgorithm(await labJson<Record<string, unknown>>("/lab/forge/validate", { method: "POST", body: JSON.stringify(spec()) })); } catch (caught) { setError(readableError(caught)); } finally { setBusy(undefined); }
  }
  async function executeForge() {
    if (!datasetId) return;
    setBusy("execute"); setError(undefined);
    try { setForgeResult(await labJson<Record<string, unknown>>("/lab/forge/execute", { method: "POST", body: JSON.stringify({ project_id: projectId ?? null, dataset_id: datasetId, spec: spec() }) })); } catch (caught) { setError(readableError(caught)); } finally { setBusy(undefined); }
  }
  async function storeDraft() {
    setBusy("draft"); setError(undefined);
    try { setResearchDraft(await labJson<Record<string, unknown>>("/lab/forge/research-draft", { method: "POST", body: JSON.stringify({ title: "Research architecture candidate", algorithm_description: goal || "A proposed architecture requiring human review.", pseudocode: "review hypothesis; implement in sandbox; test shapes; run shuffled labels", mathematical_objective: "Minimize validation loss without access to held-out test data.", expected_benefits: ["Hypothesis only"], falsification_tests: ["Shuffled-label control", "Grouped split stability"], proposed_unit_tests: ["Tensor shape test", "Deterministic seed test"], source_code_draft: "# Intentionally never executed by EvoLens" }) })); } catch (caught) { setError(readableError(caught)); } finally { setBusy(undefined); }
  }

  return <section className="section scientist-onboarding"><SectionHeading eyebrow="Goal → cautious plan → trusted execution" title="Guided onboarding and Algorithm Forge" description="GPT can structure a proposal. The Forge can compile only declarative, trusted components; arbitrary research source remains stored and non-executable."/>
    {error && <Notice tone="error">{error}</Notice>}
    <div className="grid-2">
      <Card><div className="card-header"><div><h3>GPT-5.6 guided onboarding</h3><p>Live when a server key exists; otherwise unmistakably labeled sample state.</p></div><Badge tone="accent">Approval required</Badge></div><div className="card-body lab-form"><div className="field"><label htmlFor="scientist-goal">Scientific sensing goal</label><textarea className="textarea" id="scientist-goal" minLength={10} onChange={(event) => setGoal(event.target.value)} placeholder="Classify ... using paired spectra and ... ground truth" value={goal}/></div><div className="field"><label htmlFor="scientist-target">Target or outcome</label><input className="input" id="scientist-target" onChange={(event) => setTarget(event.target.value)} placeholder="Optional if described above" value={target}/></div><Button disabled={goal.trim().length < 10 || busy !== undefined} icon="scientist" onClick={() => void onboard()}>{busy === "onboarding" ? <LoadingDots label="Structuring cautious draft"/> : "Create onboarding draft"}</Button>{onboarding && <div className="structured-draft"><div><Badge tone={onboarding.mode === "live" ? "success" : "warning"}>{onboarding.label}</Badge><code>{onboarding.model}{onboarding.response_id ? ` · ${onboarding.response_id}` : ""}</code></div><pre>{JSON.stringify(onboarding.draft, null, 2)}</pre><Notice tone="warning">Model-authored proposal, not a measured result. Review and approve before creating experiments.</Notice></div>}</div></Card>
      <Card><div className="card-header"><div><h3>Declarative Algorithm Forge</h3><p>Trusted registry compiler with bounded depth, width, epochs, and batch size.</p></div><Badge tone={mode === "expert" ? "accent" : "neutral"}>{mode} mode</Badge></div><div className="card-body lab-form"><div className="field"><label htmlFor="forge-block">Primary block</label><select className="select" id="forge-block" onChange={(event) => setBlock(event.target.value)} value={block}><option value="conv1d">1D spectral CNN</option><option value="conv2d">2D patch CNN</option><option value="conv3d">3D cube CNN</option><option value="gaussian_channels">Differentiable Gaussian channels</option><option value="mlp">MLP</option><option value="pls">PLS / linear fallback</option></select></div><div className="card-footer-inline"><Button disabled={busy !== undefined} icon="check" onClick={() => void validateForge()} variant="secondary">{busy === "validate" ? "Validating…" : "Validate spec"}</Button><Button disabled={!algorithm || !datasetId || busy !== undefined} icon="play" onClick={() => void executeForge()}>{busy === "execute" ? <LoadingDots label="Executing trusted pipeline"/> : "Execute trusted spec"}</Button></div>{algorithm && <div className="result-json"><code>{JSON.stringify(algorithm, null, 2)}</code></div>}{forgeResult && <Notice><strong>Trusted experiment completed.</strong> The result came from an internal implementation, not generated source code.</Notice>}<div className="divider"/><Badge tone="warning">Research implementation draft<br/>Human review and sandbox validation required</Badge><p className="body-copy">Ideas outside the registry can be recorded for expert review, but this endpoint has no import, eval, subprocess, or training path.</p><Button disabled={busy !== undefined} icon="shield" onClick={() => void storeDraft()} variant="ghost">{busy === "draft" ? "Storing without execution…" : "Store non-executable research draft"}</Button>{researchDraft && <Notice tone="warning">Status: {String(researchDraft.status)} · executable: {String(researchDraft.executable)}</Notice>}</div></Card>
    </div>
  </section>;
}

export default function ScientistPage() {
  const {
    selectedCandidate, dataset, scientist, proposalId, runId, error, clearError,
    privateSummaryApproved, setPrivateSummaryApproved,
    requestScientist, approveScientist, executeScientist,
  } = useLab();
  const [action, setAction] = useState<"request"|"approve"|"execute">();
  const hasProposal = Boolean(proposalId || scientist.responseId !== "Unavailable");

  async function perform(kind: "request"|"approve"|"execute", fn: () => Promise<boolean>) {
    setAction(kind); await fn(); setAction(undefined);
  }

  return <LabShell>
    <div className="page-header"><div className="page-header-main"><div className="eyebrow">Stage 08 · GPT-5.6 scientist</div><h1>Turn measured failures into testable ideas.</h1><p>This is an evidence-grounded experimental workflow—not a chatbot. The model can propose a hypothesis; EvoLens validates the schema and deterministic code produces every measurement.</p></div><div className="page-actions"><Button disabled={!selectedCandidate||action!==undefined||(dataset?.kind==="uploaded"&&!privateSummaryApproved)} icon="spark" onClick={()=>void perform("request",requestScientist)}>{action==="request"?"Building evidence package…":hasProposal?"Request another proposal":"Request scientist proposal"}</Button></div></div>
    {error && <Notice tone="error"><div>{error} <button className="inline-button" onClick={clearError}>Dismiss</button></div></Notice>}
    <div className="science-boundary"><div><Icon name="shield"/><span><strong>Hard boundary</strong><small>Model output is a proposal, never a metric. Raw private spectra and held-out test records are excluded.</small></span></div><Badge tone="success">Structured outputs · allowlisted</Badge></div>
    <GuidedOnboardingAndForge/>
    {dataset?.kind === "uploaded" && <label className="private-consent"><input checked={privateSummaryApproved} onChange={(event)=>setPrivateSummaryApproved(event.target.checked)} type="checkbox"/><span><strong>Approve compact private evidence for GPT</strong><small>I understand that aggregate metrics, candidate summaries, and robustness results—not raw spectra or target records—will be sent to the configured OpenAI API.</small></span></label>}

    {!selectedCandidate ? <Card><EmptyState icon="scientist" title="Measured evidence is required" description="Complete a run and select a candidate before asking the scientist to propose an experiment." action={<Link className="button button-primary" href="/">Open Launch Laboratory</Link>}/></Card> : <div className="scientist-flow">
      <div className="flow-rail" aria-hidden="true"><i className="complete"/><span/><i className={hasProposal?"complete":""}/><span/><i className={scientist.approved?"complete":""}/><span/><i className={scientist.executed?"complete":""}/><span/><i className={scientist.interpretation?"complete":""}/></div>

      <Card className="scientist-step"><div className="step-number">01</div><div className="step-content"><div className="step-heading"><div><span>Deterministic EvoLens</span><h2>Evidence package</h2></div><Badge tone="success">Measured aggregate</Badge></div><div className="evidence-grid"><div><span>Run</span><strong>{runId ?? "Not reported"}</strong></div><div><span>Candidate</span><strong>{selectedCandidate.id}</strong></div><div><span>Task</span><strong>{dataset?.task ?? "Not reported"}</strong></div><div><span>{selectedCandidate.validation.primaryLabel}</span><strong>{selectedCandidate.validation.primary.toFixed(3)}</strong></div><div><span>Robustness</span><strong>{selectedCandidate.validation.robustness?.toFixed(3) ?? "Not reported"}</strong></div><div><span>Channels</span><strong>{selectedCandidate.channels.length}</strong></div></div><Notice>No raw spectra, target records, or held-out test observations are sent to the model.</Notice></div></Card>

      <Card className={`scientist-step ${hasProposal?"":"step-muted"}`}><div className="step-number">02</div><div className="step-content"><div className="step-heading"><div><span>Model-authored · unmeasured</span><h2>{scientist.mode === "fallback" && hasProposal ? "Sample scientist report — live GPT-5.6 disabled" : "Hypothesis proposed by GPT-5.6"}</h2></div>{hasProposal&&<Badge tone={scientist.mode==="live"?"accent":"warning"}>{scientist.mode==="live"?"Live response":"Offline fallback"}</Badge>}</div>{hasProposal ? <><blockquote>{scientist.hypothesis}</blockquote><div className="proposal-columns"><div><h3>Evidence used</h3>{scientist.evidence.length?<ul>{scientist.evidence.map(item=><li key={item}>{item}</li>)}</ul>:<p>No evidence citations reported.</p>}</div><div><h3>Uncertainty</h3><p>{scientist.uncertainty}</p></div></div><div className="audit-row"><span>Model <code>{scientist.model}</code></span><span>Response ID <code>{scientist.responseId}</code></span></div></> : <EmptyState title="No model proposal requested" description="EvoLens is ready to send the compact measured evidence package."/>}</div></Card>

      <Card className={`scientist-step ${hasProposal?"":"step-muted"}`}><div className="step-number">03</div><div className="step-content"><div className="step-heading"><div><span>Deterministic allowlist gate</span><h2>Experiment validated by EvoLens</h2></div><Badge tone={scientist.approved?"success":hasProposal?"warning":"neutral"}>{scientist.approved?"Approved":hasProposal?"Awaiting approval":"Waiting"}</Badge></div>{hasProposal&&scientist.experimentType ? <><div className="experiment-title"><Icon name="settings"/><div><span>Experiment type</span><strong>{scientist.experimentType.replaceAll("_"," ")}</strong></div></div><div className="parameter-grid">{Object.entries(scientist.parameters).map(([key,value])=><div key={key}><span>{key.replaceAll("_"," ")}</span><code>{String(value)}</code></div>)}</div><div className="proposal-columns"><div><h3>Control</h3><p>{scientist.control || "Not reported"}</p><h3>Expected observation</h3><p>{scientist.expected || "Not reported"}</p></div><div><h3>Falsification</h3><p>{scientist.falsification || "Not reported"}</p><h3>Stop condition</h3><p>{scientist.stopCondition || "Not reported"}</p></div></div>{scientist.cautions.map(caution=><Notice key={caution} tone="warning">{caution}</Notice>)}<Button disabled={!proposalId||scientist.approved||action!==undefined} icon="check" onClick={()=>void perform("approve",approveScientist)}>{action==="approve"?"Validating schema…":scientist.approved?"Experiment approved":"Validate and approve"}</Button></> : <EmptyState title="No proposed experiment" description="The allowlist gate opens after a structured proposal is returned."/>}</div></Card>

      <Card className={`scientist-step ${scientist.approved?"":"step-muted"}`}><div className="step-number">04</div><div className="step-content"><div className="step-heading"><div><span>Deterministic engine only</span><h2>Experiment executed</h2></div><Badge tone={scientist.executed?"success":scientist.approved?"accent":"neutral"}>{scientist.executed?"Measured":scientist.approved?"Ready":"Locked"}</Badge></div>{scientist.executed ? <div className="measured-result"><Icon name="pulse" size={24}/><div><span>Measured result</span><strong>{scientist.measuredResult ?? "Execution completed; result summary was not returned."}</strong></div></div> : <EmptyState title={scientist.approved?"Approved experiment is ready":"Approval required"} description={scientist.approved?"Run the allowlisted experiment with deterministic code.":"The execution control remains locked until validation and explicit approval."} action={scientist.approved?<Button disabled={action!==undefined} icon="play" onClick={()=>void perform("execute",executeScientist)}>{action==="execute"?"Executing measured experiment…":"Execute controlled experiment"}</Button>:undefined}/>}</div></Card>

      <Card className={`scientist-step ${scientist.interpretation?"":"step-muted"}`}><div className="step-number">05</div><div className="step-content"><div className="step-heading"><div><span>Model interpretation · grounded in result</span><h2>Post-experiment interpretation</h2></div><Badge>{scientist.interpretation?"Available":"Waiting for measurement"}</Badge></div>{scientist.interpretation ? <blockquote>{scientist.interpretation}</blockquote> : <EmptyState title="No interpretation yet" description="Interpretation remains empty until a deterministic measured result exists."/>}</div></Card>
    </div>}
  </LabShell>;
}
