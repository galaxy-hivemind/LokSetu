"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { RequireRole } from "@/components/Guard";
import { useNow, usePoll } from "@/lib/hooks";
import type { Category, Grievance } from "@/lib/types";
import { ErrorNote, inputCls } from "@/components/ui";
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
    <div className="mx-auto flex max-w-[1400px] gap-10 px-6 pb-8 pt-12 sm:px-10">
      <div className={`min-w-0 flex-1 ${selected ? "hidden xl:block" : ""}`}>
        <div className="rise flex flex-wrap items-end justify-between gap-x-10 gap-y-6">
          <div>
            <p className="label">Officer console</p>
            <h1 className="display mt-3 text-[clamp(2.6rem,5vw,4rem)]">The queue</h1>
            <p className="mt-3 max-w-[52ch] text-[14px] text-muted">
              Highest priority first. Every action you take here is recorded under your own name.
              {user?.scope === "department" && user.department_id
                ? ` You see the cases of ${depts.find((d) => d.department_id === user.department_id)?.department_name ?? user.department_id}.`
                : " You see the cases of every department."}
            </p>
          </div>
          <div className="flex gap-8">
            <div className="w-56">
              <label htmlFor="q" className="label block">Search</label>
              <input id="q" className={inputCls} placeholder="Ref, place, words" value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
            <div className="w-36">
              <label htmlFor="sort" className="label block">Order by</label>
              <select id="sort" className={inputCls} value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                <option value="priority">Priority</option>
                <option value="risk">Deadline risk</option>
                <option value="newest">Newest</option>
              </select>
            </div>
          </div>
        </div>

        <div role="tablist" aria-label="Queues" className="rise mt-10 flex flex-wrap gap-x-7 gap-y-2 border-b border-line pb-3 text-[13px]" style={{ "--d": "200ms" } as React.CSSProperties}>
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={`u-link pb-1 ${tab === t.id ? "text-ink" : "text-muted hover:text-ink"}`}
            >
              {t.label}
              <sup className="num ml-1 text-[10px] text-muted">{counts[t.id] ?? 0}</sup>
            </button>
          ))}
        </div>

        <div className="mt-4">
          <ErrorNote message={error} />
        </div>
        <div className="mt-6">
          {loading ? (
            <p className="fade py-16 text-center text-[14px] text-muted">Loading…</p>
          ) : (
            <Queue rows={visible} categories={cats} now={now} selected={selected} onSelect={setSelected} compact={!!selected} />
          )}
        </div>
      </div>

      {selected && (
        <div className="slide-in sticky top-4 h-[calc(100vh-2rem)] w-full overflow-hidden border border-line-strong shadow-[0_24px_60px_-28px_rgba(26,25,22,0.35)] xl:w-[560px] xl:shrink-0">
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
