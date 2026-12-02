"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { RequireRole } from "@/components/Guard";
import { useNow, usePoll } from "@/lib/hooks";
import type { Category, Grievance } from "@/lib/types";
import { ErrorNote, StatCard, inputCls } from "@/components/ui";
import { Alert, Bolt, List, Search, Shield } from "@/components/icons";
import { CaseDrawer } from "@/components/officer/CaseDrawer";
import { Queue, TABS } from "@/components/officer/Queue";

type Sort = "priority" | "risk" | "newest";

export default function OfficerPage() {
  // useSearchParams needs a Suspense boundary so the rest of the page can be prerendered.
  return (
    <Suspense fallback={null}>
      <RequireRole roles={["officer", "supervisor", "admin"]}>
        <OfficerConsole />
      </RequireRole>
    </Suspense>
  );
}

function OfficerConsole() {
  const { user } = useAuth();
  const [cats, setCats] = useState<Record<string, Category>>({});
  const [depts, setDepts] = useState<{ department_id: string; department_name: string }[]>([]);
  // A link like /officer?q=LS-2026-000007 opens the queue already searching, on the "All" tab.
  const initialQ = useSearchParams().get("q") ?? "";
  const [tab, setTab] = useState(initialQ ? "all" : "review");
  const [sort, setSort] = useState<Sort>("priority");
  const [q, setQ] = useState(initialQ);
  const [selected, setSelected] = useState<string | null>(null);
  const now = useNow();

  const fetchRows = useCallback(() => {
    const params = new URLSearchParams({ sort, limit: "300" });
    if (q.trim()) params.set("q", q.trim());
    return api<Grievance[]>(`/grievances?${params}`);
  }, [sort, q]);
  const { data, error, loading, reload } = usePoll(fetchRows, 20_000);
  const rows = useMemo(() => data ?? [], [data]);

  useEffect(() => {
    api<Category[]>("/categories")
      .then((list) => setCats(Object.fromEntries(list.map((c) => [c.category_id, c]))))
      .catch(() => {});
    api<{ department_id: string; department_name: string }[]>("/departments")
      .then(setDepts)
      .catch(() => {});
  }, []);

  const counts = useMemo(() => Object.fromEntries(TABS.map((t) => [t.id, rows.filter(t.match).length])), [rows]);
  const visible = useMemo(() => rows.filter((TABS.find((t) => t.id === tab) ?? TABS[0]).match), [rows, tab]);

  return (
    <div className="mx-auto flex max-w-[1500px] gap-8 px-6 pb-8 pt-8 sm:px-10 sm:pt-10">
      <div className={`min-w-0 flex-1 ${selected ? "hidden xl:block" : ""}`}>
        <div className="rise flex flex-wrap items-end justify-between gap-x-10 gap-y-5">
          <div>
            <p className="label">Officer console</p>
            <h1 className="display mt-1 text-[clamp(1.9rem,3.6vw,2.6rem)]">Complaints queue</h1>
            <p className="mt-2 max-w-[56ch] text-[14px] text-muted">
              Highest priority first. Every action you take here is recorded under your own name.
              {user?.scope === "department" && user.department_id
                ? ` You see the cases of ${depts.find((d) => d.department_id === user.department_id)?.department_name ?? user.department_id}.`
                : " You see the cases of every department."}
            </p>
          </div>
          <div className="flex flex-wrap gap-4">
            <div className="relative w-64">
              <label htmlFor="q" className="sr-only">Search</label>
              <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted"><Search size={17} /></span>
              <input id="q" className={`${inputCls} !rounded-full !pl-10 shadow-card`} placeholder="Search ref, place, words" value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
            <div className="w-40">
              <label htmlFor="sort" className="sr-only">Order by</label>
              <select id="sort" className={`${inputCls} !rounded-full shadow-card`} value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                <option value="priority">Priority</option>
                <option value="risk">Deadline risk</option>
                <option value="newest">Newest</option>
              </select>
            </div>
          </div>
        </div>

        <div className="mt-7 grid gap-4 sm:grid-cols-2 2xl:grid-cols-4">
          <StatCard index={0} icon={<List />} tone="brand" label="In this list" value={rows.length} />
          <StatCard index={1} icon={<Shield />} tone="warn" label="Needs a person" value={counts.review ?? 0} hint="Sensitive or unsure" />
          <StatCard index={2} icon={<Alert />} tone="danger" label="Likely to breach" value={counts.risk ?? 0} />
          <StatCard index={3} icon={<Bolt />} tone="info" label="Escalated" value={counts.escalated ?? 0} />
        </div>

        <div role="tablist" aria-label="Queues" className="rise mt-7 flex flex-wrap gap-2 text-[13px]" style={{ "--d": "200ms" } as React.CSSProperties}>
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={`slow inline-flex items-center gap-2 rounded-full px-4 py-2 font-semibold ${
                tab === t.id ? "bg-brand-600 text-white shadow-[0_8px_18px_-8px_rgba(36,71,201,0.9)]" : "bg-white text-muted shadow-card hover:text-ink"
              }`}
            >
              {t.label}
              <span className={`num rounded-full px-1.5 text-[11px] ${tab === t.id ? "bg-white/25" : "bg-brand-50 text-brand-600"}`}>{counts[t.id] ?? 0}</span>
            </button>
          ))}
        </div>

        <div className="mt-4">
          <ErrorNote message={error} />
        </div>
        <div className="mt-6">
          {loading ? (
            <p className="card fade py-16 text-center text-[14px] text-muted">Loading…</p>
          ) : (
            <Queue rows={visible} categories={cats} now={now} selected={selected} onSelect={setSelected} compact={!!selected} />
          )}
        </div>
      </div>

      {selected && (
        <div className="slide-in card sticky top-4 h-[calc(100vh-2rem)] w-full overflow-hidden xl:w-[560px] xl:shrink-0">
          <CaseDrawer
            key={selected}
            refNo={selected}
            categories={cats}
            departments={depts}
            now={now}
            onClose={() => setSelected(null)}
            onOpen={setSelected}
            onChanged={reload}
          />
        </div>
      )}
    </div>
  );
}
