"use client";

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

export default function SettingsPage() {
  const { mode, setMode, projectId, capabilities } = useCompleteLab();
  const [status, setStatus] = useState<GptStatus>();
  const [connection, setConnection] = useState<Connection>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  useEffect(() => {
    labJson<GptStatus>(`/lab/gpt/status${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`).then(setStatus).catch((caught: unknown) => setError(readableError(caught)));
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
        <div className="card-body lab-form"><div className="segmented"><button className={mode === "simple" ? "active" : ""} onClick={() => setMode("simple")}>Simple</button><button className={mode === "expert" ? "active" : ""} onClick={() => setMode("expert")}>Expert</button></div><Notice><strong>Simple</strong> emphasizes recommended paths and safe defaults. <strong>Expert</strong> exposes preprocessing, trial budgets, mapping details, and algorithm specifications.</Notice></div>
      </Card>
      <Card>
        <div className="card-header"><div><h3>GPT-5.6 Sol</h3><p>Responses API · structured outputs · explicit reasoning effort</p></div><Badge tone={status?.mode === "live_ready" ? "success" : "warning"}>{status?.mode === "live_ready" ? "Live ready" : "Offline sample"}</Badge></div>
        <div className="card-body stack"><div className="key-value"><span>Model</span><code>{status?.model ?? capabilities?.gpt.model ?? "gpt-5.6-sol"}</code></div><div className="key-value"><span>Server key detected</span><strong>{status?.api_key_present ? "Yes" : "No"}</strong></div><div className="key-value"><span>Key exposed to frontend</span><strong>{status?.api_key_exposed_to_frontend ? "Unexpected" : "Never"}</strong></div><Notice tone={status?.api_key_present ? "info" : "warning"}>{status?.label ?? "Checking GPT status."}</Notice><Button disabled={busy || !status?.api_key_present} icon="pulse" onClick={() => void testConnection()}>{busy ? <LoadingDots label="Testing one small call"/> : "Run connection test"}</Button>{connection && <div className="result-json"><span>Response ID</span><code>{connection.response_id}</code><span>Usage</span><code>{connection.usage.input_tokens} input · {connection.usage.output_tokens} output tokens</code><span>Cost</span><code>{connection.estimated_cost_usd === null ? connection.cost_note : `$${connection.estimated_cost_usd.toFixed(6)}`}</code></div>}</div>
      </Card>
    </div>
    <section className="section"><SectionHeading eyebrow="Safe setup" title="One manual secret, no fabricated pricing"/><div className="grid-2"><Card className="card-pad stack"><Badge tone="accent">Only manual action</Badge><h3 className="plain-heading">Add your API key locally</h3><p className="body-copy">Open <code>.env</code> in the EvoLens repository and set <code>OPENAI_API_KEY</code>. Restart the local launcher, return here, and run the connection test. The key is ignored by Git and read only by the API process.</p><pre className="code-block">OPENAI_API_KEY=your_real_key_here{"\n"}OPENAI_MODEL=gpt-5.6-sol</pre></Card><Card className="card-pad stack"><Badge>Current budget</Badge><div className="grid-2"><div className="metric"><span>Project calls</span><strong>{status ? `${status.budget.calls_used}/${status.budget.maximum_calls}` : "—"}</strong></div><div className="metric"><span>Calls remaining</span><strong>{status?.budget.calls_remaining ?? "—"}</strong></div><div className="metric"><span>Input guard</span><strong>{status?.budget.maximum_input_tokens.toLocaleString() ?? "—"}</strong></div><div className="metric"><span>Output guard</span><strong>{status?.budget.maximum_output_tokens.toLocaleString() ?? "—"}</strong></div></div><Notice>Follow-up calls require approval. Spend is shown only when you configure per-million-token rates; EvoLens does not invent prices.</Notice></Card></div></section>
  </LabShell>;
}
