"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import type { MyComplaint } from "@/lib/types";
import { Badge, ErrorNote, statusTone } from "@/components/ui";
import { Arrow } from "@/components/icons";

/** The complaints this citizen filed. Opening one fills in its reference and access code for them. */
export function MyComplaints({ onOpen }: { onOpen: (ref: string, code: string) => void }) {
  const [rows, setRows] = useState<MyComplaint[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<MyComplaint[]>("/citizen/grievances")
      .then(setRows)
      .catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <ErrorNote message={error} />;
  if (!rows) return <p className="text-[14px] text-muted">Loading your complaints…</p>;
  if (rows.length === 0) {
    return <p className="card p-6 text-[14px] text-muted">You have not filed a complaint yet. Use “New complaint” to start.</p>;
  }
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r.ref_no}>
          <button
            type="button"
            onClick={() => onOpen(r.ref_no, r.access_code)}
            className="card slow group flex w-full items-start gap-4 p-5 text-left hover:-translate-y-0.5"
          >
            <span className="min-w-0 flex-1">
              <span className="flex flex-wrap items-center gap-2">
                <span className="mono text-[13px] font-bold">{r.ref_no}</span>
                <Badge tone={statusTone(r.status)}>{r.status.replace(/_/g, " ").toLowerCase()}</Badge>
              </span>
              <span className="mt-1.5 line-clamp-2 block text-[14px]">{r.description}</span>
              <span className="mt-1 block text-[12px] text-muted">
                {[r.category, r.taluka, `filed ${fmtDate(r.created_at)}`].filter(Boolean).join(" · ")}
              </span>
            </span>
            <span className="slow mt-1 text-muted group-hover:translate-x-1 group-hover:text-brand-600">
              <Arrow size={18} />
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
