"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useLab } from "./lab-provider";
import { useCompleteLab } from "./complete-lab-provider";
import { ApertureMark, Icon, type IconName } from "./icons";
import { Badge } from "./ui";
import { PRODUCT, SCIENCE_NOTICE } from "@/lib/product";

const NAV: Array<{ href: string; label: string; icon: IconName; stage: string }> = [
  { href: "/", label: "Home", icon: "launch", stage: "01" },
  { href: "/projects", label: "Projects", icon: "database", stage: "02" },
  { href: "/data", label: "Data Lab", icon: "upload", stage: "03" },
  { href: "/design", label: "Design Lab", icon: "eye", stage: "04" },
  { href: "/models", label: "Model Lab", icon: "arena", stage: "05" },
  { href: "/verification", label: "Verification Lab", icon: "shield", stage: "06" },
  { href: "/inference", label: "Inference Lab", icon: "vision", stage: "07" },
  { href: "/scientist", label: "GPT-5.6 Scientist", icon: "scientist", stage: "08" },
  { href: "/export", label: "Export", icon: "export", stage: "09" },
  { href: "/settings", label: "Settings", icon: "settings", stage: "10" },
];

export function LabShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { apiStatus, source, phase, artifactLabel, runId } = useLab();
  const { currentProject, aggregate, mode } = useCompleteLab();
  const route = NAV.find((item) => item.href === pathname);
  return (
    <div className="lab-shell">
      <aside className="sidebar">
        <Link className="brand" href="/" aria-label={`${PRODUCT.name} home`}>
          <ApertureMark/><span><strong>{PRODUCT.name}</strong><small>Optical intelligence lab</small></span>
        </Link>
        <nav className="nav" aria-label="Laboratory workflow">
          {NAV.map((item) => {
            const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return <Link className={`nav-item ${active ? "active" : ""}`} href={item.href} key={item.href}>
              <span className="nav-stage">{item.stage}</span><Icon name={item.icon}/><span>{item.label}</span>
            </Link>;
          })}
        </nav>
        <div className="sidebar-run">
          <div className="sidebar-run-top"><span>{currentProject ? "Current project" : "Project context"}</span><Badge tone={phase === "running" ? "live" : currentProject ? "accent" : source === "precomputed" ? "success" : "neutral"}>{currentProject ? mode : phase === "running" ? "Live" : source === "precomputed" ? "Public reference" : "Not selected"}</Badge></div>
          <strong>{currentProject?.name ?? "No active project"}</strong><small>{currentProject ? `${aggregate?.current_stage.replaceAll("_", " ") ?? currentProject.status.replaceAll("_", " ")} · ${currentProject.task_type ?? "task not set"}` : "Create or open a project to connect evidence."}</small>
          {!currentProject && artifactLabel && <span className="artifact-label">{artifactLabel}</span>}
          <code>{currentProject?.id ?? runId}</code>
          {aggregate?.recommended_next_action && <Link className="sidebar-next-action" href={aggregate.recommended_next_action.href}>{aggregate.recommended_next_action.label} <Icon name="arrow" size={13}/></Link>}
        </div>
        <div className="sidebar-notice"><Icon name="shield"/><span>{SCIENCE_NOTICE}</span></div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="mobile-brand"><ApertureMark size={28}/><strong>{PRODUCT.name}</strong></div>
          <div className="crumb"><span>{currentProject?.name ?? PRODUCT.name}</span><Icon name="chevron" size={14}/><strong>{route?.label ?? "Laboratory"}</strong></div>
          <div className={`api-status api-${apiStatus}`}><i/>{apiStatus === "online" ? "Engine connected" : apiStatus === "checking" ? "Checking engine" : "Engine offline"}</div>
        </header>
        <main id="main-content" className="main-content">{children}</main>
        <nav className="mobile-nav" aria-label="Mobile laboratory workflow">
          <Link className={pathname.startsWith("/projects") ? "active" : ""} href={currentProject ? `/projects/${currentProject.id}` : "/projects"}><Icon name="database"/><span>Project</span></Link>
          {NAV.filter((item) => ["/data", "/design", "/models"].includes(item.href)).map((item) => <Link className={pathname === item.href ? "active" : ""} href={item.href} key={item.href}><Icon name={item.icon}/><span>{item.label.replace(" Lab", "")}</span></Link>)}
          <details className="mobile-more"><summary><Icon name="settings"/><span>More</span></summary><div>{NAV.filter((item) => ["/", "/verification", "/inference", "/scientist", "/export", "/settings"].includes(item.href)).map((item) => <Link className={pathname === item.href ? "active" : ""} href={item.href} key={item.href}><Icon name={item.icon}/><span>{item.label}</span></Link>)}</div></details>
        </nav>
      </div>
    </div>
  );
}
