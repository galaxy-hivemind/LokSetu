"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { pct, title } from "@/lib/format";
import type { GeoRow, Grievance } from "@/lib/types";
import { Badge, priorityTone, statusTone } from "@/components/ui";

interface Feature {
  properties: { name: string; label: [number, number] };
  geometry: { coordinates: number[][][][] };
}
interface Collection {
  attribution: string;
  features: Feature[];
}

type Metric = "open" | "risk" | "sensitive";

const METRICS: { id: Metric; label: string; blurb: string }[] = [
  { id: "open", label: "Open cases", blurb: "How many complaints are open in each taluka." },
  { id: "risk", label: "Deadline risk", blurb: "Average estimated chance that open cases miss their deadline. A statistical estimate, not a fact." },
  { id: "sensitive", label: "Sensitive", blurb: "Open sensitive cases, which only a person may close." },
];

const BASE = [241, 233, 216]; // record paper
const TARGET: Record<Metric, number[]> = { open: [38, 52, 138], risk: [196, 132, 16], sensitive: [184, 57, 31] };

function mix(metric: Metric, t: number): { fill: string; dark: boolean } {
  const to = TARGET[metric];
  const c = BASE.map((b, i) => Math.round(b + (to[i] - b) * t));
  const lum = (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255;
  return { fill: `rgb(${c[0]} ${c[1]} ${c[2]})`, dark: lum < 0.55 };
}

function value(r: GeoRow, m: Metric): number {
  return m === "open" ? r.open_cases : m === "risk" ? (r.open_cases ? (r.avg_breach_risk ?? 0) : 0) : r.sensitive_open;
}

const OPEN = ["SUBMITTED", "ROUTED", "HUMAN_REVIEW", "IN_PROGRESS", "REOPENED"];
const W = 560;
const PAD = 10;

export function TalukaMap({ rows }: { rows: GeoRow[] }) {
  const [geo, setGeo] = useState<Collection | null>(null);
  const [failed, setFailed] = useState(false);
  const [metric, setMetric] = useState<Metric>("open");
  const [selected, setSelected] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [cases, setCases] = useState<{ taluka: string; rows: Grievance[] } | null>(null);

  useEffect(() => {
    fetch("/data/nanded-talukas.geojson")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error("missing"))))
      .then((d: Collection) => setGeo(d))
      .catch(() => setFailed(true));
  }, []);

  useEffect(() => {
    if (!selected) return;
    api<Grievance[]>(`/grievances?q=${encodeURIComponent(selected)}&sort=priority&limit=100`)
      .then((all) => setCases({ taluka: selected, rows: all.filter((g) => g.taluka === selected && OPEN.includes(g.status)) }))
      .catch(() => setCases({ taluka: selected, rows: [] }));
  }, [selected]);

  const byName = useMemo(() => Object.fromEntries(rows.map((r) => [r.taluka, r])), [rows]);
  const max = useMemo(() => Math.max(0, ...rows.map((r) => value(r, metric))), [rows, metric]);

  const shapes = useMemo(() => {
    if (!geo) return null;
    const pts = geo.features.flatMap((f) => f.geometry.coordinates.flatMap((p) => p[0]));
    const minLon = Math.min(...pts.map((p) => p[0]));
    const maxLon = Math.max(...pts.map((p) => p[0]));
    const minLat = Math.min(...pts.map((p) => p[1]));
    const maxLat = Math.max(...pts.map((p) => p[1]));
    const k = Math.cos((((minLat + maxLat) / 2) * Math.PI) / 180);
    const scale = (W - 2 * PAD) / ((maxLon - minLon) * k);
    const project = (lon: number, lat: number): [number, number] => [PAD + (lon - minLon) * k * scale, PAD + (maxLat - lat) * scale];
    const height = Math.ceil((maxLat - minLat) * scale + 2 * PAD);
    const list = geo.features.map((f) => {
      const d = f.geometry.coordinates
        .map((poly) => poly[0].map(([lon, lat], i) => `${i ? "L" : "M"}${project(lon, lat).map((n) => n.toFixed(1)).join(" ")}`).join("") + "Z")
        .join("");
      return { name: f.properties.name, d, label: project(f.properties.label[0], f.properties.label[1]) };
    });
    return { list, height };
  }, [geo]);

  const ranked = useMemo(() => [...rows].sort((a, b) => value(b, metric) - value(a, metric) || b.open_cases - a.open_cases), [rows, metric]);
  const sel = selected ? byName[selected] : null;
  const blurb = METRICS.find((m) => m.id === metric)?.blurb;
  const fmt = (r: GeoRow) => (metric === "risk" ? (r.open_cases ? pct(r.avg_breach_risk) : "") : value(r, metric) ? String(value(r, metric)) : "");

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
        <div role="tablist" aria-label="Map measure" className="inline-flex gap-1 rounded-full bg-brand-50 p-1 text-[13px] font-semibold">
          {METRICS.map((m) => (
            <button
              key={m.id}
              role="tab"
              aria-selected={metric === m.id}
              onClick={() => setMetric(m.id)}
              className={`slow rounded-full px-4 py-1.5 ${metric === m.id ? "bg-brand-600 text-white" : "text-muted hover:text-ink"}`}
            >
              {m.label}
            </button>
          ))}
        </div>
        <p className="max-w-[46ch] text-[12px] text-muted">{blurb}</p>
      </div>

      <div className="mt-6 grid gap-x-12 gap-y-10 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <div>
          {failed && <p className="rounded-xl bg-ochre-bg px-3 py-2 text-[13px] text-ochre">The boundary file could not be loaded. The table still has every number.</p>}
          {!shapes && !failed && <div className="fade grid aspect-[4/5] place-items-center text-[13px] text-muted">Drawing the district…</div>}
          {shapes && (
            <svg
              viewBox={`0 0 ${W} ${shapes.height}`}
              role="group"
              aria-label={`Map of Nanded district. Talukas shaded by ${METRICS.find((m) => m.id === metric)?.label.toLowerCase()}.`}
              className="h-auto w-full max-w-[640px]"
            >
              {shapes.list.map((s, i) => {
                const r = byName[s.name];
                const v = r ? value(r, metric) : 0;
                const t = max > 0 ? Math.min(1, v / max) : 0;
                const { fill, dark } = mix(metric, 0.06 + t * 0.94);
                const on = selected === s.name;
                const hot = hover === s.name;
                return (
                  <g
                    key={s.name}
                    role="button"
                    tabIndex={0}
                    aria-pressed={on}
                    aria-label={`${s.name}: ${r?.open_cases ?? 0} open cases${r?.repeated_issue ? ", repeated issue" : ""}`}
                    onClick={() => setSelected(on ? null : s.name)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setSelected(on ? null : s.name);
                      }
                    }}
                    onMouseEnter={() => setHover(s.name)}
                    onMouseLeave={() => setHover(null)}
                    onFocus={() => setHover(s.name)}
                    onBlur={() => setHover(null)}
                    className="fade cursor-pointer outline-none"
                    style={{ "--d": `${200 + i * 90}ms` } as React.CSSProperties}
                  >
                    <path
                      d={s.d}
                      fillRule="evenodd"
                      className="transition-[fill,stroke-width] duration-700"
                      style={{ fill, stroke: on || hot ? "var(--color-ink)" : "var(--color-canvas)", strokeWidth: on ? 2.4 : hot ? 1.8 : 1.2, strokeLinejoin: "round" }}
                    />
                    {r?.repeated_issue && (
                      <circle cx={s.label[0]} cy={s.label[1]} r={17} fill="none" stroke="var(--color-verm)" strokeWidth={1.4} className="pulse-svg" />
                    )}
                    <text x={s.label[0]} y={s.label[1] - 2} textAnchor="middle" pointerEvents="none" className="select-none" style={{ fontSize: 10, fontWeight: 500, fill: dark ? "var(--color-paper)" : "var(--color-ink)" }}>
                      {s.name}
                    </text>
                    {r && fmt(r) && (
                      <text x={s.label[0]} y={s.label[1] + 11} textAnchor="middle" pointerEvents="none" className="num select-none" style={{ fontSize: 11, fill: dark ? "var(--color-paper)" : "var(--color-muted)" }}>
                        {fmt(r)}
                      </text>
                    )}
                    {r && r.incident_groups > 0 && (
                      <circle cx={s.label[0] + 18} cy={s.label[1] - 8} r={3.2} style={{ fill: dark ? "var(--color-paper)" : "var(--color-steel)" }} />
                    )}
                  </g>
                );
              })}
            </svg>
          )}

          <div className="mt-5 flex flex-wrap items-center gap-x-8 gap-y-2 text-[12px] text-muted">
            <span className="flex items-center gap-2">
              <span className="num">0</span>
              <span
                aria-hidden
                className="h-2 w-28"
                style={{ background: `linear-gradient(to right, ${mix(metric, 0.06).fill}, ${mix(metric, 1).fill})` }}
              />
              <span className="num">{metric === "risk" ? pct(max) : max}</span>
            </span>
            <span className="flex items-center gap-2">
              <i aria-hidden className="inline-block h-2 w-2 rounded-full bg-steel" /> duplicate group
            </span>
            <span className="flex items-center gap-2">
              <i aria-hidden className="inline-block h-3 w-3 rounded-full border border-verm" /> repeated issue
            </span>
          </div>
          {geo && <p className="mt-3 text-[11px] text-muted">{geo.attribution}</p>}
        </div>

        <div>
          {sel ? (
            <div key={sel.taluka} className="rise">
              <div className="flex items-baseline justify-between gap-4">
                <h3 className="display text-[clamp(1.8rem,3vw,2.4rem)]">{sel.taluka}</h3>
                <button onClick={() => setSelected(null)} className="u-link pb-0.5 text-[12px] text-muted hover:text-ink">
                  Clear
                </button>
              </div>
              <dl className="mt-5 grid grid-cols-3 gap-x-6 gap-y-5 border-t border-line-strong pt-5">
                {[
                  ["Open", sel.open_cases],
                  ["Likely to breach", sel.at_risk],
                  ["Sensitive", sel.sensitive_open],
                  ["Escalated", sel.escalated_open],
                  ["Duplicate groups", sel.incident_groups],
                  ["Open alerts", sel.open_alerts],
                ].map(([k, v]) => (
                  <div key={k as string}>
                    <dt className="label">{k}</dt>
                    <dd className="figure mt-1.5 text-[30px]">{v}</dd>
                  </div>
                ))}
              </dl>
              {sel.repeated_issue && (
                <p className="mt-5 rounded-xl bg-verm-bg px-3 py-2 text-[13px] text-verm">
                  A repeated issue: three or more reports from one locality within 90 days. It may need a root-cause fix.
                </p>
              )}
              {sel.top_categories.length > 0 && (
                <p className="mt-5 text-[13px] text-muted">
                  Mostly: {sel.top_categories.map((c) => `${c.category} (${c.count})`).join(", ")}
                </p>
              )}
              <h4 className="label mt-8">Open cases here, highest priority first</h4>
              <ul className="mt-3 border-t border-line">
                {cases?.taluka !== sel.taluka && <li className="fade py-5 text-[13px] text-muted">Loading…</li>}
                {cases?.taluka === sel.taluka && cases.rows.length === 0 && <li className="py-5 text-[13px] text-muted">No open cases.</li>}
                {cases?.taluka === sel.taluka &&
                  cases.rows.slice(0, 6).map((g) => (
                    <li key={g.ref_no} className="grid grid-cols-[8.5rem_1fr] gap-x-4 border-b border-line py-3">
                      <Link href={`/supervisor/cases?q=${g.ref_no}`} className="u-link mono self-start pb-0.5 text-brand-600">
                        {g.ref_no}
                      </Link>
                      <div className="min-w-0">
                        <p className="line-clamp-2 text-[14px] leading-snug">{g.ai_summary ?? g.description}</p>
                        <p className="mt-1 flex flex-wrap gap-x-4">
                          <Badge tone={priorityTone(g.priority)}>{g.priority}</Badge>
                          <Badge tone={statusTone(g.status)}>{title(g.status)}</Badge>
                        </p>
                      </div>
                    </li>
                  ))}
              </ul>
            </div>
          ) : (
            <div className="fade">
              <p className="label">All talukas, most affected first</p>
              <table className="mt-3 w-full text-left text-[14px]">
                <caption className="sr-only">Talukas ranked by {METRICS.find((m) => m.id === metric)?.label}</caption>
                <thead className="border-y border-line-strong text-[12px] font-semibold text-muted">
                  <tr>
                    <th scope="col" className="py-2 font-medium">Taluka</th>
                    <th scope="col" className="py-2 text-right font-medium">Open</th>
                    <th scope="col" className="py-2 text-right font-medium">At risk</th>
                    <th scope="col" className="py-2 text-right font-medium">Sensitive</th>
                    <th scope="col" className="py-2 pl-4 font-medium">Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {ranked.map((r) => (
                    <tr key={r.taluka} className="slow border-b border-line hover:bg-brand-50/60">
                      <td className="py-2">
                        <button onClick={() => setSelected(r.taluka)} className="u-link pb-0.5 text-left">
                          {r.taluka}
                        </button>
                      </td>
                      <td className="num py-2 text-right">{r.open_cases}</td>
                      <td className="num py-2 text-right">{r.at_risk}</td>
                      <td className="num py-2 text-right">{r.sensitive_open}</td>
                      <td className="py-2 pl-4 text-[12px] text-muted">
                        {[r.incident_groups ? "duplicates" : "", r.repeated_issue ? "repeated issue" : ""].filter(Boolean).join(", ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-4 text-[12px] text-muted">Select a taluka on the map or in this list to see its cases.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
