"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useCompleteLab } from "./complete-lab-provider";
import { ApertureMark, Icon, type IconName } from "./icons";
import { Badge } from "./ui";
import { DEFAULT_REFERENCE_PATH, HOSTED_REFERENCE } from "@/lib/deployment";
import { PRODUCT, SCIENCE_NOTICE } from "@/lib/product";

const LOCAL_NAV: Array<{ href: string; label: string; icon: IconName; stage: string }> = [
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

const HOSTED_NAV: Array<{ href: string; label: string; icon: IconName; stage: string }> = [
  { href: "/", label: "Home", icon: "launch", stage: "01" },
  { href: DEFAULT_REFERENCE_PATH, label: "Reference", icon: "database", stage: "02" },
  { href: `${DEFAULT_REFERENCE_PATH}#design`, label: "Design evidence", icon: "eye", stage: "03" },
  { href: `${DEFAULT_REFERENCE_PATH}#models`, label: "Model evidence", icon: "arena", stage: "04" },
  { href: `${DEFAULT_REFERENCE_PATH}#verification`, label: "Verification", icon: "shield", stage: "05" },
  { href: `${DEFAULT_REFERENCE_PATH}#visual-evidence`, label: "Visual evidence", icon: "vision", stage: "06" },
  { href: `${DEFAULT_REFERENCE_PATH}#scientist`, label: "GPT-5.6 Scientist", icon: "scientist", stage: "07" },
  { href: `${DEFAULT_REFERENCE_PATH}#export`, label: "Reference export", icon: "export", stage: "08" },
];

export function LabShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { currentProject, aggregate, mode, loading, error, capabilities } = useCompleteLab();
  const apiStatus = loading ? "checking" : error || !capabilities ? "offline" : "online";
  const navigation = HOSTED_REFERENCE ? HOSTED_NAV : LOCAL_NAV;
  const route = navigation.find((item) => item.href.split("#", 1)[0] === pathname);
  return (
    <div className="lab-shell">
      <aside className="sidebar">
        <Link className="brand" href="/" aria-label={`${PRODUCT.name} home`}>
          <ApertureMark/><span><strong>{PRODUCT.name}</strong><small>Optical intelligence lab</small></span>
        </Link>
        <nav className="nav" aria-label="Laboratory workflow">
          {navigation.map((item) => {
            const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return <Link className={`nav-item ${active ? "active" : ""}`} href={item.href} key={item.href}>
              <span className="nav-stage">{item.stage}</span><Icon name={item.icon}/><span>{item.label}</span>
            </Link>;
          })}
        </nav>
        <div className="sidebar-run">
          <div className="sidebar-run-top"><span>{HOSTED_REFERENCE ? "Public evidence" : currentProject ? "Current project" : "Project context"}</span><Badge tone={HOSTED_REFERENCE ? "success" : currentProject ? "accent" : "neutral"}>{HOSTED_REFERENCE ? "Read-only" : currentProject ? mode : "Not selected"}</Badge></div>
          <strong>{HOSTED_REFERENCE ? "HYPSO public reference" : currentProject?.name ?? "No active project"}</strong><small>{HOSTED_REFERENCE ? "Immutable measured artifact · classification" : currentProject ? `${aggregate?.current_stage.replaceAll("_", " ") ?? currentProject.status.replaceAll("_", " ")} · ${currentProject.task_type ?? "task not set"}` : "Create or open a project to connect evidence."}</small>
          <code>{HOSTED_REFERENCE ? "hosted_reference" : currentProject?.id}</code>
          {aggregate?.recommended_next_action && <Link className="sidebar-next-action" href={aggregate.recommended_next_action.href}>{aggregate.recommended_next_action.label} <Icon name="arrow" size={13}/></Link>}
        </div>
        <div className="sidebar-notice"><Icon name="shield"/><span>{SCIENCE_NOTICE}</span></div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="mobile-brand"><ApertureMark size={28}/><strong>{PRODUCT.name}</strong></div>
          <div className="crumb"><span>{HOSTED_REFERENCE ? "Public reference" : currentProject?.name ?? PRODUCT.name}</span><Icon name="chevron" size={14}/><strong>{route?.label ?? "Laboratory"}</strong></div>
          <div className={`api-status api-${apiStatus}`}><i/>{apiStatus === "online" ? "Engine connected" : apiStatus === "checking" ? "Checking engine" : "Engine offline"}</div>
        </header>
        <main id="main-content" className="main-content">{children}</main>
        {HOSTED_REFERENCE ? <nav className="mobile-nav" aria-label="Mobile reference workflow">
          {HOSTED_NAV.filter((item) => ["/", DEFAULT_REFERENCE_PATH, `${DEFAULT_REFERENCE_PATH}#verification`, `${DEFAULT_REFERENCE_PATH}#scientist`].includes(item.href)).map((item) => <Link className={pathname === item.href ? "active" : ""} href={item.href} key={item.href}><Icon name={item.icon}/><span>{item.label.replace(" evidence", "")}</span></Link>)}
        </nav> : <nav className="mobile-nav" aria-label="Mobile laboratory workflow">
          <Link className={pathname.startsWith("/projects") ? "active" : ""} href={currentProject ? `/projects/${currentProject.id}` : "/projects"}><Icon name="database"/><span>Project</span></Link>
          {LOCAL_NAV.filter((item) => ["/data", "/design", "/models"].includes(item.href)).map((item) => <Link className={pathname === item.href ? "active" : ""} href={item.href} key={item.href}><Icon name={item.icon}/><span>{item.label.replace(" Lab", "")}</span></Link>)}
          <details className="mobile-more"><summary><Icon name="settings"/><span>More</span></summary><div>{LOCAL_NAV.filter((item) => ["/", "/verification", "/inference", "/scientist", "/export", "/settings"].includes(item.href)).map((item) => <Link className={pathname === item.href ? "active" : ""} href={item.href} key={item.href}><Icon name={item.icon}/><span>{item.label}</span></Link>)}</div></details>
        </nav>}
      </div>
    </div>
  );
}
