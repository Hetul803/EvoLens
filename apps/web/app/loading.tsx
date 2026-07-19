import { LabShell } from "@/components/lab-shell";
import { Card, LoadingDots } from "@/components/ui";

export default function Loading() {
  return (
    <LabShell>
      <header className="page-header">
        <div className="page-header-main">
          <div className="eyebrow">Restoring project context</div>
          <h1>Loading laboratory evidence</h1>
          <p>EvoLens is reading persisted versions and scientific relationships.</p>
        </div>
      </header>
      <Card className="card-pad">
        <LoadingDots label="Loading measured artifacts" />
      </Card>
    </LabShell>
  );
}
