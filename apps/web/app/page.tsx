"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { LabShell } from "@/components/lab-shell";
import { useLab } from "@/components/lab-provider";
import { SpectralResponseChart } from "@/components/charts";
import { Icon } from "@/components/icons";
import { Badge, Button, Card, LoadingDots, Notice, SectionHeading } from "@/components/ui";
import { DATASET_GALLERY } from "@/lib/gallery-data";
import { api, type ShowcaseComparison } from "@/lib/api";
import { PRODUCT } from "@/lib/product";
import type { DatasetStory, InstallStatus } from "@/lib/types";

const STATUS_LABEL: Record<InstallStatus, string> = {
  "not-installed": "Not installed",
  installing: "Preparing",
  ready: "Ready",
  error: "Needs attention",
};

function DatasetCard({ story }: { story: DatasetStory }) {
  const { selectedStory, selectStory, installStatus } = useLab();
  const selected = selectedStory.id === story.id;
  const status = installStatus[story.id];
  return (
    <Card className={`dataset-card dataset-${story.accent} ${selected ? "selected" : ""}`}>
      <button className="dataset-select" onClick={() => selectStory(story.id)} aria-pressed={selected}>
        <div className="dataset-visual" aria-hidden="true">
          <span className="orbit-ring ring-1"/><span className="orbit-ring ring-2"/>
          <span className="dataset-core"><Icon name={story.accent === "orbital" ? "vision" : "pulse"} size={24}/></span>
          <span className="spectrum-ray"/>
        </div>
        <div className="dataset-content">
          <div className="dataset-title-row"><div><span>{story.datasetName}</span><h3>{story.eyeName}</h3></div><Badge tone={status === "ready" ? "success" : status === "installing" ? "live" : status === "error" ? "warning" : "neutral"}>{STATUS_LABEL[status]}</Badge></div>
          <p>{story.description}</p>
          <div className="dataset-facts">
            <div><span>Provenance</span><strong>{story.organization}</strong></div>
            <div><span>Task</span><strong>{story.taskLabel}</strong></div>
            <div><span>Bands</span><strong>{story.bands}</strong></div>
            <div><span>Wavelength</span><strong>{story.wavelength}</strong></div>
            <div><span>License</span><strong>{story.license}</strong></div>
            <div><span>Version</span><strong>{story.version}</strong></div>
          </div>
          <div className="dataset-footer"><span><Icon name="spark" size={14}/>{story.judgePath}</span><span><Icon name="shield" size={14}/>{story.hardwareGrade}</span></div>
        </div>
        <span className="select-indicator"><Icon name={selected ? "check" : "arrow"}/></span>
      </button>
    </Card>
  );
}

