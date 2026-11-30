"use client";

import { daysLeft, pct, title } from "@/lib/format";
import type { Category, Grievance } from "@/lib/types";
import { Badge, Bar, riskTone, statusTone } from "@/components/ui";

const OPEN = ["SUBMITTED", "ROUTED", "HUMAN_REVIEW", "IN_PROGRESS", "REOPENED"];

export const TABS: { id: string; label: string; match: (g: Grievance) => boolean }[] = [
  { id: "review", label: "Needs review", match: (g) => g.status === "HUMAN_REVIEW" },
  { id: "open", label: "Open", match: (g) => OPEN.includes(g.status) },
  { id: "risk", label: "At risk", match: (g) => OPEN.includes(g.status) && (g.breach_risk ?? 0) >= 0.7 },
  { id: "escalated", label: "Escalated", match: (g) => g.escalated && OPEN.includes(g.status) },
  { id: "citizen", label: "Awaiting citizen", match: (g) => g.status === "RESOLVED_PENDING_CONFIRMATION" },
  { id: "reopened", label: "Reopened", match: (g) => g.status === "REOPENED" },
  { id: "closed", label: "Closed", match: (g) => g.status === "CLOSED" || g.status === "REJECTED" },
  { id: "all", label: "All", match: () => true },
];

const PRIORITY_COLOR: Record<string, string> = {
  CRITICAL: "border-verm text-verm",
  HIGH: "border-ochre text-ochre",
  MEDIUM: "border-steel text-steel",
  LOW: "border-line-strong text-muted",
};

function Sla({ g, now }: { g: Grievance; now: number | null }) {
  if (!OPEN.includes(g.status)) return <span className="text-muted">-</span>;
  const left = now == null ? null : daysLeft(g.sla_due_at, now);
  const late = left != null && left < 0;
  return (
    <div className="max-w-[8rem]">
      <p className={`num text-[13px] ${late ? "text-verm" : ""}`}>
        {left == null ? "…" : late ? `${Math.abs(left)}d overdue` : `${left}d left`}
      </p>
      <div className="mt-2">
        <Bar value={g.breach_risk ?? 0} tone={riskTone(g.breach_risk)} label={`SLA breach risk ${pct(g.breach_risk)}`} />
      </div>
      <p className="num mt-1.5 text-[11px] text-muted">risk {pct(g.breach_risk)}</p>
    </div>
  );
}

export function Queue({
  rows,
  categories,
  now,
  selected,
  onSelect,
  compact,
}: {
  rows: Grievance[];
  categories: Record<string, Category>;
  now: number | null;
  selected: string | null;
  onSelect: (ref: string) => void;
  compact: boolean;
}) {
  if (rows.length === 0) {
    return <p className="fade border-t border-line py-16 text-center text-[14px] text-muted">Nothing here. New complaints appear on their own.</p>;
  }
  // Wide screens show every column; narrower ones (or an open case file) keep the essentials.
  const grid = compact ? "grid-cols-[6.5rem_1fr_9rem]" : "grid-cols-[6.5rem_1fr_9rem] 2xl:grid-cols-[7rem_1fr_14rem_10rem_9rem_8.5rem]";
  const wide = compact ? "hidden" : "hidden 2xl:block";
  return (
    <div role="table" aria-label="Complaints queue, highest priority first">
      <div role="row" className={`grid ${grid} gap-x-6 border-b border-line-strong pb-3`}>
        <span role="columnheader" className="label">Priority</span>
        <span role="columnheader" className="label">Complaint</span>
        <span role="columnheader" className={`label ${wide}`}>Category</span>
        <span role="columnheader" className={`label ${wide}`}>AI gate</span>
        <span role="columnheader" className="label">Status</span>
        <span role="columnheader" className={`label ${wide}`}>Deadline</span>
      </div>
      {rows.map((g, i) => {
        const cat = categories[g.category_id];
        const on = selected === g.ref_no;
        return (
          <div
            key={g.ref_no}
            role="row"
            onClick={() => onSelect(g.ref_no)}
            style={{ "--d": `${Math.min(i, 10) * 90}ms` } as React.CSSProperties}
            className={`rise slow grid ${grid} cursor-pointer gap-x-6 border-b border-line py-5 hover:bg-paper ${on ? "bg-paper" : ""}`}
          >
            <div role="cell" className={`border-l-[3px] pl-3 ${PRIORITY_COLOR[g.priority]}`}>
              <p className="label !text-current">{g.priority}</p>
              <p className="num mt-1 text-[12px] text-muted">score {g.priority_score ?? "n/a"}</p>
            </div>
            <div role="cell" className="min-w-0">
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onSelect(g.ref_no);
                }}
                className="u-link mono pb-0.5 text-brand-600"
              >
                {g.ref_no}
              </button>
              <p className="mt-1.5 line-clamp-2 text-[15px] leading-snug">{g.ai_summary ?? g.description}</p>
              <p className="mt-1 text-[12px] text-muted">
                {g.locality ? `${g.locality}, ` : ""}
                {g.taluka}
                {g.sentiment ? ` · ${g.sentiment}` : ""}
              </p>
              {(g.sensitive || g.incident_id || g.escalated) && (
                <div className="mt-2 flex flex-wrap gap-x-4">
                  {g.sensitive && <Badge tone="danger">Sensitive</Badge>}
                  {g.incident_id && <Badge tone="info">Duplicate group {g.incident_id}</Badge>}
                  {g.escalated && <Badge tone="warn">Escalated</Badge>}
                </div>
              )}
            </div>
            <div role="cell" className={wide}>
              <p className="text-[14px]">{cat?.subcategory ?? g.category_id}</p>
              <p className="mt-0.5 text-[12px] text-muted">{cat?.responsible_department}</p>
            </div>
            <div role="cell" className={wide}>
              <div>
                {g.policy_rule ? (
                  <>
                    <Badge tone={g.policy_decision === "HUMAN_REVIEW" ? "warn" : "ok"}>
                      {g.policy_rule} · {g.policy_decision === "HUMAN_REVIEW" ? "human" : "auto-route"}
                    </Badge>
                    <p className="num mt-1 text-[12px] text-muted">confidence {pct(g.classification_confidence)}</p>
                  </>
                ) : (
                  <span className="text-muted">-</span>
                )}
              </div>
            </div>
            <div role="cell">
              <Badge tone={statusTone(g.status)}>{title(g.status)}</Badge>
            </div>
            <div role="cell" className={wide}>
              <Sla g={g} now={now} />
            </div>
          </div>
        );
      })}
    </div>
  );
}
