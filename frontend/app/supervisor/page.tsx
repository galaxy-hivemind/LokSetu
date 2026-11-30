"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { RequireRole } from "@/components/Guard";
import { TalukaMap } from "@/components/supervisor/TalukaMap";
import { useCountUp, usePoll } from "@/lib/hooks";
import { fmtTime, pct, title } from "@/lib/format";
import type { Alert, Bottleneck, GeoRow, Summary } from "@/lib/types";
import { Badge, Bar, Button, ErrorNote, riskTone } from "@/components/ui";

interface RiskRow {
  ref_no: string;
  department_id: string;
  priority: string;
  priority_score: number | null;
  breach_risk: number | null;
  sla_due_at: string;
  escalated: boolean;
}

const KIND: Record<string, { label: string; tone: "warn" | "danger" | "info" | "neutral" }> = {
  SLA_RISK: { label: "Likely to breach", tone: "warn" },
  SLA_BREACHED: { label: "Breached", tone: "danger" },
  DISPUTE: { label: "Citizen dispute", tone: "info" },
  ESCALATION: { label: "Escalation", tone: "warn" },
  RECURRENCE: { label: "Repeated issue", tone: "info" },
};

const delay = (ms: number) => ({ "--d": `${ms}ms` }) as React.CSSProperties;

function Kpi({ label, value, hint, tone, index }: { label: string; value: number; hint?: string; tone?: "danger" | "warn"; index: number }) {
  const shown = useCountUp(value);
  return (
    <div className="rise border-l border-line-strong pl-5 first:border-l-0 first:pl-0" style={delay(200 + index * 140)}>
      <p className="label">{label}</p>
      <p className={`figure mt-3 text-[clamp(2.8rem,5vw,4.2rem)] ${tone === "danger" ? "text-verm" : tone === "warn" ? "text-ochre" : ""}`}>{shown}</p>
      {hint && <p className="mt-2 text-[12px] text-muted">{hint}</p>}
    </div>
  );
}

export default function SupervisorPage() {
  return (
    <RequireRole roles={["supervisor", "admin"]}>
      <SupervisorDashboard />
    </RequireRole>
  );
}

