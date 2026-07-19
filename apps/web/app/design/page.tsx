"use client";

import Link from "next/link";
import { useState } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, EmptyState, LoadingDots, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

type ChannelResult = {
  id: string;
  method: string;
  channels: Array<{ center: number; fwhm: number; exposure: number; source_band_index?: number }>;
  validation_score: number;
  validation_metrics: Record<string, number>;
  test_metrics: null;
  selection_split: string;
  trace?: Array<Record<string, unknown>>;
  seed: number;
  transformed_input_checksum?: string;
  relationship_status?: string;
};

type SimplePlan = {
  technical_plan: {
    scientific_invariants: Record<string, string | number | boolean>;
    channel_search: { method: string; k_values: number[]; trials_per_k: number; selection_policy: string };
    modeling: Record<string, unknown>;
    robustness_tests: string[];
    seeds: { search: number };
    compute: { choice: string; relative_runtime: string };
  };
  technical_plan_checksum: string;
};

type ChannelCountRecommendation = {
  id: string;
  status: string;
  selected_k?: number;
  selected_design_id?: string;
  result?: {
    recommended_balance: number;
    maximum_validated_performance: number;
    smallest_acceptable_design: number;
    recommendation_confidence: string;
    main_uncertainty: string;
    held_out_test_used: false;
    k_results: Array<{
      k: number;
      validation_mean: number;
      validation_ci_95: { lower: number; upper: number };
      marginal_gain_over_previous_k?: number;
      worst_robustness_degradation: number;
      spectral_redundancy: number;
      selected_center_stability_nm: number;
      model_size_bytes: number;
      transform_latency_ms_per_sample: number;
      manufacturing_proxy: number;
      statistically_noninferior: boolean;
      satisfies_recommendation_policy: boolean;
    }>;
  };
};

