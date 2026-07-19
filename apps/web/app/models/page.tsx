"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, EmptyState, LoadingDots, Metric, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

type ModelResult = {
  id: string;
  status: string;
  model_name?: string;
  selected_model?: string;
  validation_metrics?: Record<string, number>;
  test_metrics?: Record<string, number>;
  validation_primary?: number;
  test_primary?: number;
  split?: { strategy: string; group_aware: boolean };
  selection_statement?: string;
  model_size_bytes?: number;
  training_seconds?: number;
  device?: string;
  trials?: Array<{ model_name: string; validation_primary: number; training_seconds: number; model_size_bytes: number }>;
  final?: ModelResult;
  input_mode?: "full_spectrum" | "selected_virtual_sensor";
  sensor_design_id?: string;
  source_bands?: number;
  input_dimensionality?: number;
  transformed_input_checksum?: string;
  full_spectrum_reference?: {
    id: string;
    input_mode: string;
    result?: { final?: ModelResult };
  };
};
type Recommendation = { suggested_model: string; reason: { samples: number; bands: number; has_cube: boolean }; warning: string; neural_not_automatic: boolean };

function primaryMetric(result?: ModelResult) {
  return result?.final ?? result;
}

export default function ModelLabPage() {
  const { capabilities, projectId, datasetId, currentProject, aggregate, modelExperimentId, setModelExperimentId, mode, refreshProjects, refreshProjectAggregate } = useCompleteLab();
  const task = currentProject?.task_type ?? "classification";
  const models = useMemo(() => capabilities?.models.filter((item) => item.task === task || item.task === "both") ?? [], [capabilities, task]);
  const [automatic, setAutomatic] = useState(true);
  const [inputMode, setInputMode] = useState<"selected_virtual_sensor" | "full_spectrum">("selected_virtual_sensor");
  const [modelName, setModelName] = useState(task === "classification" ? "extra_trees_classifier" : "pls");
  const [includeNeural, setIncludeNeural] = useState(true);
  const [thorough, setThorough] = useState(false);
  const [epochs, setEpochs] = useState(12);
  const [trials, setTrials] = useState(8);
  const [seed, setSeed] = useState(42);
  const [preprocessing, setPreprocessing] = useState<string[]>(["scaling"]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [resultOverride, setResult] = useState<ModelResult>();
  const [recommendation, setRecommendation] = useState<Recommendation>();

  useEffect(() => {
    if (!datasetId) return;
    labJson<Recommendation>(`/lab/datasets/${encodeURIComponent(datasetId)}/recommendation?task_type=${task}`).then(setRecommendation).catch(() => setRecommendation(undefined));
  }, [datasetId, task]);
  const savedModel = aggregate?.selected_model;
  const persistedResult: ModelResult | undefined = savedModel?.result ? {
      ...(savedModel.result as ModelResult),
      id: savedModel.id,
      status: savedModel.status,
      model_name: savedModel.model_name,
      input_mode: savedModel.input_mode === "selected_virtual_sensor" ? "selected_virtual_sensor" : "full_spectrum",
      sensor_design_id: savedModel.sensor_design_id,
      transformed_input_checksum: savedModel.transformed_input_checksum,
    } : undefined;
  const result = resultOverride?.id === savedModel?.id ? resultOverride : persistedResult;
  const effectiveModelName = models.some((item) => item.id === modelName)
    ? modelName
    : task === "classification" ? "extra_trees_classifier" : "pls";

  function togglePreprocessing(value: string) {
    setPreprocessing((items) => items.includes(value) ? items.filter((item) => item !== value) : [...items, value]);
  }

  async function train() {
    if (!datasetId || (inputMode === "selected_virtual_sensor" && !aggregate?.selected_sensor_design)) return;
    setBusy(true);
    setError(undefined);
    setResult(undefined);
    try {
      const budget = { epochs, patience: Math.min(4, epochs), batch_size: 64, maximum_training_samples: 8000, maximum_trials: trials, device: "cpu" };
      const value = await labJson<ModelResult>(automatic ? "/lab/models/compare" : "/lab/models/train", {
        method: "POST",
        body: JSON.stringify(automatic ? {
          project_id: projectId ?? null,
          dataset_id: datasetId,
          task_type: task,
          input_mode: inputMode,
          sensor_design_id: inputMode === "selected_virtual_sensor" ? aggregate?.selected_sensor_design?.id : null,
          include_full_spectrum_reference: inputMode === "selected_virtual_sensor",
          seed,
          thorough,
          include_neural: includeNeural,
          budget,
        } : {
          project_id: projectId ?? null,
          dataset_id: datasetId,
          model_name: effectiveModelName,
          task_type: task,
          input_mode: inputMode,
          sensor_design_id: inputMode === "selected_virtual_sensor" ? aggregate?.selected_sensor_design?.id : null,
          seed,
          preprocessing,
          budget,
        }),
      });
      setResult(value);
      setModelExperimentId(value.id);
      await refreshProjects();
      await refreshProjectAggregate();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  const measured = primaryMetric(result);
  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Selected eye ↔ full-spectrum reference</div><h1>Model Lab</h1><p>Train on the exact selected virtual sensor or on all eligible source bands. Automatic comparison selects on validation, freezes the model family, and opens the held-out test once.</p></div><div className="page-actions"><Link className="button button-secondary" href="/verification">Verification Lab</Link></div></header>
    {!datasetId && <Notice tone="warning">A mapped or installed dataset is required. Continue in <Link href="/data"><u>Data Lab</u></Link>.</Notice>}
    {datasetId && !aggregate?.selected_sensor_design && inputMode === "selected_virtual_sensor" && <Notice tone="warning">Select a sensor design in <Link href="/design"><u>Design Lab</u></Link> before training a selected-eye model.</Notice>}
    {error && <Notice tone="error">{error}</Notice>}
    {recommendation && <Notice><strong>Dataset-aware starting point: {recommendation.suggested_model.replaceAll("_", " ")}.</strong> {recommendation.warning} Evidence: {recommendation.reason.samples} samples × {recommendation.reason.bands} bands{recommendation.reason.has_cube ? " with a cube" : ""}.</Notice>}
    <div className="split-main section-tight">
      <Card>
        <div className="card-header"><div><h3>Experiment contract</h3><p>{datasetId ?? "No dataset selected"}</p></div><Badge tone="accent">{task}</Badge></div>
        <div className="card-body lab-form">
          <div className="field"><span className="field-label">Model input</span><div className="segmented"><button className={inputMode === "selected_virtual_sensor" ? "active" : ""} onClick={() => setInputMode("selected_virtual_sensor")}>Selected virtual sensor</button><button className={inputMode === "full_spectrum" ? "active" : ""} onClick={() => setInputMode("full_spectrum")}>Full-spectrum reference</button></div><small>{inputMode === "selected_virtual_sensor" ? `Uses design ${aggregate?.selected_sensor_design?.id.slice(0, 8) ?? "not selected"} and its exact response matrix.` : "Uses every eligible source band and no selected sensor design."}</small></div>
          <div className="field"><span className="field-label">Training route</span><div className="segmented"><button className={automatic ? "active" : ""} onClick={() => setAutomatic(true)}>Automatic comparison</button><button className={!automatic ? "active" : ""} onClick={() => setAutomatic(false)}>Fixed model</button></div></div>
          {automatic ? <>
            <div className="toggle-row"><div><span>Include neural candidates</span><small>MLP and 1D CNN; spatial models appear for mapped cubes.</small></div><button aria-label="Toggle neural candidates" className={`switch ${includeNeural ? "on" : ""}`} onClick={() => setIncludeNeural((value) => !value)}><i/></button></div>
            <div className="toggle-row"><div><span>Thorough classical comparison</span><small>Add SVM, forest, and calibrated routes within the trial cap.</small></div><button aria-label="Toggle thorough comparison" className={`switch ${thorough ? "on" : ""}`} onClick={() => setThorough((value) => !value)}><i/></button></div>
          </> : <div className="field"><label htmlFor="model-name">Trusted model</label><select className="select" id="model-name" onChange={(event) => setModelName(event.target.value)} value={effectiveModelName}>{models.map((item) => <option key={item.id} value={item.id}>{item.id.replaceAll("_", " ")} · {item.family}</option>)}</select></div>}
          {mode === "expert" && !automatic && <div className="field"><span className="field-label">Preprocessing</span><div className="check-grid">{["snv", "smoothing", "derivative", "scaling"].map((item) => <label key={item}><input checked={preprocessing.includes(item)} onChange={() => togglePreprocessing(item)} type="checkbox"/>{item}</label>)}</div></div>}
          <div className="grid-3"><div className="field"><label htmlFor="model-epochs">Epoch cap</label><input className="input" id="model-epochs" max={100} min={1} onChange={(event) => setEpochs(Number(event.target.value))} type="number" value={epochs}/></div><div className="field"><label htmlFor="model-trials">Trial cap</label><input className="input" id="model-trials" max={50} min={1} onChange={(event) => setTrials(Number(event.target.value))} type="number" value={trials}/></div><div className="field"><label htmlFor="model-seed">Seed</label><input className="input" id="model-seed" min={0} onChange={(event) => setSeed(Number(event.target.value))} type="number" value={seed}/></div></div>
          <Notice tone="warning">Neural models use early stopping, deterministic seeds, class weighting, learning-rate scheduling, and gradient clipping. More capacity is not evidence of better generalization.</Notice>
          <Button disabled={!datasetId || busy || (inputMode === "selected_virtual_sensor" && !aggregate?.selected_sensor_design)} icon="play" onClick={() => void train()}>{busy ? <LoadingDots label="Training measured models"/> : automatic ? "Compare, select, and freeze model" : "Train fixed model"}</Button>
        </div>
      </Card>
      <Card>
        <div className="card-header"><div><h3>Available registry</h3><p>{models.length} compatible trusted implementations.</p></div></div>
        <div className="registry-list">{models.map((item) => <div key={item.id}><span><strong>{item.id.replaceAll("_", " ")}</strong><small>{String(item.structure ?? item.family)}</small></span><Badge>{item.family}</Badge></div>)}</div>
      </Card>
    </div>

    <section className="section"><SectionHeading eyebrow="Measured experiment" title="Model result" description="Validation selected the family; held-out test is displayed only for the frozen final model."/>
      {!measured ? <Card><EmptyState icon="arena" title={modelExperimentId ? "Saved model is selected" : "No model trained in this view"} description={modelExperimentId ? `Experiment ${modelExperimentId} is available for verification.` : "Run a fixed or automatic experiment to produce measured evidence."}/></Card> : <Card>
        <div className="card-header"><div><h3>{(result?.selected_model ?? result?.model_name ?? measured.model_name ?? "selected model").replaceAll("_", " ")}</h3><p>{measured.selection_statement}</p></div><div className="badge-row"><Badge tone="success">Frozen then tested</Badge><Badge tone="accent">{result?.input_mode === "selected_virtual_sensor" ? "Model trained on selected virtual sensor" : "Full-spectrum reference model"}</Badge></div></div>
        <div className="card-body"><div className="grid-4"><Metric accent label="Validation primary" value={measured.validation_primary?.toFixed(4) ?? "Not reported"}/><Metric label="Held-out test" value={measured.test_primary?.toFixed(4) ?? "Not opened"}/><Metric label="Input dimensionality" value={String(result?.input_dimensionality ?? measured.input_dimensionality ?? "Not reported")} detail={result?.source_bands ? `${result.source_bands} source bands` : undefined}/><Metric label="Model size" value={measured.model_size_bytes === undefined ? "Not reported" : `${(measured.model_size_bytes / 1024).toFixed(1)} KB`}/></div>
        {result?.trials && <div className="table-wrap section-tight"><table className="data-table"><thead><tr><th>Validation candidate</th><th>Primary</th><th>Time</th><th>Size</th></tr></thead><tbody>{result.trials.map((trial) => <tr key={trial.model_name}><td>{trial.model_name.replaceAll("_", " ")}</td><td className="value">{trial.validation_primary.toFixed(4)}</td><td>{trial.training_seconds.toFixed(2)} s</td><td>{(trial.model_size_bytes / 1024).toFixed(1)} KB</td></tr>)}</tbody></table></div>}
        <div className="result-json"><span>Validation</span><code>{JSON.stringify(measured.validation_metrics)}</code><span>Held-out test</span><code>{JSON.stringify(measured.test_metrics)}</code></div><div className="card-footer-inline"><Link className="button button-primary" href="/verification">Challenge this model</Link><Link className="button button-secondary" href="/inference">Open Inference Lab</Link></div></div>
      </Card>}
    </section>
  </LabShell>;
}
