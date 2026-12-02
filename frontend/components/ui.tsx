import type { ReactNode } from "react";

type Tone = "neutral" | "brand" | "warn" | "danger" | "ok" | "info";

// Tinted pills: a soft background with a darker word, as in the reference dashboards.
const PILL: Record<Tone, string> = {
  neutral: "bg-[#eef1f8] text-muted",
  brand: "bg-brand-50 text-brand-600",
  warn: "bg-ochre-bg text-ochre",
  danger: "bg-verm-bg text-verm",
  ok: "bg-moss-bg text-moss",
  info: "bg-steel-bg text-steel",
};

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] font-semibold leading-4 ${PILL[tone]}`}>
      {children}
    </span>
  );
}

export function priorityTone(p: string): Tone {
  return p === "CRITICAL" ? "danger" : p === "HIGH" ? "warn" : p === "MEDIUM" ? "info" : "neutral";
}

export function statusTone(s: string): Tone {
  if (s === "CLOSED") return "ok";
  if (s === "REJECTED") return "neutral";
  if (s === "HUMAN_REVIEW" || s === "REOPENED") return "warn";
  if (s === "RESOLVED_PENDING_CONFIRMATION") return "info";
  return "brand";
}

/** A panel: white, generously rounded, with a soft blue shadow. */
export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`card ${className}`}>{children}</section>;
}

export function Button({
  children,
  variant = "primary",
  className = "",
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const styles = {
    primary:
      "bg-brand-600 text-white shadow-[0_10px_22px_-10px_rgba(36,71,201,0.8)] hover:bg-brand-700 disabled:bg-line-strong disabled:shadow-none",
    secondary:
      "border border-line-strong bg-white text-ink hover:border-brand-500 hover:text-brand-600 disabled:border-line disabled:text-line-strong",
    danger: "border border-verm/60 bg-white text-verm hover:bg-verm hover:text-white disabled:border-line disabled:text-line-strong",
    ghost: "text-brand-600 hover:bg-brand-50 disabled:text-line-strong",
  }[variant];
  return (
    <button
      {...rest}
      className={`slow inline-flex items-center justify-center gap-2 rounded-xl px-5 py-2.5 text-[14px] font-semibold disabled:cursor-not-allowed ${styles} ${className}`}
    >
      {children}
    </button>
  );
}

/** A rounded meter. The fill grows in slowly. */
export function Bar({ value, tone = "brand", label }: { value: number; tone?: "brand" | "warn" | "danger"; label: string }) {
  const color = { brand: "bg-brand-500", warn: "bg-ochre", danger: "bg-verm" }[tone];
  const pct = Math.min(100, Math.max(0, value * 100));
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(pct)}
      className="h-2 w-full overflow-hidden rounded-full bg-[#e8edf8]"
    >
      <div className="h-full" style={{ width: `${pct}%` }}>
        <div className={`grow h-full w-full rounded-full ${color}`} />
      </div>
    </div>
  );
}

export function riskTone(r: number | null): "brand" | "warn" | "danger" {
  return r == null ? "brand" : r >= 0.7 ? "danger" : r >= 0.4 ? "warn" : "brand";
}

export function AiLabel() {
  return (
    <span
      title="Produced by AI. Not verified. A person makes the final decision."
      className="inline-flex items-center gap-1 rounded-full bg-steel-bg px-2.5 py-1 text-[11px] font-semibold text-steel"
    >
      AI draft, not verified
    </span>
  );
}

export function ErrorNote({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="fade rounded-xl border border-verm/25 bg-verm-bg px-4 py-2.5 text-[13px] font-medium text-verm">
      {message}
    </p>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return <p className="label">{children}</p>;
}

const TILE: Record<string, string> = {
  brand: "bg-brand-100 text-brand-600",
  ok: "bg-moss-bg text-moss",
  warn: "bg-ochre-bg text-ochre",
  danger: "bg-verm-bg text-verm",
  info: "bg-steel-bg text-steel",
};

/** A rounded icon tile, the visual anchor of a stat card or a feature card. */
export function Tile({ tone = "brand", children }: { tone?: keyof typeof TILE; children: ReactNode }) {
  return <span className={`tile ${TILE[tone]}`}>{children}</span>;
}

/** A stat card: icon tile, a label, a big figure and a hint. */
export function StatCard({
  icon,
  tone = "brand",
  label,
  value,
  hint,
  index = 0,
}: {
  icon: ReactNode;
  tone?: keyof typeof TILE;
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  index?: number;
}) {
  return (
    <div className="card rise flex items-center gap-4 p-5" style={{ "--d": `${index * 90}ms` } as React.CSSProperties}>
      <Tile tone={tone}>{icon}</Tile>
      <div className="min-w-0">
        <p className="label">{label}</p>
        <p className="figure mt-1 text-[30px]">{value}</p>
        {hint && <p className="mt-1 text-[12px] text-muted">{hint}</p>}
      </div>
    </div>
  );
}

export const inputCls = "field text-[15px]";
