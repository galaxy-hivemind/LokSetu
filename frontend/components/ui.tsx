import type { ReactNode } from "react";

type Tone = "neutral" | "brand" | "warn" | "danger" | "ok" | "info";

// A quiet dot and a word, not a filled pill.
const DOT: Record<Tone, string> = {
  neutral: "bg-line-strong",
  brand: "bg-brand-600",
  warn: "bg-ochre",
  danger: "bg-verm",
  ok: "bg-moss",
  info: "bg-steel",
};
const TEXT: Record<Tone, string> = {
  neutral: "text-muted",
  brand: "text-brand-700",
  warn: "text-ochre",
  danger: "text-verm",
  ok: "text-moss",
  info: "text-steel",
};

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1.5 text-[12px] leading-5 ${TEXT[tone]}`}>
      <i aria-hidden className={`inline-block h-1.5 w-1.5 shrink-0 rounded-full ${DOT[tone]}`} />
      <span>{children}</span>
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

/** A panel is a hairline rectangle on paper. No shadow, almost no rounding. */
export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`border border-line bg-paper ${className}`}>{children}</section>;
}

export function Button({
  children,
  variant = "primary",
  className = "",
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const styles = {
    primary: "bg-brand-600 text-paper hover:bg-brand-900 disabled:bg-line-strong disabled:text-paper",
    secondary:
      "border border-line-strong text-ink hover:border-ink hover:bg-paper disabled:border-line disabled:text-line-strong",
    danger: "border border-verm text-verm hover:bg-verm hover:text-paper disabled:border-line disabled:text-line-strong",
    ghost: "text-brand-600 hover:text-brand-900 disabled:text-line-strong",
  }[variant];
  return (
    <button
      {...rest}
      className={`slow inline-flex items-center justify-center gap-2 rounded-[2px] px-4 py-2.5 text-[13px] font-medium tracking-[0.01em] disabled:cursor-not-allowed ${styles} ${className}`}
    >
      {children}
    </button>
  );
}

/** A hairline meter. The fill draws in slowly. */
export function Bar({ value, tone = "brand", label }: { value: number; tone?: "brand" | "warn" | "danger"; label: string }) {
  const color = { brand: "bg-brand-600", warn: "bg-ochre", danger: "bg-verm" }[tone];
  const pct = Math.min(100, Math.max(0, value * 100));
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(pct)}
      className="relative h-px w-full bg-line"
    >
      <div className="absolute inset-y-[-1px] left-0" style={{ width: `${pct}%` }}>
        <div className={`grow h-[3px] w-full ${color}`} />
      </div>
    </div>
  );
}

export function riskTone(r: number | null): "brand" | "warn" | "danger" {
  return r == null ? "brand" : r >= 0.7 ? "danger" : r >= 0.4 ? "warn" : "brand";
}

export function AiLabel() {
  return (
    <span title="Produced by AI. Not verified. A person makes the final decision." className="text-[12px] italic text-steel">
      AI draft, not verified
    </span>
  );
}

export function ErrorNote({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="fade border-l-2 border-verm bg-verm-bg/60 px-3 py-2 text-[13px] text-verm">
      {message}
    </p>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return <p className="label">{children}</p>;
}

export const inputCls = "field text-[15px]";
