"use client";

import { LabShell } from "@/components/lab-shell";
import { Button, Card, Notice } from "@/components/ui";

export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <LabShell>
      <header className="page-header">
        <div className="page-header-main">
          <div className="eyebrow">Recoverable application error</div>
          <h1>This page could not be restored</h1>
          <p>Your persisted project and measured artifacts have not been replaced.</p>
        </div>
      </header>
      <Card className="card-pad stack">
        <Notice tone="error">{error.message || "An unexpected interface error occurred."}</Notice>
        {error.digest && <p className="faint-copy">Diagnostic reference <code>{error.digest}</code></p>}
        <div className="card-footer-inline"><Button onClick={reset}>Try this page again</Button></div>
      </Card>
    </LabShell>
  );
}
