"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useLab } from "./lab-provider";
import { ApertureMark, Icon, type IconName } from "./icons";
import { Badge } from "./ui";
import { PRODUCT, SCIENCE_NOTICE } from "@/lib/product";

const NAV: Array<{ href: string; label: string; icon: IconName; stage: string }> = [
  { href: "/", label: "Launch laboratory", icon: "launch", stage: "01" },
  { href: "/arena", label: "Evolution arena", icon: "arena", stage: "02" },
  { href: "/candidate", label: "Candidate eye", icon: "eye", stage: "03" },
  { href: "/vision", label: "See through this eye", icon: "vision", stage: "04" },
  { href: "/scientist", label: "GPT-5.6 scientist", icon: "scientist", stage: "05" },
  { href: "/export", label: "Export", icon: "export", stage: "06" },
];

export function LabShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { apiStatus, selectedStory, source, phase, artifactLabel, runId } = useLab();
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
          <div className="sidebar-run-top"><span>Current story</span><Badge tone={phase === "running" ? "live" : source === "precomputed" ? "success" : "neutral"}>{phase === "running" ? "Live" : source === "precomputed" ? "Public artifact" : "Not prepared"}</Badge></div>
          <strong>{selectedStory.eyeName}</strong><small>{selectedStory.datasetName} · {selectedStory.taskLabel}</small>
          {artifactLabel && <span className="artifact-label">{artifactLabel}</span>}
          {runId && <code>{runId}</code>}
        </div>
        <div className="sidebar-notice"><Icon name="shield"/><span>{SCIENCE_NOTICE}</span></div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="mobile-brand"><ApertureMark size={28}/><strong>{PRODUCT.name}</strong></div>
          <div className="crumb"><span>{selectedStory.eyeName}</span><Icon name="chevron" size={14}/><strong>{NAV.find((item) => item.href === pathname)?.label ?? "Laboratory"}</strong></div>
          <div className={`api-status api-${apiStatus}`}><i/>{apiStatus === "online" ? "Engine connected" : apiStatus === "checking" ? "Checking engine" : "Engine offline"}</div>
        </header>
        <main id="main-content" className="main-content">{children}</main>
        <nav className="mobile-nav" aria-label="Mobile laboratory workflow">{NAV.map((item) => <Link aria-label={item.label} className={pathname === item.href ? "active" : ""} href={item.href} key={item.href}><Icon name={item.icon}/><span>{item.stage}</span></Link>)}</nav>
      </div>
    </div>
  );
}