function SupervisorDashboard() {
  const [scanMsg, setScanMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const fetchAll = useCallback(async () => {
    const [summary, alerts, bottlenecks, risk, geo] = await Promise.all([
      api<Summary>("/insights/summary"),
      api<Alert[]>("/alerts"),
      api<Bottleneck[]>("/insights/bottlenecks"),
      api<RiskRow[]>("/insights/sla-risk?limit=10"),
      api<GeoRow[]>("/insights/geo"),
    ]);
    return { summary, alerts, bottlenecks, risk, geo };
  }, []);
  const { data, error: loadError, reload } = usePoll(fetchAll, 20_000);
  const summary = data?.summary ?? null;
  const alerts = data?.alerts ?? [];
  const bottlenecks = data?.bottlenecks ?? [];
  const risk = data?.risk ?? [];
  const geo = data?.geo ?? [];
  const error = actionError ?? loadError;

  async function scan() {
    setBusy(true);
    try {
      const r = await api<{ evaluated: number; sla_alerts: number; recurrence_alerts: number }>("/alerts/scan", { method: "POST" });
      setScanMsg(`Checked ${r.evaluated} open case(s): ${r.sla_alerts} new deadline alert(s), ${r.recurrence_alerts} repeated-issue alert(s).`);
      reload();
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function ack(id: number) {
    try {
      await api(`/alerts/${id}/ack`, { method: "POST" });
      reload();
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  const busiest = bottlenecks.filter((b) => b.open_cases > 0 || b.at_risk > 0).slice(0, 8);
  const tableRows = busiest.length ? busiest : bottlenecks.slice(0, 8);

  return (
    <div className="mx-auto max-w-[1400px] px-6 pb-8 pt-12 sm:px-10">
      <div className="rise flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="label">District supervisor</p>
          <h1 className="display mt-3 text-[clamp(2.6rem,5vw,4rem)]">The district, today</h1>
          <p className="mt-3 max-w-[56ch] text-[14px] text-muted">
            Warnings arrive before a deadline is missed. Every estimate comes from past resolution times and is not a verified fact.
          </p>
        </div>
        <Button onClick={() => void scan()} disabled={busy}>
          {busy ? "Checking…" : "Run the deadline check now"}
        </Button>
      </div>
      <div className="mt-4 space-y-3">
        <ErrorNote message={error} />
        {scanMsg && (
          <p role="status" className="fade border-l-2 border-moss pl-3 text-[13px] text-moss">
            {scanMsg}
          </p>
        )}
      </div>

      {summary && (
        <div className="mt-12 grid gap-x-6 gap-y-10 border-t border-line-strong pt-8 sm:grid-cols-3 lg:grid-cols-6">
          <Kpi index={0} label="Open cases" value={summary.open} hint={`${summary.total} filed in total`} />
          <Kpi index={1} label="Likely to breach" value={summary.at_risk} tone={summary.at_risk ? "warn" : undefined} />
          <Kpi index={2} label="Sensitive, with people" value={summary.sensitive_open} hint="never auto-closed" />
          <Kpi index={3} label="Escalated" value={summary.escalated_open} tone={summary.escalated_open ? "warn" : undefined} />
          <Kpi index={4} label="Auto-routed" value={summary.auto_routed} hint={`${summary.human_review} kept for a person`} />
          <Kpi index={5} label="Duplicate groups" value={summary.duplicate_groups} hint="each report keeps its number" />
        </div>
      )}

      {geo.length > 0 && (
        <section className="rise mt-20" style={delay(450)}>
          <h2 className="display text-[28px]">Where it is happening</h2>
          <p className="mt-1 text-[13px] text-muted">The 16 talukas of Nanded district. Darker means more.</p>
          <div className="mt-6">
            <TalukaMap rows={geo} />
          </div>
        </section>
      )}

      <div className="mt-20 grid gap-x-16 gap-y-14 lg:grid-cols-2">
        <section className="rise" style={delay(500)}>
          <h2 className="display text-[28px]">Needs attention <span className="num text-muted text-[18px]">{alerts.length}</span></h2>
          <ul className="mt-5 border-t border-line-strong">
            {alerts.length === 0 && <li className="border-b border-line py-8 text-[14px] text-muted">Nothing open. Alerts appear here before a deadline is missed.</li>}
            {alerts.map((a) => {
              const k = KIND[a.kind] ?? { label: title(a.kind), tone: "neutral" as const };
              return (
                <li key={a.id} className="grid grid-cols-[1fr_auto] gap-x-6 border-b border-line py-4">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-x-4">
                      <Badge tone={k.tone}>{k.label}</Badge>
                      <span className="text-[12px] text-muted">{a.level.toLowerCase()} · {fmtTime(a.created_at)}</span>
                    </div>
                    <p className="mt-1.5 text-[14px] leading-snug">{a.message}</p>
                    <p className="mt-1 text-[12px] text-muted">raised by {a.raised_by.replace("_", " ").toLowerCase()}</p>
                  </div>
                  <button onClick={() => void ack(a.id)} className="u-link self-start pb-0.5 text-[12px] text-brand-600">
                    Acknowledge
                  </button>
                </li>
              );
            })}
          </ul>
        </section>

        <section className="rise" style={delay(650)}>
          <h2 className="display text-[28px]">Closest to missing a deadline</h2>
          <ul className="mt-5 border-t border-line-strong">
            {risk.length === 0 && <li className="border-b border-line py-8 text-[14px] text-muted">No open cases.</li>}
            {risk.map((r) => (
              <li key={r.ref_no} className="grid grid-cols-[9.5rem_1fr_3rem_auto] items-center gap-x-5 border-b border-line py-3.5">
                <span className="mono text-brand-600">{r.ref_no}</span>
                <Bar value={r.breach_risk ?? 0} tone={riskTone(r.breach_risk)} label={`${r.ref_no} breach risk`} />
                <span className="num text-right text-[12px]">{pct(r.breach_risk)}</span>
                <span className="w-16 text-right">{r.escalated && <Badge tone="warn">escalated</Badge>}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="rise mt-20" style={delay(800)}>
        <h2 className="display text-[28px]">Where it is slowest</h2>
        <p className="mt-1 text-[13px] text-muted">Live backlog beside how each department has done against its deadlines before.</p>
        <div role="table" className="mt-5">
          <div role="row" className="grid grid-cols-[1.6fr_repeat(3,5rem)_8rem_1fr] gap-x-6 border-b border-line-strong pb-3">
            <span role="columnheader" className="label">Department</span>
            <span role="columnheader" className="label">Open</span>
            <span role="columnheader" className="label">At risk</span>
            <span role="columnheader" className="label">Late</span>
            <span role="columnheader" className="label">Past median</span>
            <span role="columnheader" className="label">Past deadline misses</span>
          </div>
          {tableRows.map((b) => (
            <div key={b.department_id} role="row" className="slow grid grid-cols-[1.6fr_repeat(3,5rem)_8rem_1fr] items-center gap-x-6 border-b border-line py-3.5 hover:bg-paper">
              <span role="cell" className="text-[14px]">{b.department}</span>
              <span role="cell" className="num text-[14px]">{b.open_cases}</span>
              <span role="cell" className="num text-[14px]">{b.at_risk}</span>
              <span role="cell" className="num text-[14px]">{b.breached}</span>
              <span role="cell" className="num text-[14px]">{b.historical_median_days != null ? `${b.historical_median_days} days` : "n/a"}</span>
              <span role="cell" className="flex items-center gap-4">
                <span className="w-32">
                  <Bar value={b.historical_sla_breach_rate ?? 0} tone={riskTone(b.historical_sla_breach_rate)} label={`${b.department} past deadline misses`} />
                </span>
                <span className="num text-[12px] text-muted">{pct(b.historical_sla_breach_rate)}</span>
              </span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
