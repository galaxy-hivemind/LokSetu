"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { daysLeft, fmtTime, pct, title } from "@/lib/format";
import type { AuditEntry, CaseFile, Category } from "@/lib/types";
import { AiLabel, Badge, Bar, Button, ErrorNote, inputCls, priorityTone, riskTone, statusTone } from "@/components/ui";
import { Close } from "@/components/icons";
import { OfficerPhotos } from "@/components/Photos";

// Mirrors the backend status machine (backend/app/lifecycle.py). The server enforces it too.
const NEXT: Record<string, { to: string; label: string; variant?: "primary" | "secondary" | "danger" }[]> = {
  SUBMITTED: [{ to: "HUMAN_REVIEW", label: "Send to human review", variant: "secondary" }],
  ROUTED: [
    { to: "IN_PROGRESS", label: "Start work" },
    { to: "HUMAN_REVIEW", label: "Send to human review", variant: "secondary" },
  ],
  HUMAN_REVIEW: [
    { to: "IN_PROGRESS", label: "Start work" },
    { to: "CLOSED", label: "Close case", variant: "secondary" },
  ],
  IN_PROGRESS: [
    { to: "RESOLVED_PENDING_CONFIRMATION", label: "Mark resolved, ask citizen" },
    { to: "CLOSED", label: "Close case", variant: "secondary" },
    { to: "HUMAN_REVIEW", label: "Send to human review", variant: "secondary" },
  ],
  RESOLVED_PENDING_CONFIRMATION: [
    { to: "CLOSED", label: "Close case" },
    { to: "IN_PROGRESS", label: "Back to in progress", variant: "secondary" },
  ],
  REOPENED: [
    { to: "IN_PROGRESS", label: "Start work" },
    { to: "HUMAN_REVIEW", label: "Send to human review", variant: "secondary" },
  ],
  CLOSED: [{ to: "REOPENED", label: "Reopen", variant: "secondary" }],
  REJECTED: [{ to: "REOPENED", label: "Reopen", variant: "secondary" }],
};

const CAN_REJECT = ["SUBMITTED", "HUMAN_REVIEW"];
const ACTOR_COLOR: Record<string, string> = {
  AI_SYSTEM: "text-steel",
  HUMAN_OFFICER: "text-moss",
  CITIZEN: "text-muted",
  SYSTEM_SCHEDULER: "text-ochre",
};