function UploadDatasetPanel() {
  const { dataset, phase, uploadDataset } = useLab();
  const [file, setFile] = useState<File>();
  const [target, setTarget] = useState("target");
  const [group, setGroup] = useState("group_id");
  const [sampleId, setSampleId] = useState("");
  const [taskType, setTaskType] = useState<"auto"|"classification"|"regression">("auto");
  const [splitStrategy, setSplitStrategy] = useState<"auto"|"group_stratified"|"random">("auto");
  const uploading = phase === "loading";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    await uploadDataset(file, {
      target: target.trim() || "target",
      group: group.trim() || undefined,
      sampleId: sampleId.trim() || undefined,
      taskType,
      splitStrategy,
    });
  }

  return <Card className="upload-card">
    <form onSubmit={(event) => void submit(event)}>
      <div className="upload-intro">
        <span className="upload-icon"><Icon name="upload" size={20}/></span>
        <div><Badge tone="accent">Private · local only</Badge><h3>Analyze your own spectrum</h3><p>Upload a safe CSV or NPZ up to 100 MB. The API validates dimensions, finite values, wavelength order, targets, and group IDs before a run can start.</p></div>
      </div>
      <div className="upload-fields">
        <div className="field upload-file"><label htmlFor="spectral-file">Spectral file</label><input accept=".csv,.npz" className="input" id="spectral-file" onChange={(event) => setFile(event.target.files?.[0])} required type="file"/></div>
        <div className="field"><label htmlFor="target-column">Target column</label><input className="input" id="target-column" onChange={(event) => setTarget(event.target.value)} value={target}/></div>
        <div className="field"><label htmlFor="group-column">Group column</label><input className="input" id="group-column" onChange={(event) => setGroup(event.target.value)} placeholder="Leave blank if unavailable" value={group}/></div>
        <div className="field"><label htmlFor="sample-column">Sample ID column</label><input className="input" id="sample-column" onChange={(event) => setSampleId(event.target.value)} placeholder="Optional" value={sampleId}/></div>
        <div className="field"><label htmlFor="upload-task">Task type</label><select className="select" id="upload-task" onChange={(event)=>setTaskType(event.target.value as typeof taskType)} value={taskType}><option value="auto">Infer and validate</option><option value="classification">Classification</option><option value="regression">Regression</option></select></div>
        <div className="field"><label htmlFor="upload-split">Split strategy</label><select className="select" id="upload-split" onChange={(event)=>setSplitStrategy(event.target.value as typeof splitStrategy)} value={splitStrategy}><option value="auto">Group-aware when available</option><option value="group_stratified">Require grouped split</option><option value="random">Warned random fallback</option></select></div>
        <Button disabled={!file || uploading} icon="upload" type="submit">{uploading ? <LoadingDots label="Validating upload"/> : "Validate dataset"}</Button>
      </div>
      <Notice tone="warning">CSV spectral columns must be named like <code>wl_450</code>. NPZ requires <code>X</code>, <code>wavelengths</code>, and <code>y</code>; <code>groups</code> is strongly recommended. Files stay in the local EvoLens workspace and are never bundled.</Notice>
      {dataset?.kind === "uploaded" && <div className="upload-ready"><Icon name="check"/><span><strong>{dataset.name}</strong> is validated and ready for a measured run.</span></div>}
    </form>
  </Card>;
}

function TaskEyeComparison() {
  const [items, setItems] = useState<ShowcaseComparison[]>([]);
  useEffect(() => {
    let active = true;
    api.compareShowcases().then((value) => active && setItems(value)).catch(() => undefined);
    return () => { active = false; };
  }, []);
  if (items.length !== 2) return null;
  return <section className="section">
    <SectionHeading eyebrow="Measured task comparison" title="One spectrum does not fit every task" description="These designs were selected independently on different real datasets and objectives. Their channels are not claimed to transfer across tasks."/>
    <div className="grid-2 task-eye-comparison">{items.map(({dataset: compared, candidate, artifactSha256})=><Card key={compared.id}>
      <div className="card-header"><div><h3>{compared.task === "classification" ? "Orbital Eye" : "Soil Eye"}</h3><p>{compared.name} · {compared.task}</p></div><Badge tone="success">Measured artifact</Badge></div>
      <div className="card-body"><SpectralResponseChart candidate={candidate} dataset={compared}/><div className="channel-legend">{candidate.channels.map(channel=><div className="channel-pill" key={channel.id}><i style={{color:channel.color,background:channel.color}}/><strong>{channel.id}</strong><span>{channel.center.toFixed(1)} {compared.wavelengthVerified?"nm":"band"}</span></div>)}</div><div className="comparison-hash">Artifact <code>{artifactSha256.slice(0,16)}…</code></div></div>
    </Card>)}</div>
  </section>;
}

