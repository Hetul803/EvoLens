"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useCompleteLab } from "@/components/complete-lab-provider";
import { LabShell } from "@/components/lab-shell";
import { Badge, Button, Card, LoadingDots, Notice, SectionHeading } from "@/components/ui";
import { labJson, readableError } from "@/lib/lab-api";

type GptStatus = {
  mode: "live_ready" | "offline_sample";
  label: string;
  model: string;
  api_key_present: boolean;
  api_key_exposed_to_frontend: false;
  budget: {
    calls_used: number;
    maximum_calls: number;
    calls_remaining: number;
    maximum_input_tokens: number;
    maximum_output_tokens: number;
    maximum_estimated_project_spend_usd: number | null;
    require_approval_before_followup: true;
  };
};
type Connection = { status: string; model: string; response_id: string; usage: { input_tokens: number; output_tokens: number }; estimated_cost_usd: number | null; cost_note: string; key_exposed_to_frontend: false };
type LocalSettings = {
  locations: Record<string, string>;
  storage_use: Record<string, { bytes: number; files: number }>;
  retention: Record<string, string>;
  connectivity: { api: string; openai: string; openai_key_exposed: false };
  binding: { bind_address: string; loopback_only: boolean; security_boundary?: string; remote_binding_allowed: boolean; statement: string };
  privacy: { raw_private_data_sent_to_openai_by_default: false; browser_receives_openai_key: false; physical_validation_in_scope: false; statement: string };
  defaults: { interface_mode: string; maximum_upload_bytes: number; openai_model: string; group_aware_splits: true; held_out_test_sealed_during_selection: true };
  record_counts: { projects: number; private_imports: number; models: number; exports: number };
};

function bytes(value = 0) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 ** 2) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 ** 3) return `${(value / 1024 ** 2).toFixed(1)} MB`;
  return `${(value / 1024 ** 3).toFixed(2)} GB`;
}

