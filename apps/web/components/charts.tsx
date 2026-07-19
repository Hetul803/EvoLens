"use client";

import type { Candidate, DatasetSummary, Generation } from "@/lib/types";
import { EmptyState } from "./ui";

function pointsToPath(points: Array<[number, number]>) {
  return points.map(([x, y], index) => `${index === 0 ? "M" : "L"}${x.toFixed(2)} ${y.toFixed(2)}`).join(" ");
}

export function SpectralResponseChart({ candidate, dataset, compact = false }: { candidate?: Candidate; dataset?: DatasetSummary; compact?: boolean }) {
  if (!candidate) return <EmptyState title="No measured eye yet" description="Prepare a reproducible public artifact or complete a live run to inspect response curves."/>;
  const width = 760;
  const height = compact ? 210 : 280;
  const left = 48, right = 18, top = 18, bottom = 34;
  const centers = candidate.channels.map((channel) => channel.center);
  const min = dataset?.wavelengthMin ?? Math.floor((Math.min(...centers) - 80) / 50) * 50;
  const max = dataset?.wavelengthMax ?? Math.ceil((Math.max(...centers) + 80) / 50) * 50;
  const innerW = width - left - right;
  const innerH = height - top - bottom;
  const x = (wavelength: number) => left + ((wavelength - min) / (max - min)) * innerW;
  const y = (value: number) => top + (1 - value) * innerH;
  const ticks = Array.from({ length: 7 }, (_, i) => min + ((max - min) * i) / 6);
  return <div className="chart-wrap"><svg aria-label="Normalized Gaussian spectral response curves" className="chart" role="img" viewBox={`0 0 ${width} ${height}`}>
    <defs><linearGradient id="spectrum-axis" x1="0" x2="1"><stop stopColor="#786bff"/><stop offset=".28" stopColor="#4ea5ff"/><stop offset=".5" stopColor="#51dba5"/><stop offset=".72" stopColor="#f1cd5d"/><stop offset="1" stopColor="#f47d67"/></linearGradient></defs>
    {[0, .25, .5, .75, 1].map((tick) => <g key={tick}><line className="grid-line" x1={left} x2={width-right} y1={y(tick)} y2={y(tick)}/><text className="axis-label" x={left-10} y={y(tick)+4} textAnchor="end">{tick.toFixed(tick === 0 || tick === 1 ? 0 : 2)}</text></g>)}
    <rect fill="url(#spectrum-axis)" height="2" opacity=".8" rx="1" width={innerW} x={left} y={height-bottom+6}/>
    {ticks.map((tick) => <g key={tick}><line className="tick-line" x1={x(tick)} x2={x(tick)} y1={height-bottom} y2={height-bottom+5}/><text className="axis-label" x={x(tick)} y={height-8} textAnchor="middle">{Math.round(tick)}</text></g>)}
    {candidate.channels.map((channel) => {
      const sigma = channel.fwhm / 2.355;
      const values = Array.from({ length: 121 }, (_, i) => {
        const wavelength = min + ((max-min)*i)/120;
        return [x(wavelength), y(Math.exp(-0.5 * ((wavelength-channel.center)/sigma)**2))] as [number, number];
      });
      return <g key={channel.id}><path d={`${pointsToPath(values)} L${x(max)} ${y(0)} L${x(min)} ${y(0)} Z`} fill={channel.color} opacity=".08"/><path className="response-line" d={pointsToPath(values)} stroke={channel.color}/><line stroke={channel.color} strokeDasharray="2 4" strokeOpacity=".45" x1={x(channel.center)} x2={x(channel.center)} y1={top} y2={height-bottom}/><text fill={channel.color} fontSize="11" fontWeight="700" x={x(channel.center)} y={top+10} textAnchor="middle">{channel.id} · {Math.round(channel.center)}</text></g>;
    })}
    <text className="axis-title" x={width/2} y={height-1} textAnchor="middle">{dataset?.wavelengthVerified ? "Wavelength (nm)" : "Band index · exact calibration required"}</text>
  </svg></div>;
}