function Section({ heading, children, aside }: { heading: string; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <section className="border-t border-line px-7 py-6">
      <h3 className="text-[15px] font-bold">{heading}</h3>
      {aside && <p className="mt-1 text-[12px] text-muted">{aside}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-[12px] text-muted">{label}</dt>
      <dd className="mt-0.5 text-[14px]">{children}</dd>
    </div>
  );
}

export function CaseDrawer({
  refNo,
  categories,
  departments,
  now,
  onClose,
  onOpen,
  onChanged,
}: {
  refNo: string;
  categories: Record<string, Category>;
  departments: { department_id: string; department_name: string }[];
  now: number | null;
  onClose: () => void;
  onOpen: (ref: string) => void;
  onChanged: () => void;
}) {
  const [actionError, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [panel, setPanel] = useState<"reject" | "escalate" | "notify" | "reassign" | null>(null);
  const [text, setText] = useState("");
  const [dept, setDept] = useState("");

  const fetchCase = useCallback(() => api<CaseFile>(`/grievances/${refNo}/case`), [refNo]);
  const { data, error: loadError, reload } = usePoll(fetchCase);
  const error = actionError ?? loadError;

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      setPanel(null);
      setText("");
      reload();
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const post = (path: string, body: object) => api(`/grievances/${refNo}${path}`, { method: "POST", body });
  const setStatus = (status: string, note?: string) => act(() => post("/status", { status, note }));

  if (!data) {
    return (
      <aside className="h-full overflow-y-auto p-7" aria-label="Case file">
        <div className="flex justify-between">
          <p className="fade text-[14px] text-muted">{error ?? "Opening the case file…"}</p>
          <button onClick={onClose} aria-label="Close case file" className="slow text-muted hover:text-ink">
            <Close />
          </button>
        </div>
      </aside>
    );
  }

  const g = data.grievance;
  const cat = categories[g.category_id];
  const left = now == null ? null : daysLeft(g.sla_due_at, now);
  const policyEntry: AuditEntry | undefined = data.audit.find((a) => a.action === "policy_decision");
  const policyReason = (policyEntry?.after as { reason?: string } | null)?.reason;
  const f = g.priority_factors;
  const maskedIdentity = g.identity_hiding && g.citizen_name?.startsWith("[hidden");

  return (
    <aside className="h-full overflow-y-auto" aria-label={`Case file ${g.ref_no}`}>
      <div className="sticky top-0 z-10 border-b border-line bg-white/90 px-7 py-5 backdrop-blur">
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <p className="figure text-[28px]">{g.ref_no}</p>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
              <Badge tone={statusTone(g.status)}>{title(g.status)}</Badge>
              <Badge tone={priorityTone(g.priority)}>
                {g.priority} · {g.priority_score ?? "n/a"}
              </Badge>
              {g.channel === "phone" && <Badge tone="info">Filed by phone call</Badge>}
              {g.sensitive && <Badge tone="danger">Sensitive: the AI cannot close it</Badge>}
              {g.escalated && <Badge tone="warn">Escalated</Badge>}
            </div>
          </div>
          <button onClick={onClose} aria-label="Close case file" className="slow mt-1 text-muted hover:text-ink">
            <Close size={20} />
          </button>
        </div>
      </div>

      <div>
        <div className="px-7 py-6">
          <ErrorNote message={error} />
          <p className="label mt-1">Your actions, recorded under your name</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {(NEXT[g.status] ?? []).map((n) => (
              <Button key={n.to} variant={n.variant ?? "primary"} disabled={busy} onClick={() => void setStatus(n.to)} className="!px-3 !py-2 !text-[12px]">
                {n.label}
              </Button>
            ))}
            {CAN_REJECT.includes(g.status) && (
              <Button variant="danger" disabled={busy} onClick={() => setPanel(panel === "reject" ? null : "reject")} className="!px-3 !py-2 !text-[12px]">
                Reject…
              </Button>
            )}
            <Button variant="secondary" disabled={busy} onClick={() => setPanel(panel === "escalate" ? null : "escalate")} className="!px-3 !py-2 !text-[12px]">
              Escalate…
            </Button>
            <Button variant="secondary" disabled={busy} onClick={() => setPanel(panel === "reassign" ? null : "reassign")} className="!px-3 !py-2 !text-[12px]">
              Reassign…
            </Button>
            <Button variant="secondary" disabled={busy} onClick={() => setPanel(panel === "notify" ? null : "notify")} className="!px-3 !py-2 !text-[12px]">
              Message citizen…
            </Button>
          </div>
          {g.sensitive && (
            <p className="mt-3 text-[12px] text-muted">
              Closing a sensitive case is a human decision. The AI cannot do it, and the server refuses if it tries.
            </p>
          )}

          {panel && (
            <form
              className="rise mt-5 space-y-4 rounded-2xl bg-brand-50 p-5"
              onSubmit={(e) => {
                e.preventDefault();
                if (panel === "reject") void setStatus("REJECTED", text);
                if (panel === "escalate") void act(() => post("/escalate", { reason: text, level: "SUPERVISOR" }));
                if (panel === "notify") void act(() => post("/notify", { channel: "WHATSAPP", message: text }));
                if (panel === "reassign") void act(() => post("/assign", { department_id: dept || null }));
              }}
            >
              {panel === "reassign" ? (
                <div>
                  <label htmlFor="dept" className="label block">Department</label>
                  <select id="dept" className={inputCls} value={dept} onChange={(e) => setDept(e.target.value)}>
                    <option value="">Use the Category Master default</option>
                    {departments.map((d) => (
                      <option key={d.department_id} value={d.department_id}>
                        {d.department_name}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div>
                  <label htmlFor="panel-text" className="label block">
                    {panel === "reject" && "Reason for rejecting (required, shown in the audit trail)"}
                    {panel === "escalate" && "Why escalate?"}
                    {panel === "notify" && "Message to the citizen (simulated WhatsApp)"}
                  </label>
                  <textarea id="panel-text" className={inputCls} rows={2} value={text} onChange={(e) => setText(e.target.value)} />
                </div>
              )}
              <div className="flex gap-2">
                <Button type="submit" disabled={busy || (panel !== "reassign" && text.trim().length < 3)} className="!px-3 !py-2 !text-[12px]">
                  Confirm
                </Button>
                <Button type="button" variant="secondary" onClick={() => setPanel(null)} className="!px-3 !py-2 !text-[12px]">
                  Cancel
                </Button>
              </div>
            </form>
          )}
        </div>

        <Section heading="The complaint">
          <p className="rounded-xl bg-brand-50 px-4 py-3.5 text-[17px] font-semibold leading-snug text-brand-900">{g.original_text}</p>
          {g.transcript && <p className="mt-2 text-[12px] text-muted">Voice transcript: {g.transcript}</p>}
          <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4">
            <Fact label="Where">
              {g.locality ? `${g.locality}, ` : ""}
              {g.taluka}
            </Fact>
            <Fact label="Language, urgency">
              {g.language.toUpperCase()} · {g.urgency}
            </Fact>
            <Fact label="Citizen">
              {g.citizen_name ?? "not given"} {g.citizen_contact ? `· ${g.citizen_contact}` : ""}
            </Fact>
            <Fact label="Department, assignee">{g.assignee ?? g.department_id}</Fact>
          </dl>
          {maskedIdentity && (
            <p className="mt-4 rounded-xl bg-ochre-bg px-3 py-2 text-[12px] text-ochre">
              Identity is hidden for this category. Only a supervisor with the right role sees it.
            </p>
          )}
        </Section>

        <Section heading="What the AI thinks" aside={<AiLabel />}>
          {g.ai_summary && <p className="text-[15px] leading-snug">{g.ai_summary}</p>}
          <dl className="mt-5 space-y-5">
            <Fact label="Classified as">
              {cat ? `${cat.category} / ${cat.subcategory}` : g.category_id}
              <span className="block text-[12px] text-muted">
                by {g.classification_model ?? "n/a"}
                {g.sentiment ? ` · sentiment ${g.sentiment}` : ""}
              </span>
            </Fact>
            <div className="flex items-center gap-4">
              <div className="w-40">
                <Bar value={g.classification_confidence ?? 0} label="Classification confidence" />
              </div>
              <span className="num text-[12px] text-muted">confidence {pct(g.classification_confidence)}</span>
            </div>
            {g.classification_rationale && <p className="text-[12px] leading-relaxed text-muted">{g.classification_rationale}</p>}
            <div className="border-l-2 border-line-strong pl-4">
              <p className="label">Policy gate, read from the Category Master</p>
              <p className="mt-2">
                <Badge tone={g.policy_decision === "HUMAN_REVIEW" ? "warn" : "ok"}>
                  Rule {g.policy_rule ?? "n/a"} · {g.policy_decision === "HUMAN_REVIEW" ? "kept for a person" : "auto-routed"}
                </Badge>
              </p>
              {policyReason && <p className="mt-2 text-[14px]">{policyReason}</p>}
            </div>
          </dl>
          {g.trace_url && (
            <a href={g.trace_url} target="_blank" rel="noreferrer" className="u-link mt-5 inline-block pb-0.5 text-[13px] text-brand-600">
              Open the AI trace in Langfuse ↗
            </a>
          )}
        </Section>

        <Section heading="Priority" aside="Severity, urgency, people affected and vulnerability. Report count alone never decides it.">
          {f ? (
            <ul className="space-y-3">
              {(
                [
                  ["Severity", f.severity, 40],
                  ["Urgency", f.urgency, 20],
                  ["Affected population", f.affected_population, 25],
                  ["Vulnerability", f.vulnerability, 15],
                ] as const
              ).map(([label, v, max]) => (
                <li key={label} className="grid grid-cols-[9.5rem_1fr_3rem] items-center gap-4 text-[14px]">
                  <span>{label}</span>
                  <Bar value={v / max} label={label} />
                  <span className="num text-right text-[12px] text-muted">
                    {v}/{max}
                  </span>
                </li>
              ))}
              {f.detail && (
                <li className="pt-1 text-[12px] text-muted">
                  {f.detail.distinct_citizens_in_incident} distinct citizen(s) in the group
                  {f.detail.vulnerable_groups.length ? ` · vulnerable: ${f.detail.vulnerable_groups.join(", ")}` : ""}
                </li>
              )}
            </ul>
          ) : (
            <p className="text-[14px] text-muted">Not scored yet.</p>
          )}
        </Section>

        <Section heading="Deadline" aside="A statistical estimate from past cases, not a verified fact.">
          <div className="grid grid-cols-[8rem_1fr_7rem] items-center gap-4">
            <span className={`figure text-[28px] ${left != null && left < 0 ? "text-verm" : ""}`}>
              {left == null ? "…" : left < 0 ? `${Math.abs(left)}d late` : `${left}d left`}
            </span>
            <Bar value={g.breach_risk ?? 0} tone={riskTone(g.breach_risk)} label="Breach risk" />
            <span className="num text-right text-[12px] text-muted">risk {pct(g.breach_risk)}</span>
          </div>
        </Section>

        {data.incident_members.length > 0 && (
          <Section
            heading={`Same issue, reported ${data.incident_members.length + 1} times`}
            aside="Each report keeps its own reference number and updates. Nothing is merged or dropped."
          >
            <ul className="divide-y divide-line border-y border-line">
              {data.incident_members.map((m) => (
                <li key={m.ref_no} className="flex items-center gap-4 py-2.5">
                  <button onClick={() => onOpen(m.ref_no)} className="u-link mono pb-0.5 text-brand-600">
                    {m.ref_no}
                  </button>
                  <Badge tone={statusTone(m.status)}>{title(m.status)}</Badge>
                  <span className="ml-auto text-[12px] text-muted">{m.locality || m.taluka}</span>
                </li>
              ))}
            </ul>
          </Section>
        )}

        <Section heading="Photos" aside="Photos are private to this department. The AI comparison is an opinion, never a decision.">
          <OfficerPhotos
            refNo={refNo}
            photos={data.photos}
            assessments={data.photo_assessments}
            aiOff={g.sensitive || g.identity_hiding}
            canAct={g.status !== "CLOSED"}
            onChanged={reload}
          />
        </Section>

        <Section heading="Similar past cases" aside="Supporting evidence, not the decision.">
          {g.evidence && g.evidence.length > 0 ? (
            <ul className="space-y-5">
              {g.evidence.map((e) => (
                <li key={e.grievance_id} className="border-l border-line-strong pl-4">
                  <p className="text-[12px] text-muted">
                    <span className="mono text-ink">{e.grievance_id}</span> · <span className="num">{Math.round(e.similarity * 100)}% similar</span> ·{" "}
                    {e.subcategory}, {e.taluka}
                  </p>
                  <p className="mt-1.5 text-[14px] leading-snug">{e.complaint_text}</p>
                  {e.resolution_text && (
                    <p className="mt-1.5 text-[12px] leading-relaxed text-muted">
                      Resolved{e.resolution_days != null ? ` in ${e.resolution_days} days` : ""}: {e.resolution_text} · feedback: {e.citizen_feedback}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-[14px] text-muted">No similar cases were retrieved.</p>
          )}
        </Section>

        <Section heading="Audit trail" aside="Who did what, and why.">
          <ol className="space-y-5">
            {data.audit.map((a) => (
              <li key={a.id}>
                <div className="flex flex-wrap items-baseline gap-x-3">
                  <span className={`label !tracking-[0.1em] ${ACTOR_COLOR[a.actor] ?? "text-muted"}`}>{a.actor.replace("_", " ")}</span>
                  <span className="text-[14px]">{a.action.replace(/_/g, " ")}</span>
                  {a.policy_rule && <span className="mono text-muted">{a.policy_rule}</span>}
                  <span className="num ml-auto text-[11px] text-muted">{fmtTime(a.timestamp)}</span>
                </div>
                {(a.model || a.confidence != null) && (
                  <p className="mt-0.5 text-[12px] text-muted">
                    model {a.model ?? "n/a"} · confidence {pct(a.confidence)}
                    {a.actor_id ? ` · ${a.actor_id}` : ""}
                  </p>
                )}
                {a.reasoning && <p className="mt-1 text-[12px] leading-relaxed">{a.reasoning}</p>}
              </li>
            ))}
          </ol>
        </Section>

        <Section heading="Messages and work orders sent">
          <ul className="space-y-2 text-[12px]">
            {data.webhooks.map((w) => (
              <li key={`w${w.id}`}>
                <span className="text-muted">{w.direction === "OUT" ? "Work order" : "Callback"}</span> · {w.event} to {w.mock_webhook_id} · {w.delivery_status}
              </li>
            ))}
            {data.notifications.map((n) => (
              <li key={`n${n.id}`}>
                <span className="text-muted">{n.channel.toLowerCase()}, simulated</span> · {n.message}
              </li>
            ))}
            {data.webhooks.length + data.notifications.length === 0 && <li className="text-muted">None yet.</li>}
          </ul>
        </Section>
      </div>
    </aside>
  );
}
