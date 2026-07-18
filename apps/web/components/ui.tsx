import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from "react";
import { Icon, type IconName } from "./icons";

export function Badge({ children, tone = "neutral", className = "" }: {
  children: ReactNode; tone?: "neutral" | "accent" | "success" | "warning" | "live"; className?: string;
}) {
  return <span className={`badge badge-${tone} ${className}`}>{children}</span>;
}

export function Button({ children, variant = "primary", icon, className = "", ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; icon?: IconName }) {
  return <button className={`button button-${variant} ${className}`} {...props}>{icon && <Icon name={icon}/>}<span>{children}</span></button>;
}

export function Card({ children, className = "", ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={`card ${className}`} {...props}>{children}</div>;
}

export function SectionHeading({ eyebrow, title, description, action }: {
  eyebrow?: string; title: string; description?: string; action?: ReactNode;
}) {
  return <div className="section-heading"><div><div className="eyebrow">{eyebrow}</div><h2>{title}</h2>{description && <p>{description}</p>}</div>{action}</div>;
}

export function EmptyState({ icon = "pulse", title, description, action }: {
  icon?: IconName; title: string; description: string; action?: ReactNode;
}) {
  return <div className="empty-state"><span className="empty-icon"><Icon name={icon} size={22}/></span><h3>{title}</h3><p>{description}</p>{action}</div>;
}

export function Metric({ label, value, detail, accent = false }: {
  label: string; value: string; detail?: string; accent?: boolean;
}) {
  return <div className={`metric ${accent ? "metric-accent" : ""}`}><span>{label}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</div>;
}

export function Notice({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "warning" | "error" }) {
  return <div className={`notice notice-${tone}`} role={tone === "error" ? "alert" : undefined}><Icon name={tone === "warning" || tone === "error" ? "warning" : "info"}/><div>{children}</div></div>;
}

export function LoadingDots({ label }: { label: string }) {
  return <span className="loading-label"><span className="loading-dots" aria-hidden="true"><i/><i/><i/></span>{label}</span>;
}