export default function DesignLabPage() {
  const { capabilities, projectId, datasetId, currentProject, aggregate, mode, refreshProjectAggregate } = useCompleteLab();
  const [method, setMethod] = useState("mutual_information");
  const [channels, setChannels] = useState(4);
  const [trials, setTrials] = useState(8);
  const [seed, setSeed] = useState(42);
  const [channelStrategy, setChannelStrategy] = useState<"recommend" | "exact" | "up_to">("recommend");
  const [priority, setPriority] = useState<"performance" | "robustness" | "smaller_sensor" | "latency" | "balanced">("balanced");
  const [compute, setCompute] = useState<"quick" | "balanced" | "thorough">("balanced");
  const [variability, setVariability] = useState<"low" | "moderate" | "high">("moderate");
  const [deploymentEnvironment, setDeploymentEnvironment] = useState("field or operational deployment");
  const [acceptableError, setAcceptableError] = useState("");
  const [spatialAllowed, setSpatialAllowed] = useState(false);
  const [groupingUnit, setGroupingUnit] = useState<"scene" | "site" | "subject" | "batch" | "acquisition">("site");
  const [manufacturingPreference, setManufacturingPreference] = useState<"no_preference" | "broad_filters" | "narrow_filters" | "minimal_overlap">("minimal_overlap");
  const [simplePlan, setSimplePlan] = useState<SimplePlan>();
  const [recommendationOverride, setRecommendation] = useState<ChannelCountRecommendation>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [resultOverride, setResult] = useState<ChannelResult>();
  const methods = capabilities?.channel_methods ?? [];

  const savedDesign = aggregate?.selected_sensor_design;
  const savedMeasured = savedDesign?.result;
  const persistedResult: ChannelResult | undefined = savedDesign && savedMeasured?.channels ? {
      id: savedDesign.id,
      method: savedDesign.method,
      channels: savedMeasured.channels,
      validation_score: savedMeasured.validation_score ?? Number.NaN,
      validation_metrics: savedMeasured.validation_metrics ?? {},
      test_metrics: null,
      selection_split: "validation",
      trace: savedMeasured.trace,
      seed: Number((savedMeasured as Record<string, unknown>).seed ?? 42),
      transformed_input_checksum: savedDesign.transformed_input_checksum,
      relationship_status: savedDesign.relationship_status,
    } : undefined;
  const result = resultOverride?.id === savedDesign?.id ? resultOverride : persistedResult;
  const persistedRecommendation = aggregate?.versions.channel_count_recommendations?.[0] as unknown as ChannelCountRecommendation | undefined;
  const recommendation = recommendationOverride && aggregate?.versions.channel_count_recommendations.some((item) => item.id === recommendationOverride.id)
    ? recommendationOverride
    : persistedRecommendation;

  async function discover() {
    if (!datasetId || !projectId) return;
    setBusy(true);
    setError(undefined);
    try {
      let runMethod = method;
      let runChannels = channels;
      let runTrials = trials;
      let runSeed = seed;
      if (mode === "simple") {
        const plan = await labJson<SimplePlan>(`/lab/projects/${encodeURIComponent(projectId)}/simple-plan`, {
          method: "POST",
          body: JSON.stringify({
            task_type: currentProject?.task_type ?? "classification",
            maximum_hardware_channels: channels,
            channel_count_strategy: channelStrategy,
            exact_channels: channelStrategy === "exact" ? channels : null,
            priority,
            compute,
            operating_variability: variability,
            deployment_environment: deploymentEnvironment,
            acceptable_prediction_error: acceptableError ? Number(acceptableError) : null,
            spatial_information_allowed: spatialAllowed,
            grouping_unit: groupingUnit,
            manufacturing_preference: manufacturingPreference,
          }),
        });
        setSimplePlan(plan);
        runMethod = plan.technical_plan.channel_search.method;
        const kValues = plan.technical_plan.channel_search.k_values;
        runChannels = channelStrategy === "recommend" ? kValues[Math.min(2, kValues.length - 1)] : channels;
        runTrials = plan.technical_plan.channel_search.trials_per_k;
        runSeed = plan.technical_plan.seeds.search;
        if (channelStrategy !== "exact") {
          const value = await labJson<ChannelCountRecommendation>("/lab/channel-count/recommendations", {
            method: "POST",
            body: JSON.stringify({
              project_id: projectId,
              dataset_id: datasetId,
              task_type: currentProject?.task_type ?? "classification",
              method: runMethod,
              minimum_channels: channelStrategy === "up_to" ? 1 : Math.min(2, channels),
              maximum_hardware_channels: channels,
              matched_resamples: compute === "quick" ? 2 : compute === "thorough" ? 5 : 3,
              trials_per_k: runTrials,
              base_seed: runSeed,
              performance_retention: 0.98,
              noninferiority_margin: 0.02,
              maximum_robustness_degradation: variability === "high" ? 0.08 : 0.12,
              maximum_redundancy: 0.45,
              budget: {
                epochs: compute === "quick" ? 8 : compute === "thorough" ? 40 : 18,
                patience: 3,
                batch_size: 64,
                maximum_training_samples: 8000,
                maximum_trials: runTrials,
                device: "cpu",
              },
            }),
          });
          setRecommendation(value);
          await refreshProjectAggregate();
          return;
        }
      }
      const value = await labJson<ChannelResult>("/lab/channels", {
        method: "POST",
        body: JSON.stringify({
          project_id: projectId,
          dataset_id: datasetId,
          method: runMethod,
          task_type: currentProject?.task_type ?? "classification",
          channels: runChannels,
          seed: runSeed,
          trials: runTrials,
          budget: {
            epochs: compute === "quick" ? 8 : compute === "thorough" ? 40 : 18,
            patience: 3,
            batch_size: 64,
            maximum_training_samples: 8000,
            maximum_trials: runTrials,
            device: "cpu",
          },
        }),
      });
      setResult(value);
      await refreshProjectAggregate();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function selectK(k: number) {
    if (!projectId || !recommendation) return;
    setBusy(true);
    setError(undefined);
    try {
      await labJson(`/lab/projects/${encodeURIComponent(projectId)}/channel-count/${encodeURIComponent(recommendation.id)}/select`, {
        method: "POST",
        body: JSON.stringify({ k }),
      });
      await refreshProjectAggregate();
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Compact sensing search</div><h1>Design Lab</h1><p>Discover candidate virtual-sensor responses with validation-only selection. Simple mode translates deployment intent into a reviewable technical plan; Expert mode exposes the exact method, budget, and seed.</p></div><div className="page-actions"><Link className="button button-secondary" href="/arena">Open design-run evidence</Link></div></header>
    {!datasetId && <Notice tone="warning">Map data in the <Link href="/data"><u>Data Lab</u></Link> before channel discovery.</Notice>}
    {!projectId && <Notice tone="warning">Choose a project so every design version has durable provenance.</Notice>}
    {error && <Notice tone="error">{error}</Notice>}
    <div className="split-main section-tight">
      <Card>
        <div className="card-header"><div><h3>{mode === "simple" ? "Scientific constraints" : "Expert discovery configuration"}</h3><p>One immutable configuration and deterministic seed per experiment.</p></div><Badge tone="accent">Validation only</Badge></div>
        <div className="card-body lab-form">
          {mode === "simple" ? <>
            <div className="field"><label htmlFor="channel-strategy">Channel-count strategy</label><select className="select" id="channel-strategy" onChange={(event) => setChannelStrategy(event.target.value as typeof channelStrategy)} value={channelStrategy}><option value="recommend">Let EvoLens recommend</option><option value="exact">Use exactly</option><option value="up_to">Use up to</option></select></div>
            <div className="grid-3"><div className="field"><label htmlFor="channel-count">Maximum hardware channels</label><input className="input" id="channel-count" max={12} min={1} onChange={(event) => setChannels(Number(event.target.value))} type="number" value={channels}/></div><div className="field"><label htmlFor="simple-priority">Priority</label><select className="select" id="simple-priority" onChange={(event) => setPriority(event.target.value as typeof priority)} value={priority}><option value="balanced">Balanced evidence</option><option value="performance">Predictive performance</option><option value="robustness">Operating robustness</option><option value="smaller_sensor">Smaller sensor</option><option value="latency">Lower latency</option></select></div><div className="field"><label htmlFor="simple-compute">Available compute</label><select className="select" id="simple-compute" onChange={(event) => setCompute(event.target.value as typeof compute)} value={compute}><option value="quick">Quick</option><option value="balanced">Balanced</option><option value="thorough">Thorough</option></select></div></div>
            <div className="field"><label htmlFor="simple-variability">Expected operating variability</label><select className="select" id="simple-variability" onChange={(event) => setVariability(event.target.value as typeof variability)} value={variability}><option value="low">Controlled conditions</option><option value="moderate">Typical operating variation</option><option value="high">Wide field variation</option></select></div>
            <div className="grid-2"><div className="field"><label htmlFor="deployment-environment">Deployment environment</label><input className="input" id="deployment-environment" onChange={(event) => setDeploymentEnvironment(event.target.value)} placeholder="Laboratory, airborne, field, production line…" value={deploymentEnvironment}/></div><div className="field"><label htmlFor="acceptable-error">Acceptable prediction error</label><input className="input" id="acceptable-error" min={0} onChange={(event) => setAcceptableError(event.target.value)} placeholder="Optional task-scale threshold" step="any" type="number" value={acceptableError}/><small>Leave blank when a defensible threshold has not been established.</small></div></div>
            <div className="grid-2"><div className="field"><label htmlFor="grouping-unit">Samples that must stay together</label><select className="select" id="grouping-unit" onChange={(event) => setGroupingUnit(event.target.value as typeof groupingUnit)} value={groupingUnit}><option value="scene">Scene</option><option value="site">Site</option><option value="subject">Subject</option><option value="batch">Batch</option><option value="acquisition">Acquisition</option></select></div><div className="field"><label htmlFor="manufacturing-preference">Physical filter preference</label><select className="select" id="manufacturing-preference" onChange={(event) => setManufacturingPreference(event.target.value as typeof manufacturingPreference)} value={manufacturingPreference}><option value="no_preference">No preference established</option><option value="broad_filters">Prefer broader filters</option><option value="narrow_filters">Allow narrower filters</option><option value="minimal_overlap">Prefer minimal overlap</option></select></div></div>
            <label className="check-row"><input checked={spatialAllowed} onChange={(event) => setSpatialAllowed(event.target.checked)} type="checkbox"/><span><strong>Spatial information may be used</strong><small>When disabled, channel and model search use spectral measurements only. Enable only when deployment can reproduce the spatial context.</small></span></label>
          </> : <>
            <div className="field"><label htmlFor="design-method">Optimization method</label><select className="select" id="design-method" onChange={(event) => setMethod(event.target.value)} value={method}>{methods.filter((item) => item.id !== "nsga2_gaussian").map((item) => <option key={item.id} value={item.id}>{item.id.replaceAll("_", " ")} · {item.family}</option>)}</select></div>
            <div className="grid-3"><div className="field"><label htmlFor="channel-count">Channels</label><input className="input" id="channel-count" max={12} min={1} onChange={(event) => setChannels(Number(event.target.value))} type="number" value={channels}/></div><div className="field"><label htmlFor="design-trials">Trials</label><input className="input" id="design-trials" max={50} min={3} onChange={(event) => setTrials(Number(event.target.value))} type="number" value={trials}/></div><div className="field"><label htmlFor="design-seed">Reproducibility seed</label><input className="input" id="design-seed" min={0} onChange={(event) => setSeed(Number(event.target.value))} type="number" value={seed}/></div></div>
            {aggregate?.settings.translated_plan && <details className="technical-plan"><summary>Simple-mode configuration available for exact reproduction</summary><div className="result-json"><span>Persisted translated plan</span><code>{JSON.stringify(aggregate.settings.translated_plan, null, 2)}</code></div></details>}
          </>}
          {simplePlan && <details className="technical-plan" open><summary>How EvoLens configured this run</summary><div className="result-json"><span>Split and test policy</span><code>{JSON.stringify(simplePlan.technical_plan.scientific_invariants, null, 2)}</code><span>Channel search</span><code>{JSON.stringify(simplePlan.technical_plan.channel_search, null, 2)}</code><span>Model comparison</span><code>{JSON.stringify(simplePlan.technical_plan.modeling, null, 2)}</code><span>Robustness tests</span><code>{JSON.stringify(simplePlan.technical_plan.robustness_tests, null, 2)}</code></div></details>}
          <Notice tone="warning">Channel centers are candidate virtual-sensor parameters derived in software. Physical detectability, calibration, optical tolerances, and hardware validation remain out of scope.</Notice>
          <Button disabled={!datasetId || !projectId || busy} icon="spark" onClick={() => void discover()}>{busy ? <LoadingDots label="Discovering channels"/> : mode === "simple" ? "Review plan and discover sensor" : "Run validation-safe discovery"}</Button>
        </div>
      </Card>
      <Card><div className="card-header"><div><h3>Method catalog</h3><p>{methods.length} trusted routes remain available in Expert mode.</p></div></div><div className="method-list">{methods.map((item) => <div key={item.id}><span><strong>{item.id.replaceAll("_", " ")}</strong><small>{String(item.implementation ?? "trusted engine")}</small></span><Badge>{item.family}</Badge></div>)}</div></Card>
    </div>

    {recommendation?.result && <section className="section"><SectionHeading eyebrow="Validation-only K recommendation" title={`Recommended balance: ${recommendation.result.recommended_balance} channels`} description="Matched group-aware resamples compare each K. The held-out test is never used to choose channel count."/><Card><div className="card-header"><div><h3>Three defensible operating points</h3><p>Confidence: {recommendation.result.recommendation_confidence}. {recommendation.result.main_uncertainty}</p></div><Badge tone="success">Test not used</Badge></div><div className="card-body"><div className="grid-3"><div className="recommendation-choice"><span>Recommended balance</span><strong>{recommendation.result.recommended_balance} channels</strong><small>Smallest K satisfying noninferiority, robustness, redundancy, and hardware thresholds.</small><Button disabled={busy} onClick={() => void selectK(recommendation.result!.recommended_balance)}>Use recommendation</Button></div><div className="recommendation-choice"><span>Maximum validated performance</span><strong>{recommendation.result.maximum_validated_performance} channels</strong><small>Highest matched-validation mean within the hardware budget.</small><Button disabled={busy} onClick={() => void selectK(recommendation.result!.maximum_validated_performance)} variant="secondary">Use maximum performance</Button></div><div className="recommendation-choice"><span>Smallest acceptable design</span><strong>{recommendation.result.smallest_acceptable_design} channels</strong><small>Most compact design meeting the configured performance and robustness floor.</small><Button disabled={busy} onClick={() => void selectK(recommendation.result!.smallest_acceptable_design)} variant="secondary">Use smallest acceptable</Button></div></div><div className="table-wrap section-tight"><table className="data-table"><thead><tr><th>K</th><th>Validation mean (95% CI)</th><th>Marginal gain</th><th>Worst degradation</th><th>Redundancy</th><th>Center stability</th><th>Size</th><th>Latency</th><th>Policy</th></tr></thead><tbody>{recommendation.result.k_results.map((item) => <tr key={item.k}><td>{item.k}</td><td className="value">{item.validation_mean.toFixed(4)} ({item.validation_ci_95.lower.toFixed(4)}–{item.validation_ci_95.upper.toFixed(4)})</td><td>{item.marginal_gain_over_previous_k?.toFixed(4) ?? "Baseline K"}</td><td>{item.worst_robustness_degradation.toFixed(4)}</td><td>{item.spectral_redundancy.toFixed(3)}</td><td>{item.selected_center_stability_nm.toFixed(2)} nm</td><td>{(item.model_size_bytes / 1024).toFixed(1)} KB</td><td>{item.transform_latency_ms_per_sample.toFixed(4)} ms/sample</td><td><Badge tone={item.satisfies_recommendation_policy ? "success" : "neutral"}>{item.satisfies_recommendation_policy ? "Meets policy" : item.statistically_noninferior ? "Engineering limit" : "Inferior"}</Badge></td></tr>)}</tbody></table></div><Notice>Choosing a different K is an explicit override. It selects a new sensor-design version and clears downstream model, verification, inference, and export selections.</Notice></div></Card></section>}

    <section className="section"><SectionHeading eyebrow="Persisted experiment output" title="Selected candidate virtual sensor" description="This version reloads from the project aggregate. Design selection never uses the held-out test."/>
      {!result ? <Card><EmptyState icon="eye" title="No selected design" description="Configure constraints and run a deterministic validation experiment."/></Card> : <Card>
        <div className="card-header"><div><h3>{result.method.replaceAll("_", " ")}</h3><p>Seed {result.seed} · selection split {result.selection_split}</p></div><div className="badge-row"><Badge tone="success">Test sealed</Badge>{result.relationship_status && <Badge>{result.relationship_status.replaceAll("_", " ")}</Badge>}</div></div>
        <div className="card-body"><div className="grid-4">{result.channels.map((channel, index) => <div className="channel-result" key={`${channel.center}-${index}`}><i style={{background:`hsl(${200 + index * 35} 70% 65%)`}}/><span><strong>C{index + 1}</strong><small>{channel.source_band_index === undefined ? "Gaussian response" : `Source band ${channel.source_band_index}`}</small></span><b>{channel.center.toFixed(2)}</b><em>Bandwidth {channel.fwhm.toFixed(2)}</em></div>)}</div><div className="result-banner"><span>Validation score</span><strong>{Number.isFinite(result.validation_score) ? result.validation_score.toFixed(4) : "See metrics"}</strong><small>{JSON.stringify(result.validation_metrics)}</small></div>{result.transformed_input_checksum && <div className="key-value"><span>Compact-measurement checksum</span><code>{result.transformed_input_checksum}</code></div>}<div className="card-footer-inline"><Link className="button button-primary" href="/models">Train on this selected eye</Link><Link className="button button-secondary" href="/candidate">Inspect selected candidate</Link></div></div>
      </Card>}
    </section>
  </LabShell>;
}
