"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { fmtDate, fmtTime } from "@/lib/format";
import { T } from "@/lib/i18n";
import type { Lang, Timeline } from "@/lib/types";
import { Badge, Button, ErrorNote, inputCls, statusTone } from "@/components/ui";
import { Arrow } from "@/components/icons";
import { CitizenPhotos } from "@/components/Photos";

const delay = (ms: number) => ({ "--d": `${ms}ms` }) as React.CSSProperties;

export function Track({ lang, initialRef, initialCode }: { lang: Lang; initialRef?: string; initialCode?: string }) {
  const t = T[lang];
  const [refNo, setRefNo] = useState(initialRef ?? "");
  const [code, setCode] = useState(initialCode ?? "");
  const [data, setData] = useState<Timeline | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [disputing, setDisputing] = useState(false);

  // Opened from the confirmation card: show that complaint straight away.
  useEffect(() => {
    if (!initialRef || !initialCode) return;
    api<Timeline>(`/grievances/${encodeURIComponent(initialRef)}/timeline?code=${encodeURIComponent(initialCode)}`)
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, [initialRef, initialCode]);

  async function load(ref = refNo, accessCode = code) {
    const clean = ref.trim().toUpperCase();
    const cleanCode = accessCode.trim().toUpperCase();
    if (!clean || !cleanCode) return;
    setBusy(true);
    setError(null);
    try {
      const found = await api<Timeline>(`/grievances/${encodeURIComponent(clean)}/timeline?code=${encodeURIComponent(cleanCode)}`);
      setData(found);
      setRefNo(found.ref_no); // "000042" typed: show the full number it matched
    } catch (e) {
      setData(null);
      setError(e instanceof ApiError && e.status === 404 ? t.notFound : (e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function respond(kind: "confirm" | "dispute") {
    if (!data) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/grievances/${data.ref_no}/${kind}`, {
        method: "POST",
        body: { code: code.trim().toUpperCase(), note: kind === "dispute" ? reason : null },
      });
      setDisputing(false);
      setReason("");
      await load(data.ref_no, code);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="rise">
      <h2 className="display text-[clamp(1.8rem,4vw,2.6rem)]">{t.trackTitle}</h2>
      <form
        className="card mt-6 flex flex-wrap items-end gap-5 p-5 sm:p-6"
        onSubmit={(e) => {
          e.preventDefault();
          void load();
        }}
      >
        <div className="flex-1">
          <label className="label block" htmlFor="track-ref">
            {t.refNo}
          </label>
          <input
            id="track-ref"
            className={`${inputCls} mono text-[15px]`}
            value={refNo}
            onChange={(e) => setRefNo(e.target.value)}
            placeholder={t.trackPlaceholder}
          />
        </div>
        <div className="w-36">
          <label className="label block" htmlFor="track-code">
            {t.accessCode}
          </label>
          <input
            id="track-code"
            className={`${inputCls} mono text-[15px] uppercase`}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder={t.accessCodePlaceholder}
            maxLength={12}
            autoComplete="off"
          />
        </div>
        <Button type="submit" disabled={busy || !refNo.trim() || !code.trim()}>
          {t.trackBtn} <Arrow size={15} />
        </Button>
      </form>
      <div className="mt-4">
        <ErrorNote message={error} />
      </div>

      {data && (
        <div className="mt-12 space-y-10">
          <div className="card rise p-6 sm:p-8">
            <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
              <p className="figure text-[clamp(1.8rem,4vw,2.8rem)]">{data.ref_no}</p>
              <Badge tone={statusTone(data.status)}>{t.statusName[data.status] ?? data.status}</Badge>
              <button
                className="slow ml-auto rounded-lg px-3 py-1.5 text-[12px] font-semibold text-brand-600 hover:bg-brand-100"
                onClick={() => void load(data.ref_no, code)}
                disabled={busy}
              >
                {t.refresh}
              </button>
            </div>
            <dl className="mt-6 grid gap-x-8 gap-y-4 sm:grid-cols-2">
              <div>
                <dt className="label">{t.department}</dt>
                <dd className="mt-1 text-[16px]">{data.department}</dd>
              </div>
              <div>
                <dt className="label">{t.expected}</dt>
                <dd className="mt-1 text-[16px]">{fmtDate(data.sla_due_at)}</dd>
              </div>
            </dl>
          </div>

          {data.human_review && <p className="rounded-xl bg-ochre-bg px-4 py-3 text-[15px] font-medium text-ochre">{t.humanReview}</p>}

          {data.awaiting_citizen && (
            <div className="card rise !bg-steel-bg/50 p-6">
              <p className="display text-[22px]">{t.awaiting}</p>
              {disputing ? (
                <div className="mt-4 space-y-4">
                  <div>
                    <label className="label block" htmlFor="dispute-reason">
                      {t.disputeReason}
                    </label>
                    <textarea id="dispute-reason" className={inputCls} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
                  </div>
                  <div className="flex gap-3">
                    <Button variant="danger" disabled={busy || !reason.trim()} onClick={() => void respond("dispute")}>
                      {t.sendDispute}
                    </Button>
                    <Button variant="secondary" onClick={() => setDisputing(false)}>
                      ×
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="mt-5 flex flex-wrap gap-3">
                  <Button disabled={busy} onClick={() => void respond("confirm")}>
                    {t.confirmRes}
                  </Button>
                  <Button variant="secondary" disabled={busy} onClick={() => setDisputing(true)}>
                    {t.disputeRes}
                  </Button>
                </div>
              )}
            </div>
          )}

          <CitizenPhotos lang={lang} refNo={data.ref_no} code={code.trim().toUpperCase()} />

          <div className="card p-6 sm:p-8">
            <h3 className="text-[16px] font-bold">{t.progress}</h3>
            <ol className="mt-6 ml-[6px] border-l-2 border-brand-100">
              {data.events.map((e, i) => (
                <li key={i} className="rise relative pb-7 pl-8 last:pb-0" style={delay(300 + i * 220)}>
                  <span aria-hidden className="absolute -left-[7px] top-[5px] h-[13px] w-[13px] rounded-full border-[3px] border-white bg-brand-600 shadow-[0_0_0_1px_#26348a]" />
                  <p className="text-[16px]">{e.label}</p>
                  <p className="mt-0.5 text-[12px] text-muted">
                    {fmtTime(e.at)} · <span className={e.by === "Officer" ? "text-moss" : e.by === "AI assistant" ? "text-steel" : ""}>{t.by[e.by]}</span>
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}
    </div>
  );
}
