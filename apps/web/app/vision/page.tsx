/* eslint-disable @next/next/no-img-element */
"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { LabShell } from "@/components/lab-shell";
import { useLab } from "@/components/lab-provider";
import { Badge, Card, EmptyState, Notice, SectionHeading } from "@/components/ui";
import { Icon } from "@/components/icons";
import { API_URL, api, getNumber, getObject } from "@/lib/api";
import type { SpatialArtifact } from "@/lib/types";

type Raster = number[][] | number[][][];

function imageUrl(value?: string) {
  if (!value) return undefined;
  return value.startsWith("http") || value.startsWith("data:") ? value : `${API_URL}${value}`;
}

function heatColor(value: number): [number, number, number] {
  const stops: Array<[number, number, number]> = [[35,42,83],[55,109,152],[66,178,145],[225,198,80],[236,99,81]];
  const scaled = Math.max(0, Math.min(.999, value)) * (stops.length - 1);
  const index = Math.floor(scaled), mix = scaled - index;
  return stops[index].map((channel, channelIndex) => Math.round(channel + (stops[index + 1][channelIndex] - channel) * mix)) as [number,number,number];
}

function RasterCanvas({ data, mode, className = "" }: { data: Raster; mode: "color" | "heat" | "classes" | "error"; className?: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || data.length === 0 || data[0].length === 0) return;
    const height = data.length, width = data[0].length;
    canvas.width = width; canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) return;
    const pixels = context.createImageData(width, height);
    const scalar = mode !== "color" ? data as number[][] : undefined;
    const values = scalar ? scalar.flat().filter(Number.isFinite) : [];
    const minimum = values.length ? Math.min(...values) : 0;
    const maximum = values.length ? Math.max(...values) : 1;
    const span = Math.max(maximum - minimum, Number.EPSILON);
    const classes = mode === "classes" ? [...new Set(values)].sort((a,b)=>a-b) : [];
    const palette: Array<[number,number,number]> = [[40,72,114],[67,178,143],[234,189,70],[215,91,108],[138,110,211],[78,159,210]];
    for (let row = 0; row < height; row += 1) for (let column = 0; column < width; column += 1) {
      let color: [number,number,number];
      if (mode === "color") {
        const input = (data as number[][][])[row][column];
        color = [0,1,2].map(index => Math.round(Math.max(0,Math.min(1,input[index] ?? input.at(-1) ?? 0))*255)) as [number,number,number];
      } else {
        const value = (data as number[][])[row][column];
        if (mode === "classes") color = palette[Math.max(0,classes.indexOf(value)) % palette.length];
        else if (mode === "error") color = value > 0 ? [234,82,90] : [25,40,53];
        else color = heatColor((value-minimum)/span);
      }
      const offset = (row*width+column)*4;
      pixels.data[offset]=color[0]; pixels.data[offset+1]=color[1]; pixels.data[offset+2]=color[2]; pixels.data[offset+3]=255;
    }
    context.putImageData(pixels,0,0);
  }, [data, mode]);
  return <canvas aria-hidden="true" className={`raster-canvas ${className}`} ref={canvasRef}/>;
}

function ArtifactVisual({ url, data, alt, label, mode }: { url?: string; data?: Raster; alt: string; label: string; mode: "color" | "heat" | "classes" | "error" }) {
  const src = imageUrl(url);
  return <div className="artifact-image" role="img" aria-label={alt}>{src ? <img alt="" src={src}/> : data ? <RasterCanvas data={data} mode={mode}/> : <div className="artifact-missing"><Icon name="vision"/><span>{label} not returned by API</span></div>}<span className="artifact-label-overlay">{label}</span></div>;
}

