"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { RequireRole } from "@/components/Guard";
import { TalukaMap } from "@/components/supervisor/TalukaMap";
import { useCountUp, usePoll } from "@/lib/hooks";
import { fmtTime, pct, title } from "@/lib/format";
import type { Alert, Bottleneck, GeoRow, Grievance, Summary } from "@/lib/types";
import { Badge, Bar, Button, ErrorNote, StatCard, Tile, riskTone } from "@/components/ui";
import { Alert as AlertIcon, Bolt, Check, Clock, Layers, List, Shield, Sparkle, Users } from "@/components/icons";
import { Donut, LineChart } from "@/components/supervisor/Charts";
import Link from "next/link";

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

function Count({ value }: { value: number }) {
  return <>{useCountUp(value)}</>;
}

const DAY = 86_400_000;
const WEEKDAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/** Received and closed cases per day for the last seven days, from the loaded cases. */
function weekSeries(cases: Grievance[]) {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  const days = Array.from({ length: 7 }, (_, i) => new Date(start.getTime() - (6 - i) * DAY));
  const key = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
  const received = new Map<string, number>();
  const closed = new Map<string, number>();
  for (const g of cases) {
    const c = key(new Date(g.created_at));
    received.set(c, (received.get(c) ?? 0) + 1);
    if (g.status === "CLOSED") {
      const u = key(new Date(g.updated_at));
      closed.set(u, (closed.get(u) ?? 0) + 1);
    }
  }
  return {
    labels: days.map((d) => WEEKDAY[d.getDay()]),
    received: days.map((d) => received.get(key(d)) ?? 0),
    closed: days.map((d) => closed.get(key(d)) ?? 0),
  };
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
    const [summary, alerts, bottlenecks, risk, geo, cases] = await Promise.all([
      api<Summary>("/insights/summary"),
      api<Alert[]>("/alerts"),
      api<Bottleneck[]>("/insights/bottlenecks"),
      api<RiskRow[]>("/insights/sla-risk?limit=10"),
      api<GeoRow[]>("/insights/geo"),
      api<Grievance[]>("/grievances?limit=300&sort=newest"),
    ]);
    return { summary, alerts, bottlenecks, risk, geo, cases };
  }, []);
  const { data, error: loadError, reload } = usePoll(fetchAll, 20_000);
  const summary = data?.summary ?? null;
  const alerts = data?.alerts ?? [];
  const bottlenecks = data?.bottlenecks ?? [];
  const risk = data?.risk ?? [];
  const geo = data?.geo ?? [];
  const week = weekSeries(data?.cases ?? []);
  const byStatus = summary?.by_status ?? {};
  const sum = (...k: string[]) => k.reduce((a, x) => a + (byStatus[x] ?? 0), 0);
  const slices = [
    { label: "In progress", value: sum("SUBMITTED", "ROUTED", "IN_PROGRESS"), color: "#26348a" },
    { label: "Needs a person", value: sum("HUMAN_REVIEW"), color: "#e0a21b" },
    { label: "Awaiting citizen", value: sum("RESOLVED_PENDING_CONFIRMATION"), color: "#5a4a8a" },
    { label: "Reopened", value: sum("REOPENED"), color: "#b8391f" },
    { label: "Closed", value: sum("CLOSED", "REJECTED"), color: "#2f6b45" },
  ];
  const repeated = alerts.find((a) => a.kind === "RECURRENCE");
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
    <div className="mx-auto max-w-[1500px] px-6 pb-8 pt-8 sm:px-10 sm:pt-10">
      <div className="rise flex flex-wrap items-end justify-between gap-6">
        <div>
          <p className="label">District supervisor</p>
          <h1 className="display mt-1 text-[clamp(1.9rem,3.6vw,2.6rem)]">The district, today</h1>
          <p className="mt-2 max-w-[60ch] text-[14px] text-muted">
            Warnings arrive before a deadline is missed. Every estimate comes from past resolution times and is not a verified fact.
          </p>
        </div>
        <Button onClick={() => void scan()} disabled={busy}>
          <Clock size={17} /> {busy ? "Checking…" : "Run the deadline check now"}
        </Button>
      </div>
      <div className="mt-4 space-y-3">
        <ErrorNote message={error} />
        {scanMsg && (
          <p role="status" className="fade rounded-xl bg-moss-bg px-4 py-2.5 text-[13px] font-medium text-moss">
            {scanMsg}
          </p>
        )}
      </div>

      {!data && !loadError && (
        <p role="status" className="card mt-8 py-16 text-center text-[14px] text-muted">
          Loading the district…
        </p>
      )}

      {summary && (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6">
          <StatCard index={0} icon={<List />} tone="brand" label="Open cases" value={<Count value={summary.open} />} hint={`${summary.total} filed in total`} />
          <StatCard index={1} icon={<AlertIcon />} tone="danger" label="Likely to breach" value={<Count value={summary.at_risk} />} hint="estimate from past cases" />
          <StatCard index={2} icon={<Shield />} tone="warn" label="Sensitive, with people" value={<Count value={summary.sensitive_open} />} hint="never auto-closed" />
          <StatCard index={3} icon={<Bolt />} tone="info" label="Escalated" value={<Count value={summary.escalated_open} />} />
          <StatCard index={4} icon={<Check />} tone="ok" label="Auto-routed" value={<Count value={summary.auto_routed} />} hint={`${summary.human_review} kept for a person`} />
          <StatCard index={5} icon={<Layers />} tone="brand" label="Duplicate groups" value={<Count value={summary.duplicate_groups} />} hint="each report keeps its number" />
        </div>
      )}

      {data && (
        <>
      <div className="mt-6 grid gap-5 xl:grid-cols-[1.4fr_1fr]">
        <section className="card rise p-6" style={delay(300)}>
          <h2 className="text-[17px] font-bold">Complaint overview</h2>
          <p className="mt-0.5 text-[12px] text-muted">Received and closed per day over the last 7 days.</p>
          <div className="mt-4">
            <LineChart
              labels={week.labels}
              series={[
                { label: "Received", color: "#26348a", values: week.received },
                { label: "Closed", color: "#2f6b45", values: week.closed },
              ]}
            />
          </div>
        </section>
        <section className="card rise p-6" style={delay(400)}>
          <h2 className="text-[17px] font-bold">Cases by status</h2>
          <p className="mt-0.5 text-[12px] text-muted">Where every filed case stands now.</p>
          <div className="mt-5">
            <Donut slices={slices} centerLabel="cases" />
          </div>
        </section>
      </div>

      {geo.length > 0 && (
        <section className="card rise mt-6 p-6 sm:p-8" style={delay(450)}>
          <h2 className="text-[17px] font-bold">Where it is happening</h2>
          <p className="mt-1 text-[13px] text-muted">The 16 talukas of Nanded district. Darker means more.</p>
          <div className="mt-6">
            <TalukaMap rows={geo} />
          </div>
        </section>
      )}

      <div className="mt-6 grid gap-5 lg:grid-cols-2">
        <section className="card rise p-6" style={delay(500)}>
          <h2 className="text-[17px] font-bold">Needs attention <span className="num ml-1 rounded-full bg-verm-bg px-2 py-0.5 text-[12px] text-verm">{alerts.length}</span></h2>
          <ul className="mt-4">
            {alerts.length === 0 && <li className="py-8 text-[14px] text-muted">Nothing open. Alerts appear here before a deadline is missed.</li>}
            {alerts.map((a) => {
              const k = KIND[a.kind] ?? { label: title(a.kind), tone: "neutral" as const };
              return (
                <li key={a.id} className="grid grid-cols-[1fr_auto] gap-x-6 border-t border-line py-4">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-x-4">
                      <Badge tone={k.tone}>{k.label}</Badge>
                      <span className="text-[12px] text-muted">{a.level.toLowerCase()} · {fmtTime(a.created_at)}</span>
                    </div>
                    <p className="mt-1.5 text-[14px] leading-snug">{a.message}</p>
                    <p className="mt-1 text-[12px] text-muted">raised by {a.raised_by.replace("_", " ").toLowerCase()}</p>
                  </div>
                  <button onClick={() => void ack(a.id)} className="self-start rounded-lg px-3 py-1.5 text-[12px] font-semibold text-brand-600 hover:bg-brand-100">
                    Acknowledge
                  </button>
                </li>
              );
            })}
          </ul>
        </section>

        <section className="card rise p-6" style={delay(650)}>
          <h2 className="text-[17px] font-bold">Closest to missing a deadline</h2>
          <ul className="mt-4">
            {risk.length === 0 && <li className="py-8 text-[14px] text-muted">No open cases.</li>}
            {risk.map((r) => (
              <li key={r.ref_no} className="grid grid-cols-[9.5rem_1fr_3rem_auto] items-center gap-x-5 border-t border-line py-3.5">
                <span className="mono text-brand-600">{r.ref_no}</span>
                <Bar value={r.breach_risk ?? 0} tone={riskTone(r.breach_risk)} label={`${r.ref_no} breach risk`} />
                <span className="num text-right text-[12px]">{pct(r.breach_risk)}</span>
                <span className="w-16 text-right">{r.escalated && <Badge tone="warn">escalated</Badge>}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="card rise mt-6 p-6 sm:p-8" style={delay(800)}>
        <h2 className="text-[17px] font-bold">Where it is slowest</h2>
        <p className="mt-1 text-[13px] text-muted">Live backlog beside how each department has done against its deadlines before.</p>
        <div role="table" className="mt-5">
          <div role="row" className="grid grid-cols-[1.6fr_repeat(3,5rem)_8rem_1fr] gap-x-6 rounded-xl bg-brand-50/70 px-4 py-3">
            <span role="columnheader" className="label">Department</span>
            <span role="columnheader" className="label">Open</span>
            <span role="columnheader" className="label">At risk</span>
            <span role="columnheader" className="label">Late</span>
            <span role="columnheader" className="label">Past median</span>
            <span role="columnheader" className="label">Past deadline misses</span>
          </div>
          {tableRows.map((b) => (
            <div key={b.department_id} role="row" className="slow grid grid-cols-[1.6fr_repeat(3,5rem)_8rem_1fr] items-center gap-x-6 border-t border-line px-4 py-3.5 hover:bg-brand-50/50">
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

      <div className="mt-6 grid gap-5 md:grid-cols-3">
        <div className="card rise flex items-start gap-4 p-5" style={delay(900)}>
          <Tile tone="info"><Shield /></Tile>
          <div>
            <p className="text-[15px] font-bold">Policy guardrail active</p>
            <p className="mt-1 text-[13px] text-muted">Sensitive complaints are routed to human officers. {summary ? `${summary.sensitive_open} are with people now.` : ""}</p>
          </div>
        </div>
        <div className="card rise flex items-start gap-4 p-5" style={delay(980)}>
          <Tile tone="brand"><Sparkle /></Tile>
          <div>
            <p className="text-[15px] font-bold">AI insight</p>
            <p className="mt-1 text-[13px] text-muted">{repeated ? repeated.message : "No repeated issue is flagged right now."}</p>
          </div>
        </div>
        <Link href="/supervisor/cases" className="card rise slow flex items-start gap-4 !bg-moss-bg/60 p-5 hover:-translate-y-0.5" style={delay(1060)}>
          <Tile tone="ok"><Users /></Tile>
          <div>
            <p className="text-[15px] font-bold">Deadline risk</p>
            <p className="mt-1 text-[13px] text-muted">{summary ? `${summary.at_risk} open case(s) are likely to miss their deadline.` : ""} Open the queue.</p>
          </div>
        </Link>
      </div>
        </>
      )}
    </div>
  );
}
