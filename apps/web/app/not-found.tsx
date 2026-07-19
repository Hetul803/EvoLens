import Link from "next/link";
import { LabShell } from "@/components/lab-shell";
import { Card } from "@/components/ui";

export default function NotFound() {
  return (
    <LabShell>
      <header className="page-header">
        <div className="page-header-main">
          <div className="eyebrow">Route not found</div>
          <h1>This laboratory page does not exist</h1>
          <p>The URL may refer to an older project view. Your stored evidence is unchanged.</p>
        </div>
      </header>
      <Card className="card-pad"><div className="card-footer-inline"><Link className="button button-primary" href="/projects">Open projects</Link><Link className="button button-secondary" href="/">Return home</Link></div></Card>
    </LabShell>
  );
}