export default function VisionPage() {
  const { selectedCandidate, selectedStory, dataset, spatial, runId } = useLab();
  const [slider, setSlider] = useState(52);
  const [disabled, setDisabled] = useState<string>();
  const [ablationSpatial, setAblationSpatial] = useState<SpatialArtifact>();
  const [ablationMetric, setAblationMetric] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const shownSpatial = ablationSpatial ?? spatial;
  const spectralUnit = dataset?.wavelengthVerified ? "nm" : "band";

  async function toggleChannel(channelId: string) {
    if (!runId || !selectedCandidate) return;
    if (disabled === channelId) { setDisabled(undefined); setAblationSpatial(undefined); setAblationMetric(undefined); return; }
    const index = selectedCandidate.channels.findIndex(channel => channel.id === channelId);
    const recorded = spatial.channelAblation?.find(item => item.channelIndex === index);
    if (recorded) setAblationSpatial({ ...spatial, prediction: recorded.prediction, error: recorded.error });
    setDisabled(channelId); setBusy(true); setError(undefined); setAblationMetric(undefined);
    try {
      const raw = await api.runRobustness(runId, { experiment_type: "channel_ablation", candidate_id: selectedCandidate.id, channel_id: channelId });
      const ablations = Array.isArray(raw.channel_ablation) ? raw.channel_ablation : [];
      const returned = getObject(ablations[index]);
      const perturbed = getNumber(returned.perturbed);
      const degradation = getNumber(returned.absolute_degradation);
      const metricName = typeof raw.primary_metric === "string" ? raw.primary_metric : selectedCandidate.validation.primaryLabel;
      if (perturbed !== undefined) setAblationMetric(`${metricName}: ${perturbed.toFixed(3)}${degradation !== undefined ? ` · degradation ${degradation.toFixed(3)}` : ""}`);
      if (!recorded) setError("The robustness metric was measured, but this run did not return a spatial ablation artifact.");
    } catch (caught) { setError(caught instanceof Error ? caught.message : "The recorded ablation view could not be loaded."); }
    finally { setBusy(false); }
  }

  if (!selectedCandidate) return <LabShell><div className="page-header"><div className="page-header-main"><div className="eyebrow">Stage 04 · See through this eye</div><h1>Translate spectra into a task view.</h1></div></div><Card><EmptyState icon="vision" title="No measured eye to visualize" description="Complete a reproducible public run before opening spatial artifacts." action={<Link className="button button-primary" href="/">Launch laboratory</Link>}/></Card></LabShell>;

  const hasComparison = Boolean((shownSpatial.rgbUrl || shownSpatial.referenceRendering) && (shownSpatial.evolvedUrl || shownSpatial.evolvedFalseColor));
  const taskMode = selectedStory.task === "classification" ? "classes" : "heat";
  return <LabShell>
    <div className="page-header"><div className="page-header-main"><div className="eyebrow">Stage 04 · See through this eye</div><h1>See the task—not human color.</h1><p>Compare a conventional reference rendering with the candidate eye’s API-generated false color and measured task outputs.</p></div><div className="page-actions"><Badge tone="accent">{selectedStory.eyeName}</Badge><Badge>{dataset?.task ?? selectedStory.task}</Badge></div></div>
    <Notice tone="warning"><strong>False-color notice.</strong>&nbsp; {spatial.falseColorNotice ?? "The EvoLens rendering maps selected measurements to display colors for analysis. It is not what a human would literally see, and it does not validate physical hardware."}</Notice>

    <section className="section split-main vision-top">
      <Card><div className="card-header"><div><h3>RGB ↔ EvoLens comparison</h3><p>Drag the divider to compare API-provided artifacts</p></div><Badge tone={disabled ? "warning" : "success"}>{disabled ? `${disabled} ablated` : selectedCandidate.id}</Badge></div><div className="card-body">
        {hasComparison ? <><div className="comparison-slider">{shownSpatial.rgbUrl ? <img alt="Conventional reference rendering" src={imageUrl(shownSpatial.rgbUrl)}/> : <RasterCanvas data={shownSpatial.referenceRendering!} mode="color"/>}<div className="comparison-overlay" style={{clipPath:`inset(0 ${100-slider}% 0 0)`}}>{shownSpatial.evolvedUrl ? <img alt="EvoLens false-color analytical rendering" src={imageUrl(shownSpatial.evolvedUrl)}/> : <RasterCanvas data={shownSpatial.evolvedFalseColor!} mode="color"/>}</div><div className="comparison-divider" style={{left:`${slider}%`}}><i/><span><Icon name="chevron"/><Icon name="chevron"/></span></div><Badge className="comparison-label left-label">EvoLens false color</Badge><Badge className="comparison-label right-label">{spatial.referenceLabel ?? "Reference rendering"}</Badge></div><label className="sr-only" htmlFor="comparison">Comparison position</label><input className="range comparison-range" id="comparison" max="100" min="0" type="range" value={slider} onChange={(event)=>setSlider(Number(event.target.value))}/></> : <EmptyState title="Spatial comparison not returned" description="This run has a measured candidate but no reference and evolved spatial arrays or image URLs. EvoLens will not fabricate a fallback image."/>}
      </div></Card>
      <Card><div className="card-header"><div><h3>Channel ablation</h3><p>Load the deterministic recorded view</p></div><Icon name="pulse"/></div><div className="card-body"><p className="panel-copy">Disable one candidate response to request the corresponding measured task artifact. Click it again to restore the full eye.</p><div className="vision-channel-list">{selectedCandidate.channels.map(channel=><button className={disabled===channel.id?"disabled-channel":""} disabled={busy} key={channel.id} onClick={()=>void toggleChannel(channel.id)}><i style={{background:channel.color}}/><span><strong>{channel.id} · {channel.center.toFixed(0)} {spectralUnit}</strong><small>{channel.fwhm.toFixed(0)} {spectralUnit} FWHM</small></span><b>{disabled===channel.id?"Restore":"Disable"}</b></button>)}</div>{ablationMetric&&<Notice>{ablationMetric}</Notice>}{error&&<Notice tone="error">{error}</Notice>}</div></Card>
    </section>

    <section className="section"><SectionHeading eyebrow="Measured task space" title={selectedStory.task === "classification" ? "Labels, prediction, and disagreement" : "Target, prediction, and residual error"} description="Every visible artifact below is rendered from arrays or URLs returned by the run API. Missing artifacts remain explicitly unavailable."/><div className="vision-grid">
      <Card><ArtifactVisual alt={selectedStory.task === "classification" ? "Ground-truth class labels" : "Ground-truth regression target"} data={shownSpatial.groundTruth} label={selectedStory.task === "classification" ? "Ground-truth labels" : "Ground-truth target"} mode={taskMode} url={shownSpatial.targetUrl}/></Card>
      <Card><ArtifactVisual alt={selectedStory.task === "classification" ? "Predicted class labels" : "Predicted target"} data={shownSpatial.prediction} label={selectedStory.task === "classification" ? "Predicted classes" : "Prediction"} mode={taskMode} url={shownSpatial.predictionUrl}/></Card>
      <Card><ArtifactVisual alt={selectedStory.task === "classification" ? "Classification disagreement map" : "Prediction error heatmap"} data={shownSpatial.error} label={selectedStory.task === "classification" ? "Disagreement map" : "Error heatmap"} mode={selectedStory.task === "classification" ? "error" : "heat"} url={shownSpatial.errorUrl}/></Card>
    </div></section>

    <section className="section"><Card className="vision-footer"><div><Icon name="info"/><span><strong>Artifact boundary</strong><small>Images visualize the public dataset and deterministic virtual measurements. They do not claim an optical device has been built.</small></span></div><Link className="button button-primary" href="/scientist">Take evidence to scientist <Icon name="arrow"/></Link></Card></section>
  </LabShell>;
}