export function EvolutionChart({ generations }: { generations: Generation[] }) {
  if (generations.length < 2) return <EmptyState title="Awaiting measured generations" description="This chart updates from engine SSE events or run polling—never from a decorative timer."/>;
  const width = 720, height = 250, left = 46, right = 18, top = 22, bottom = 34;
  const values = generations.map((generation) => generation.primaryMetric);
  const minValue = Math.min(...values);
  const maxValue = Math.max(...values);
  const spread = Math.max(maxValue - minValue, .02);
  const x = (index: number) => left + (index / (generations.length - 1)) * (width-left-right);
  const y = (value: number) => top + (1 - (value-(minValue-spread*.15))/(spread*1.3)) * (height-top-bottom);
  const points = generations.map((generation, index) => [x(index), y(generation.primaryMetric)] as [number,number]);
  return <div className="chart-wrap"><svg aria-label={`${generations.at(-1)?.primaryLabel} across measured generations`} className="chart" role="img" viewBox={`0 0 ${width} ${height}`}>
    {[0, .25, .5, .75, 1].map((tick) => { const value=minValue-spread*.15+spread*1.3*tick; return <g key={tick}><line className="grid-line" x1={left} x2={width-right} y1={y(value)} y2={y(value)}/><text className="axis-label" x={left-9} y={y(value)+4} textAnchor="end">{value.toFixed(2)}</text></g>; })}
    <path d={`${pointsToPath(points)} L${x(points.length-1)} ${height-bottom} L${x(0)} ${height-bottom} Z`} fill="url(#evolution-area)" opacity=".24"/>
    <defs><linearGradient id="evolution-area" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#62e5b4"/><stop offset="1" stopColor="#62e5b4" stopOpacity="0"/></linearGradient></defs>
    <path className="evolution-line" d={pointsToPath(points)}/>
    {points.map(([px,py], index) => <circle className={index === points.length-1 ? "latest-point" : "data-point"} cx={px} cy={py} key={generations[index].generation} r={index === points.length-1 ? 5 : 2.5}/>) }
    <text className="axis-title" x={width/2} y={height-3} textAnchor="middle">Measured generation</text>
  </svg></div>;
}

export function ParetoChart({ candidates }: { candidates: Candidate[] }) {
  const measurable = candidates.filter((candidate) => candidate.validation.robustness !== undefined);
  if (measurable.length === 0) return <EmptyState title="Pareto front unavailable" description="The engine has not returned candidate performance and robustness objectives yet."/>;
  const width=520,height=280,left=50,right=22,top=18,bottom=42;
  const xValues=measurable.map(c=>c.validation.primary), yValues=measurable.map(c=>c.validation.robustness ?? 0);
  const xMin=Math.min(...xValues)-.02,xMax=Math.max(...xValues)+.02,yMin=Math.min(...yValues)-.02,yMax=Math.max(...yValues)+.02;
  const x=(v:number)=>left+((v-xMin)/Math.max(xMax-xMin,.01))*(width-left-right);
  const y=(v:number)=>top+(1-(v-yMin)/Math.max(yMax-yMin,.01))*(height-top-bottom);
  return <div className="chart-wrap"><svg aria-label="Measured candidate Pareto front" className="chart" role="img" viewBox={`0 0 ${width} ${height}`}>
    {[0,.25,.5,.75,1].map(t=><g key={t}><line className="grid-line" x1={left} x2={width-right} y1={top+t*(height-top-bottom)} y2={top+t*(height-top-bottom)}/><line className="grid-line" x1={left+t*(width-left-right)} x2={left+t*(width-left-right)} y1={top} y2={height-bottom}/></g>)}
    {measurable.map((candidate,index)=><g key={candidate.id}><circle className={index===0?"pareto-selected":"pareto-point"} cx={x(candidate.validation.primary)} cy={y(candidate.validation.robustness ?? 0)} r={index===0?8:6}/><text className="point-label" x={x(candidate.validation.primary)+10} y={y(candidate.validation.robustness ?? 0)+4}>{candidate.id}</text></g>)}
    <text className="axis-title" x={width/2} y={height-4} textAnchor="middle">{measurable[0].validation.primaryLabel} →</text><text className="axis-title" textAnchor="middle" transform={`translate(12 ${height/2}) rotate(-90)`}>Robustness →</text>
  </svg></div>;
}