export default function LaunchPage() {
  const router = useRouter();
  const {
    selectedStory, dataset, config, updateConfig, phase, error, clearError,
    openWinningDemo, launchLiveRun, installStatus,
  } = useLab();
  const preparing = phase === "loading";
  const ready = dataset?.kind === "uploaded" || installStatus[selectedStory.id] === "ready";
  const activeName = dataset?.kind === "uploaded" ? dataset.name : selectedStory.eyeName;

  async function openDemo() {
    if (await openWinningDemo()) router.push("/arena");
  }
  async function launchLive() {
    if (await launchLiveRun()) router.push("/arena");
  }

  return <LabShell>
    <section className="launch-hero">
      <div className="hero-copy">
        <div className="eyebrow">Task-specific optical intelligence</div>
        <h1 className="hero-title">{PRODUCT.tagline}</h1>
        <p>{PRODUCT.description}</p>
        <div className="hero-principle"><span className="spectrum-rule"/><strong>One spectrum does not fit every task.</strong><span>Choose a real public scientific story, then measure what a smaller eye retains.</span></div>
      </div>
      <div className="hero-optic" aria-hidden="true">
        <div className="optic-source"><i/><i/><i/><i/><i/></div><div className="optic-beam"/><div className="optic-lens"><span/><span/><span/><span/></div><div className="optic-output"><i/><i/><i/><i/></div>
        <div className="optic-label source-label">Reference spectrum</div><div className="optic-label output-label">Candidate eye</div>
      </div>
    </section>

    <section className="section onboarding-paths">
      <SectionHeading eyebrow="Three ways in" title="Start at your scientific altitude" description="Every path converges on the same measured workflow, deterministic engine, and explicit physical-validation boundary."/>
      <div className="grid-3">
        <Card className="path-card"><Badge tone="accent">New project</Badge><Icon name="database" size={26}/><h3>Define a sensing goal</h3><p>Create a persistent workspace, describe the target and ground truth, then map your own spectra or cube.</p><Link className="button button-primary" href="/projects">Create a project</Link></Card>
        <Card className="path-card"><Badge tone="success">Winning demo</Badge><Icon name="spark" size={26}/><h3>See measured public evidence</h3><p>Use the pinned HYPSO or OSSL artifact, inspect its task-specific channels, images, provenance, and held-out metrics.</p><button className="button button-secondary" disabled={preparing} onClick={() => void openDemo()}>{preparing ? "Preparing…" : "Run winning demo"}</button></Card>
        <Card className="path-card"><Badge tone="warning">Guided GPT</Badge><Icon name="scientist" size={26}/><h3>Turn a goal into a cautious plan</h3><p>GPT-5.6 Sol proposes a structured onboarding draft. It cannot invent sensor evidence or execute an experiment without approval.</p><Link className="button button-secondary" href="/scientist">Open guided onboarding</Link></Card>
      </div>
    </section>

    {error && <div className="launch-error"><Notice tone="error"><div><strong>Engine response</strong><br/>{error}</div><button aria-label="Dismiss error" onClick={clearError}><Icon name="close" size={15}/></button></Notice></div>}

    <section className="section" aria-labelledby="gallery-title">
      <SectionHeading eyebrow="Real Dataset Gallery" title="Choose the eye to evolve" description="Each story starts from a versioned public source. Dataset preparation verifies provenance, dimensions, wavelength coverage, source terms, and group isolation before metrics can appear."/>
      <div className="grid-2" id="gallery-title">{DATASET_GALLERY.map((story) => <DatasetCard key={story.id} story={story}/>)}</div>
    </section>

    <TaskEyeComparison/>

    <section className="section">
      <SectionHeading eyebrow="Bring your own spectra" title="Or validate a private local dataset" description="Private files remain local. Only compact aggregate evidence can reach GPT, and only after a separate explicit approval."/>
      <UploadDatasetPanel/>
    </section>

    <section className="section launch-config">
      <SectionHeading eyebrow="Launch laboratory" title={`Configure ${activeName}`} description="The held-out test split remains sealed during evolution and candidate selection."/>
      <div className="split-main">
        <Card>
          <div className="card-header"><div><h3>Virtual sensor genome</h3><p>Gaussian spectral channels · deterministic seed</p></div><Badge tone="accent">{dataset?.task ?? selectedStory.task}</Badge></div>
          <div className="card-body config-grid">
            <div className="field config-mode"><span className="field-label">Channel count</span><div className="segmented"><button className={config.channelMode === "fixed" ? "active" : ""} onClick={() => updateConfig({ channelMode: "fixed" })}>Fixed K</button><button className={config.channelMode === "variable" ? "active" : ""} onClick={() => updateConfig({ channelMode: "variable" })}>Variable K</button></div></div>
            {config.channelMode === "fixed" ? <div className="field"><label htmlFor="channels">Channels</label><select className="select" id="channels" value={config.channels} onChange={(event) => updateConfig({ channels: Number(event.target.value) })}>{[2,3,4,5,6,7,8].map(value => <option key={value} value={value}>{value} channels</option>)}</select></div> : <><div className="field"><label htmlFor="min-channels">Minimum K</label><select className="select" id="min-channels" value={config.minChannels} onChange={(event) => updateConfig({ minChannels: Number(event.target.value) })}>{[2,3,4,5].map(value => <option key={value}>{value}</option>)}</select></div><div className="field"><label htmlFor="max-channels">Maximum K</label><select className="select" id="max-channels" value={config.maxChannels} onChange={(event) => updateConfig({ maxChannels: Number(event.target.value) })}>{[4,5,6,7,8].map(value => <option key={value}>{value}</option>)}</select></div></>}
            <div className="field"><label htmlFor="population">Population</label><select className="select" id="population" value={config.population} onChange={(event) => updateConfig({ population: Number(event.target.value) })}>{[8,12,18,24,32,48].map(value => <option key={value}>{value} eyes</option>)}</select></div>
            <div className="field"><label htmlFor="generations">Generations</label><select className="select" id="generations" value={config.generations} onChange={(event) => updateConfig({ generations: Number(event.target.value) })}>{[3,6,8,12,18,25].map(value => <option key={value}>{value}</option>)}</select></div>
            <div className="field"><label htmlFor="seed">Deterministic seed</label><input className="input" id="seed" min="0" type="number" value={config.seed} onChange={(event) => updateConfig({ seed: Number(event.target.value) })}/></div>
            <div className="field"><label htmlFor="estimator">Estimator</label><select className="select" id="estimator" value={config.estimator} onChange={(event) => updateConfig({ estimator: event.target.value as "ridge" | "extra_trees" })}><option value="extra_trees">Extra Trees</option><option value="ridge">Ridge</option></select></div>
            <div className="field range-field"><label htmlFor="noise">Noise stress <strong>{Math.round(config.noise*100)}%</strong></label><input className="range" id="noise" max="0.05" min="0" step="0.005" type="range" value={config.noise} onChange={(event) => updateConfig({ noise: Number(event.target.value) })}/><small>Used as a separate robustness objective.</small></div>
            <div className="field"><label htmlFor="min-fwhm">Minimum FWHM</label><input className="input" id="min-fwhm" min="5" type="number" value={config.minFwhm} onChange={(event) => updateConfig({ minFwhm: Number(event.target.value) })}/></div>
            <div className="field"><label htmlFor="max-fwhm">Maximum FWHM</label><input className="input" id="max-fwhm" min={config.minFwhm} type="number" value={config.maxFwhm} onChange={(event) => updateConfig({ maxFwhm: Number(event.target.value) })}/></div>
          </div>
        </Card>
        <div className="stack">
          <Card className="card-pad launch-card">
            <div className="launch-card-icon"><Icon name="spark" size={22}/></div><Badge tone="success">Real public · reproducible</Badge><h3>Run Winning Demo</h3><p>Prepare the pinned {selectedStory.datasetName} gallery artifact through the real engine. Values appear only if the API returns measured results and its manifest.</p>
            <Button className="button-wide" disabled={preparing} icon="play" onClick={() => void openDemo()}>{preparing ? <LoadingDots label="Preparing public artifact"/> : "Run Winning Demo"}</Button>
          </Card>
          <Card className="card-pad launch-card secondary-launch"><div className="launch-card-icon"><Icon name="arena" size={22}/></div><Badge>CPU mini run</Badge><h3>Live mini evolution</h3><p>Streams genuine generation events from the engine. Prepare or upload a dataset first; no progress is simulated in the browser.</p><Button className="button-wide" disabled={!ready || phase === "running"} icon="pulse" onClick={() => void launchLive()} variant="secondary">{ready ? "Launch measured evolution" : "Prepare dataset first"}</Button></Card>
        </div>
      </div>
    </section>

    {dataset && <section className="section"><SectionHeading eyebrow="Verified dataset" title="Ingest summary"/><Card className="dataset-summary-row">
      <div><span>Dataset</span><strong>{dataset.name}</strong></div><div><span>Samples</span><strong>{dataset.samples?.toLocaleString() ?? "API did not report"}</strong></div><div><span>Source bands</span><strong>{dataset.bands ?? "API did not report"}</strong></div><div><span>Groups / scenes</span><strong>{dataset.groups ?? "API did not report"}</strong></div><div><span>Wavelength</span><strong>{dataset.wavelengthMin !== undefined && dataset.wavelengthMax !== undefined ? dataset.wavelengthVerified ? `${dataset.wavelengthMin}–${dataset.wavelengthMax} nm` : `Bands ${dataset.wavelengthMin}–${dataset.wavelengthMax} · calibration required` : "API did not report"}</strong></div><div><span>Target</span><strong>{dataset.target}</strong></div>
    </Card></section>}
  </LabShell>;
}
