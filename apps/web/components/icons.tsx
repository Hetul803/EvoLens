import type { SVGProps } from "react";

export type IconName =
  | "launch" | "arena" | "eye" | "vision" | "scientist" | "export" | "arrow"
  | "check" | "pulse" | "database" | "settings" | "shield" | "spark" | "download"
  | "warning" | "close" | "play" | "pause" | "upload" | "info" | "chevron";

const paths: Record<IconName, React.ReactNode> = {
  launch: <><path d="M5 19c2-4 5-6 9-7"/><path d="m12 5 7-2-2 7-5 5-3-3 3-7Z"/><path d="m8 16-3 1 2-3"/></>,
  arena: <><path d="M4 17 9 12l3 3 7-8"/><path d="M15 7h4v4"/><path d="M4 21h16"/></>,
  eye: <><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></>,
  vision: <><rect x="3" y="4" width="18" height="16" rx="2"/><path d="m3 15 5-5 4 4 3-3 6 6"/></>,
  scientist: <><path d="M9 3h6"/><path d="M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3"/><path d="M8 15h8"/></>,
  export: <><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/></>,
  arrow: <><path d="M5 12h14"/><path d="m14 7 5 5-5 5"/></>,
  check: <path d="m5 12 4 4L19 6"/>,
  pulse: <><path d="M3 12h4l2-6 4 12 2-6h6"/></>,
  database: <><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7"/></>,
  settings: <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H3v-4h.2a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1a1.7 1.7 0 0 0 1.9.3A1.7 1.7 0 0 0 10 3V3h4v.2a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z"/></>,
  shield: <><path d="M12 3 5 6v5c0 5 3 8 7 10 4-2 7-5 7-10V6l-7-3Z"/><path d="m9 12 2 2 4-4"/></>,
  spark: <><path d="m12 2 1.4 5.6L19 9l-5.6 1.4L12 16l-1.4-5.6L5 9l5.6-1.4L12 2Z"/><path d="m19 16 .6 2.4L22 19l-2.4.6L19 22l-.6-2.4L16 19l2.4-.6L19 16Z"/></>,
  download: <><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 21h16"/></>,
  warning: <><path d="m12 3 10 18H2L12 3Z"/><path d="M12 9v5"/><path d="M12 18h.01"/></>,
  close: <><path d="m6 6 12 12"/><path d="m18 6-12 12"/></>,
  play: <path d="m8 5 11 7-11 7V5Z"/>,
  pause: <><path d="M9 5v14"/><path d="M15 5v14"/></>,
  upload: <><path d="M12 21V9"/><path d="m7 14 5-5 5 5"/><path d="M5 3h14"/></>,
  info: <><circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7h.01"/></>,
  chevron: <path d="m9 18 6-6-6-6"/>,
};

export function Icon({ name, size = 18, ...props }: SVGProps<SVGSVGElement> & { name: IconName; size?: number }) {
  return (
    <svg aria-hidden="true" fill="none" height={size} viewBox="0 0 24 24" width={size}
      stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7" {...props}>
      {paths[name]}
    </svg>
  );
}

export function ApertureMark({ size = 34 }: { size?: number }) {
  return (
    <svg aria-hidden="true" className="aperture-mark" height={size} viewBox="0 0 40 40" width={size}>
      <defs><linearGradient id="lens-spectrum" x1="3" x2="36" y1="5" y2="34" gradientUnits="userSpaceOnUse"><stop stopColor="#6f91ff"/><stop offset=".48" stopColor="#4ce2b0"/><stop offset="1" stopColor="#ff8b5f"/></linearGradient></defs>
      <circle cx="20" cy="20" r="18" fill="#0e1118" stroke="url(#lens-spectrum)" strokeWidth="1.5"/>
      <path d="M20 7c4.8 0 8.2 2.1 10.6 5.2l-10.4 2.6L20 7Z" fill="#7394ff" opacity=".9"/>
      <path d="M31.7 14.2c2.1 4.3 1.9 8.3.2 11.8l-7.4-7.7 7.2-4.1Z" fill="#4ee0b0" opacity=".9"/>
      <path d="M29.9 28.4c-2.8 3.9-6.4 5.6-10.3 5.4l3-10.3 7.3 4.9Z" fill="#f6d15c" opacity=".9"/>
      <path d="M17.1 33.4c-4.7-.8-7.9-3.2-9.6-6.7l10.5-2.4-.9 9.1Z" fill="#ff9162" opacity=".9"/>
      <path d="M6.5 24.4c-1.4-4.6-.6-8.5 1.7-11.6l6.1 8.8-7.8 2.8Z" fill="#c779ff" opacity=".9"/>
      <path d="M9.7 10.5C13 7.1 16.8 6 20.6 6.8L16 16.5l-6.3-6Z" fill="#5fd9e9" opacity=".9"/>
      <circle cx="20" cy="20" r="5.4" fill="#080a0e" stroke="#d8e2ff" strokeOpacity=".55"/>
    </svg>
  );
}