export default function SettingsPage() {
  const { mode, setMode, projectId, capabilities } = useCompleteLab();
  const [status, setStatus] = useState<GptStatus>();
  const [connection, setConnection] = useState<Connection>();
  const [local, setLocal] = useState<LocalSettings>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  useEffect(() => {
    labJson<GptStatus>(`/lab/gpt/status${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`).then(setStatus).catch((caught: unknown) => setError(readableError(caught)));
    labJson<LocalSettings>("/lab/settings/local").then(setLocal).catch((caught: unknown) => setError(readableError(caught)));
  }, [projectId]);

  async function testConnection() {
    setBusy(true);
    setError(undefined);
    try {
      const value = await labJson<Connection>("/lab/gpt/connection-test", { method: "POST" });
      setConnection(value);
      const fresh = await labJson<GptStatus>(`/lab/gpt/status${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`);
      setStatus(fresh);
    } catch (caught) {
      setError(readableError(caught));
    } finally {
      setBusy(false);
    }
  }

  return <LabShell>
    <header className="page-header"><div className="page-header-main"><div className="eyebrow">Local product controls</div><h1>Settings</h1><p>Choose interface depth, inspect GPT-5.6 readiness, and review explicit call budgets. Secrets remain server-side and are never returned to the browser.</p></div></header>
    {error && <Notice tone="error">{error}</Notice>}
    <div className="grid-2 section-tight">
      <Card>
        <div className="card-header"><div><h3>Interface mode</h3><p>Both modes use identical scientific safeguards and measured results.</p></div><Badge tone="accent">{mode}</Badge></div>
        <div className="card-body lab-form"><div className="segmented"><button className={mode === "simple" ? "active" : ""} onClick={() => setMode("simple")} type="button">Simple</button><button className={mode === "expert" ? "active" : ""} onClick={() => setMode("expert")} type="button">Expert</button></div><Notice><strong>Simple</strong> translates scientific and deployment intent into a reviewable technical plan. <strong>Expert</strong> exposes the exact generated configuration and every advanced control. The project remembers this choice.</Notice></div>
      </Card>
      <Card>
        <div className="card-header"><div><h3>GPT-5.6 Sol</h3><p>Responses API · structured outputs · explicit reasoning effort</p></div><Badge tone={status?.mode === "live_ready" ? "success" : "warning"}>{status?.mode === "live_ready" ? "Live ready" : "Offline sample"}</Badge></div>
        <div className="card-body stack"><div className="key-value"><span>Model</span><code>{status?.model ?? capabilities?.gpt.model ?? "gpt-5.6-sol"}</code></div><div className="key-value"><span>Server key detected</span><strong>{status?.api_key_present ? "Yes" : "No"}</strong></div><div className="key-value"><span>Key exposed to frontend</span><strong>{status?.api_key_exposed_to_frontend ? "Unexpected" : "Never"}</strong></div><Notice tone={status?.api_key_present ? "info" : "warning"}>{status?.label ?? "Checking GPT status."}</Notice><Button disabled={busy || !status?.api_key_present} icon="pulse" onClick={() => void testConnection()}>{busy ? <LoadingDots label="Testing one small call"/> : "Run connection test"}</Button>{connection && <div className="result-json"><span>Response ID</span><code>{connection.response_id}</code><span>Usage</span><code>{connection.usage.input_tokens} input · {connection.usage.output_tokens} output tokens</code><span>Cost</span><code>{connection.estimated_cost_usd === null ? connection.cost_note : `$${connection.estimated_cost_usd.toFixed(6)}`}</code></div>}</div>
      </Card>
    </div>
    <section className="section"><SectionHeading eyebrow="Local data boundary" title="Storage, connectivity, and retention" description="Locations are reported by the running API. Credentials and private records are never returned."/><div className="grid-2">
      <Card><div className="card-header"><div><h3>Local locations</h3><p>Database, private imports, generated models, inference outputs, and exports.</p></div><Badge tone={local?.binding.loopback_only ? "success" : "warning"}>{local?.binding.loopback_only ? "Loopback only" : "External boundary"}</Badge></div><div className="card-body stack"><div className="key-value"><span>Local data directory</span><code>{local?.locations.local_data_directory ?? "Checking…"}</code></div><div className="key-value"><span>Database</span><code>{local?.locations.database_location ?? "Checking…"}</code></div><div className="key-value"><span>Artifacts</span><code>{local?.locations.artifact_location ?? "Checking…"}</code></div><div className="key-value"><span>Private imports</span><code>{local?.locations.private_import_location ?? "Checking…"}</code></div><div className="key-value"><span>Exports</span><code>{local?.locations.export_location ?? "Checking…"}</code></div><div className="grid-3"><div className="metric"><span>Total runtime</span><strong>{bytes(local?.storage_use.runtime.bytes)}</strong><small>{local?.storage_use.runtime.files ?? 0} files</small></div><div className="metric"><span>Models</span><strong>{bytes(local?.storage_use.models.bytes)}</strong><small>{local?.record_counts.models ?? 0} records</small></div><div className="metric"><span>Exports</span><strong>{bytes(local?.storage_use.exports.bytes)}</strong><small>{local?.record_counts.exports ?? 0} records</small></div></div></div></Card>
      <Card><div className="card-header"><div><h3>Security boundary</h3><p>Private-data APIs refuse an undeclared non-loopback deployment.</p></div><Badge tone={local?.binding.remote_binding_allowed ? "success" : "warning"}>{local?.connectivity.api ?? "Checking"}</Badge></div><div className="card-body stack"><div className="key-value"><span>API bind address</span><code>{local?.binding.bind_address ?? "Checking…"}</code></div><div className="key-value"><span>Security boundary</span><strong>{local?.binding.security_boundary?.replaceAll("_", " ") ?? "Not declared"}</strong></div><div className="key-value"><span>OpenAI connectivity</span><strong>{local?.connectivity.openai.replaceAll("_", " ") ?? "Checking…"}</strong></div><div className="key-value"><span>OpenAI key in browser</span><strong>{local?.connectivity.openai_key_exposed ? "Unexpected" : "Never"}</strong></div><Notice tone={local?.binding.loopback_only ? "info" : "warning"}>{local?.binding.statement ?? "Checking bind security."}</Notice><Notice>{local?.privacy.statement ?? "Private data remains local by default."}</Notice></div></Card>
    </div></section>
    <section className="section"><SectionHeading eyebrow="Retention and deletion" title="Explicit, recoverable local controls" description="Scientific records are retained until you act. Archiving is safer than deletion when evidence may be needed later."/><div className="grid-2"><Card className="card-pad stack"><Badge>Projects</Badge><h3 className="plain-heading">Manage project evidence</h3><p className="body-copy">Rename, duplicate, archive, restore, or soft-delete a project from its command center. Deletion requires confirmation and preserves referential integrity for recovery.</p><Link className="button button-secondary" href={projectId ? `/projects/${projectId}` : "/projects"}>Open project controls</Link></Card><Card className="card-pad stack"><Badge>Dataset storage</Badge><h3 className="plain-heading">Review local dataset state</h3><p className="body-copy">Data Lab reports each dataset independently. Downloaded cache removal preserves tracked prepared reference derivatives; private imports remain under the local data directory until their project data is removed.</p><Link className="button button-secondary" href="/data">Open dataset controls</Link></Card></div></section>
    <section className="section"><SectionHeading eyebrow="Safe setup" title="One manual secret, no fabricated pricing"/><div className="grid-2"><Card className="card-pad stack"><Badge tone="accent">Only manual action</Badge><h3 className="plain-heading">Add your API key locally</h3><p className="body-copy">Open <code>.env</code> in the EvoLens repository and set <code>OPENAI_API_KEY</code>. Restart the local launcher, return here, and run the connection test. The key is ignored by Git and read only by the API process.</p><pre className="code-block">OPENAI_API_KEY=your_real_key_here{"\n"}OPENAI_MODEL=gpt-5.6-sol</pre></Card><Card className="card-pad stack"><Badge>Current budget</Badge><div className="grid-2"><div className="metric"><span>Project calls</span><strong>{status ? `${status.budget.calls_used}/${status.budget.maximum_calls}` : "—"}</strong></div><div className="metric"><span>Calls remaining</span><strong>{status?.budget.calls_remaining ?? "—"}</strong></div><div className="metric"><span>Input guard</span><strong>{status?.budget.maximum_input_tokens.toLocaleString() ?? "—"}</strong></div><div className="metric"><span>Output guard</span><strong>{status?.budget.maximum_output_tokens.toLocaleString() ?? "—"}</strong></div></div><Notice>Follow-up calls require approval. Spend is shown only when you configure per-million-token rates; EvoLens does not invent prices.</Notice></Card></div></section>
  </LabShell>;
}
