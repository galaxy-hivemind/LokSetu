"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { DemoAccount, DemoAccounts } from "@/lib/types";
import { Arrow, Search } from "@/components/icons";
import { ErrorNote } from "@/components/ui";

/** The demo accounts, or null while loading or when the server has demo sign-in switched off. */
export function useDemoAccounts(): DemoAccounts | null {
  const [accounts, setAccounts] = useState<DemoAccounts | null>(null);
  useEffect(() => {
    let alive = true;
    api<DemoAccounts>("/auth/demo")
      .then((a) => alive && setAccounts(a))
      .catch(() => undefined); // switched off: the page simply shows no demo buttons
    return () => {
      alive = false;
    };
  }, []);
  return accounts;
}

const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");

function DemoHeader({ title, body }: { title: string; body: string }) {
  return (
    <div>
      <span className="stamp text-haldi">Demo sign-in</span>
      <h2 className="display mt-3 text-[1.65rem] leading-tight">{title}</h2>
      <p className="mt-2 text-[13.5px] text-muted">{body}</p>
    </div>
  );
}

/** One-click entry for every department officer, with a filter (there are twenty). */
export function OfficerDemoPanel({ officers, onPick }: { officers: DemoAccount[]; onPick: (username: string) => Promise<unknown> }) {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const shown = useMemo(() => {
    const k = q.trim().toLowerCase();
    if (!k) return officers;
    return officers.filter((o) => `${o.department_id} ${o.department_name} ${o.username}`.toLowerCase().includes(k));
  }, [q, officers]);

  async function pick(username: string) {
    setBusy(username);
    setError(null);
    try {
      await onPick(username);
    } catch (e) {
      setError((e as Error).message);
      setBusy(null);
    }
  }

  return (
    <section className="card rise flex flex-col p-6 sm:p-8" aria-labelledby="demo-officers">
      <DemoHeader
        title="Step in as any department's officer."
        body="No password needed. Each officer sees only their own department's queue, and everything they do is logged under their name."
      />
      <label className="relative mt-5 block">
        <span className="sr-only">Find a department</span>
        <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted">
          <Search size={16} />
        </span>
        <input className="field !pl-9 text-[14px]" placeholder="Find a department, e.g. water or D004" value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      <ul id="demo-officers" className="mt-3 max-h-[440px] divide-y divide-line overflow-y-auto rounded-md border border-line bg-canvas/40">
        {shown.map((o) => (
          <li key={o.username}>
            <button
              type="button"
              onClick={() => void pick(o.username)}
              disabled={busy !== null}
              className="slow group flex w-full items-center gap-3 px-3.5 py-3 text-left hover:bg-paper disabled:opacity-60"
            >
              <span className="mono w-12 shrink-0 rounded border border-line-strong bg-paper py-0.5 text-center text-[11.5px] font-semibold text-brand-600">
                {o.department_id}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[14px] font-semibold">{o.department_name}</span>
                <span className="mono block truncate text-[11.5px] text-muted">{o.username}</span>
              </span>
              <span className="shrink-0 text-[12.5px] font-semibold text-brand-600 opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                {busy === o.username ? "Opening…" : <Arrow size={15} />}
              </span>
            </button>
          </li>
        ))}
        {shown.length === 0 && <li className="px-4 py-6 text-center text-[13px] text-muted">No department matches “{q}”.</li>}
      </ul>
      <div className="mt-3">
        <ErrorNote message={error} />
      </div>
    </section>
  );
}

const SUPERVISOR_NOTE: Record<string, string> = {
  supervisor: "Every department, deadline warnings, the taluka map and identity-protected cases.",
  admin: "Everything the supervisor sees, plus staff accounts.",
};

/** One-click entry for the district supervisor and the administrator. */
export function SupervisorDemoPanel({ accounts, onPick }: { accounts: DemoAccount[]; onPick: (username: string) => Promise<unknown> }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function pick(username: string) {
    setBusy(username);
    setError(null);
    try {
      await onPick(username);
    } catch (e) {
      setError((e as Error).message);
      setBusy(null);
    }
  }

  return (
    <section className="card rise flex flex-col p-6 sm:p-8">
      <DemoHeader title="Step in as the district's leadership." body="No password needed. Everything done here is logged under the account you pick." />
      <div className="mt-6 space-y-3">
        {accounts.map((a) => (
          <button
            key={a.username}
            type="button"
            onClick={() => void pick(a.username)}
            disabled={busy !== null}
            className="slow group flex w-full items-center gap-4 rounded-md border border-line-strong bg-paper p-4 text-left hover:border-brand-600 hover:shadow-[0_2px_0_var(--color-brand-600)] disabled:opacity-60"
          >
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-navy font-display text-[17px] text-white">{initials(a.display_name)}</span>
            <span className="min-w-0 flex-1">
              <span className="block text-[15px] font-semibold">{a.display_name}</span>
              <span className="block text-[12.5px] leading-snug text-muted">{SUPERVISOR_NOTE[a.username] ?? a.role}</span>
            </span>
            <span className="shrink-0 text-brand-600">{busy === a.username ? <span className="text-[12.5px] font-semibold">Opening…</span> : <Arrow size={16} />}</span>
          </button>
        ))}
      </div>
      <div className="mt-3">
        <ErrorNote message={error} />
      </div>
    </section>
  );
}

/** The demo citizen: a person, not a test account, so the portal reads the way a villager sees it. */
export function CitizenDemoButton({ name, onPick }: { name: string; onPick: () => Promise<unknown> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div>
      <button
        type="button"
        disabled={busy}
        aria-label={`Continue as ${name}, the demo citizen`}
        onClick={() => {
          setBusy(true);
          setError(null);
          onPick().catch((e: Error) => {
            setError(e.message);
            setBusy(false);
          });
        }}
        className="slow group flex w-full items-center gap-3.5 rounded-md border border-line-strong bg-paper p-3.5 text-left hover:border-brand-600 hover:shadow-[0_2px_0_var(--color-brand-600)] disabled:opacity-60"
      >
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-haldi-bg font-display text-[17px] text-ochre ring-1 ring-haldi/50">{initials(name)}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[15px] font-semibold">{name}</span>
          <span className="block text-[12.5px] leading-snug text-muted">{busy ? "Signing you in…" : "Continue as the demo citizen · no Google account needed"}</span>
        </span>
        <span className="shrink-0 text-brand-600">
          <Arrow size={16} />
        </span>
      </button>
      <div className="mt-2">
        <ErrorNote message={error} />
      </div>
    </div>
  );
}
