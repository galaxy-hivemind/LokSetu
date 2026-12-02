"use client";

import { useEffect, useRef, useState } from "react";
import { api, API_URL, TALUKAS } from "@/lib/api";
import { fmtDate, pct } from "@/lib/format";
import { LANG_LABEL, SPEECH_LANG, T } from "@/lib/i18n";
import type { Category, Draft, IntakeOut, Lang, Suggestion, SubmitOut, Urgency, VoiceOut } from "@/lib/types";
import { AiLabel, Bar, Button, ErrorNote, inputCls } from "@/components/ui";
import { CitizenPhotos } from "@/components/Photos";
import { Arrow, Check, Mic, Speaker, Stop } from "@/components/icons";

interface Msg {
  id: number;
  role: "user" | "assistant";
  text: string;
  voice?: boolean;
}

const URGENCIES: Urgency[] = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];
const delay = (ms: number) => ({ "--d": `${ms}ms` }) as React.CSSProperties;

let player: HTMLAudioElement | null = null;

function browserSpeak(text: string, lang: Lang) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = SPEECH_LANG[lang];
  window.speechSynthesis.speak(u);
}

/** Reads a reply aloud with Sarvam's natural voice; falls back to the browser's voice if that fails. */
async function speak(text: string, lang: Lang) {
  player?.pause();
  if (typeof window !== "undefined") window.speechSynthesis?.cancel();
  try {
    const res = await fetch(`${API_URL}/agent/speak`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language: lang }),
    });
    if (!res.ok) throw new Error(String(res.status));
    const url = URL.createObjectURL(await res.blob());
    player = new Audio(url);
    player.onended = () => URL.revokeObjectURL(url);
    await player.play();
  } catch {
    browserSpeak(text, lang);
  }
}

export function Chat({
  lang,
  onLangDetected,
  onTrack,
}: {
  lang: Lang;
  onLangDetected: (l: Lang) => void;
  onTrack: (ref: string, code: string) => void;
}) {
  const t = T[lang];
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null);
  const [ready, setReady] = useState(false);
  const [name, setName] = useState("");
  const [contact, setContact] = useState("");
  const [result, setResult] = useState<SubmitOut | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [recording, setRecording] = useState(false);
  const [transcripts, setTranscripts] = useState<string[]>([]);
  const sessionRef = useRef<string | null>(null);
  const idRef = useRef(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api<Category[]>("/categories")
      .then(setCategories)
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (msgs.length || ready || result) endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs, ready, result, busy]);

  // The session id groups this conversation's traces in Langfuse. Created lazily, in a handler.
  const session = () => (sessionRef.current ??= crypto.randomUUID());
  const nextId = () => ++idRef.current;

  function applyIntake(out: IntakeOut) {
    setDraft(out.draft);
    setSuggestion(out.suggestion);
    setReady(out.ready_for_confirmation);
    setMsgs((m) => [...m, { id: nextId(), role: "assistant", text: out.reply }]);
  }

  async function send(text: string) {
    const clean = text.trim();
    if (!clean || busy) return;
    const history: Msg[] = [...msgs, { id: nextId(), role: "user", text: clean }];
    setMsgs(history);
    setInput("");
    setBusy(true);
    setError(null);
    try {
      const out = await api<IntakeOut>("/agent/intake", {
        method: "POST",
        body: {
          messages: history.map((m) => ({ role: m.role, text: m.text })),
          draft,
          session_id: session(),
          language_hint: lang,
        },
      });
      if (msgs.length === 0) onLangDetected(out.draft.language);
      applyIntake(out);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function sendVoice(blob: Blob) {
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("audio", blob, blob.type.includes("mp4") ? "voice.mp4" : "voice.webm");
      form.append("language", lang);
      form.append("session_id", session());
      const out = await api<VoiceOut>("/agent/voice", { method: "POST", form });
      setMsgs((m) => [...m, { id: nextId(), role: "user", text: out.transcript, voice: true }]);
      setTranscripts((x) => [...x, out.transcript]);
      const detected = out.detected_language;
      if (msgs.length === 0 && (detected === "hi" || detected === "mr" || detected === "en")) onLangDetected(detected);
      applyIntake(out.intake);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function toggleRecording() {
    if (recording) {
      recorderRef.current?.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported(m));
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      rec.onstop = () => {
        stream.getTracks().forEach((tr) => tr.stop());
        setRecording(false);
        void sendVoice(new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
      };
      recorderRef.current = rec;
      rec.start();
      setRecording(true);
    } catch {
      setError(t.micDenied);
    }
  }

  async function submit() {
    if (!draft?.taluka) return;
    setBusy(true);
    setError(null);
    try {
      const out = await api<SubmitOut>("/agent/submit", {
        method: "POST",
        body: {
          draft,
          original_text: msgs
            .filter((m) => m.role === "user")
            .map((m) => m.text)
            .join("\n"),
          transcript: transcripts.length ? transcripts.join("\n") : null,
          citizen_name: name.trim() || null,
          citizen_contact: contact.trim() || null,
          citizen_confirmed: true,
          session_id: session(),
        },
      });
      setResult(out);
      setReady(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setMsgs([]);
    setDraft(null);
    setSuggestion(null);
    setReady(false);
    setResult(null);
    setTranscripts([]);
    setError(null);
    sessionRef.current = null;
  }

  const patch = (p: Partial<Draft>) => setDraft((d) => (d ? { ...d, ...p } : d));
  const empty = msgs.length === 0 && !busy;

  return (
    <div>
      <div className="min-h-[46vh] space-y-9 pb-10">
        {empty ? (
          <div className="pt-4">
            <h2 className="display rise text-[clamp(2rem,4.6vw,3.1rem)]">{t.headline}</h2>
            <div className="rise mt-10 flex items-center gap-6" style={delay(300)}>
              <button
                onClick={() => void toggleRecording()}
                aria-label={t.mic}
                className="breathe slow relative grid h-20 w-20 shrink-0 place-items-center rounded-full bg-brand-600 text-white shadow-[0_16px_32px_-12px_rgba(36,71,201,0.9)] hover:bg-brand-700"
              >
                <Mic size={28} />
              </button>
              <p className="max-w-[28ch] text-[15px] text-muted">{t.tapToSpeak}</p>
            </div>
            <div className="mt-14">
              <p className="label rise" style={delay(600)}>
                {t.orExample}
              </p>
              <ul className="mt-3 flex flex-wrap gap-3">
                {t.examples.map((ex, i) => (
                  <li key={ex} className="rise" style={delay(750 + i * 160)}>
                    <button
                      onClick={() => void send(ex)}
                      className="group slow flex items-center gap-3 rounded-full border border-line-strong bg-white px-5 py-3 text-left text-[14px] font-semibold shadow-card hover:border-brand-500 hover:text-brand-600"
                    >
                      <span>{ex}</span>
                      <span className="slow text-brand-500 group-hover:translate-x-1">
                        <Arrow />
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        ) : (
          <>
            <Message role="assistant" text={t.greeting} lang={lang} speakLabel={t.speak} />
            {msgs.map((m) => (
              <Message key={m.id} role={m.role} text={m.text} voice={m.voice} lang={lang} speakLabel={t.speak} />
            ))}
          </>
        )}
        {busy && (
          <p className="fade label" role="status">
            {t.thinking}
          </p>
        )}

        {ready && draft && !result && (
          <DraftCard
            draft={draft}
            suggestion={suggestion}
            categories={categories}
            lang={lang}
            patch={patch}
            name={name}
            setName={setName}
            contact={contact}
            setContact={setContact}
            onSubmit={submit}
            busy={busy}
          />
        )}

        {result && <ResultCard result={result} lang={lang} onTrack={() => onTrack(result.grievance.ref_no, result.access_code)} onAnother={reset} />}
        <div ref={endRef} />
      </div>

      <div className="sticky bottom-0 -mx-1 px-1 pb-5 pt-4">
        <div className="mb-3">
          <ErrorNote message={error} />
        </div>
        {recording && (
          <p className="fade mb-3 flex items-center gap-2 text-[13px] text-verm" role="status">
            <i aria-hidden className="inline-block h-1.5 w-1.5 rounded-full bg-verm" /> {t.listening}
          </p>
        )}
        <form
          className="card flex items-end gap-3 p-3"
          onSubmit={(e) => {
            e.preventDefault();
            void send(input);
          }}
        >
          <button
            type="button"
            onClick={() => void toggleRecording()}
            disabled={busy && !recording}
            aria-label={recording ? t.micStop : t.mic}
            className={`slow relative grid h-11 w-11 shrink-0 place-items-center rounded-full border disabled:opacity-40 ${
              recording ? "breathe border-verm bg-verm text-white" : "border-brand-200 bg-brand-50 text-brand-600 hover:bg-brand-600 hover:text-white"
            }`}
          >
            {recording ? <Stop /> : <Mic />}
          </button>
          <label className="sr-only" htmlFor="chat-input">
            {t.placeholder}
          </label>
          <textarea
            id="chat-input"
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void send(input);
              }
            }}
            placeholder={t.placeholder}
            className={`${inputCls} max-h-32 resize-none !border-0 !bg-transparent !shadow-none text-[16px]`}
            disabled={!!result}
          />
          <button
            type="submit"
            disabled={busy || !input.trim() || !!result}
            className="slow flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2.5 text-[13px] font-semibold text-white hover:bg-brand-700 disabled:bg-line-strong"
          >
            {t.send} <Arrow size={15} />
          </button>
        </form>
      </div>
    </div>
  );
}

function Message({
  role,
  text,
  voice,
  lang,
  speakLabel,
}: {
  role: Msg["role"];
  text: string;
  voice?: boolean;
  lang: Lang;
  speakLabel: string;
}) {
  if (role === "user") {
    return (
      <div className="rise flex justify-end">
        <p className="max-w-[85%] rounded-2xl rounded-br-md bg-brand-600 px-5 py-3.5 text-[16px] leading-relaxed text-white shadow-[0_10px_22px_-12px_rgba(36,71,201,0.8)]">
          {voice && <Mic size={13} />}
          {voice && <span className="sr-only">voice message </span>}
          {voice ? " " : ""}
          {text}
        </p>
      </div>
    );
  }
  return (
    <div className="rise flex items-start gap-3">
      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-brand-100 text-[13px] font-extrabold text-brand-600">L</span>
      <p className="card max-w-[60ch] rounded-tl-md px-5 py-3.5 text-[16px] leading-[1.65]">
        {text}
        <button
          onClick={() => speak(text, lang)}
          className="slow ml-2 inline-block translate-y-0.5 text-muted hover:text-ink"
          aria-label={speakLabel}
          title={speakLabel}
        >
          <Speaker />
        </button>
      </p>
    </div>
  );
}

function Field({ label, id, children, hint }: { label: string; id: string; children: React.ReactNode; hint?: string }) {
  return (
    <div>
      <label htmlFor={id} className="label block">
        {label}
      </label>
      {children}
      {hint && <p className="mt-1 text-[12px] text-muted">{hint}</p>}
    </div>
  );
}

function DraftCard(props: {
  draft: Draft;
  suggestion: Suggestion | null;
  categories: Category[];
  lang: Lang;
  patch: (p: Partial<Draft>) => void;
  name: string;
  setName: (v: string) => void;
  contact: string;
  setContact: (v: string) => void;
  onSubmit: () => void;
  busy: boolean;
}) {
  const { draft, suggestion, categories, lang, patch, busy } = props;
  const t = T[lang];
  return (
    <section className="card rise p-6 sm:p-8" aria-label={t.draftTitle}>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h3 className="display text-[clamp(1.7rem,3.4vw,2.3rem)]">{t.draftTitle}</h3>
        <AiLabel />
      </div>
      <p className="mt-2 max-w-[56ch] text-[13px] text-muted">{t.draftHint}</p>
      {draft.description && (
        <blockquote className="mt-6 rounded-xl bg-brand-50 px-5 py-4 text-[17px] font-semibold leading-snug text-brand-900">
          {draft.description}
        </blockquote>
      )}
      <div className="mt-8 grid gap-x-8 gap-y-6 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <Field label={t.category} id="f-cat">
            <select
              id="f-cat"
              className={inputCls}
              value={draft.category_id ?? ""}
              onChange={(e) => patch({ category_id: e.target.value })}
            >
              {categories.map((c) => (
                <option key={c.category_id} value={c.category_id}>
                  {c.category} / {c.subcategory}
                </option>
              ))}
            </select>
          </Field>
          {suggestion && (
            <div className="mt-3 flex items-center gap-4 text-[12px] text-muted">
              <span>
                {t.aiSuggestion}: {suggestion.subcategory} · {t.confidence} {pct(suggestion.confidence)}
              </span>
              <div className="w-24">
                <Bar value={suggestion.confidence} label={`${t.confidence} ${pct(suggestion.confidence)}`} />
              </div>
            </div>
          )}
        </div>
        <Field label={t.taluka} id="f-taluka">
          <select
            id="f-taluka"
            className={inputCls}
            value={draft.taluka ?? ""}
            onChange={(e) => patch({ taluka: e.target.value || null })}
          >
            <option value="">{t.chooseTaluka}</option>
            {TALUKAS.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </Field>
        <Field label={t.locality} id="f-loc">
          <input id="f-loc" className={inputCls} value={draft.locality} onChange={(e) => patch({ locality: e.target.value })} />
        </Field>
        <Field label={t.urgency} id="f-urg">
          <select
            id="f-urg"
            className={inputCls}
            value={draft.urgency}
            onChange={(e) => patch({ urgency: e.target.value as Urgency })}
          >
            {URGENCIES.map((u) => (
              <option key={u} value={u}>
                {t.urgencyName[u]}
              </option>
            ))}
          </select>
        </Field>
        <div className="hidden sm:block" />
        <Field label={t.name} id="f-name" hint={t.optionalNote}>
          <input
            id="f-name"
            className={inputCls}
            value={props.name}
            onChange={(e) => props.setName(e.target.value)}
            autoComplete="name"
          />
        </Field>
        <Field label={t.contact} id="f-contact" hint={t.optionalNote}>
          <input
            id="f-contact"
            inputMode="tel"
            className={inputCls}
            value={props.contact}
            onChange={(e) => props.setContact(e.target.value)}
            autoComplete="tel"
          />
        </Field>
      </div>
      <Button className="mt-9 w-full py-3.5 text-[14px] sm:w-auto sm:min-w-64" onClick={props.onSubmit} disabled={busy || !draft.taluka || !draft.category_id}>
        {busy ? t.submitting : t.confirm} <Arrow size={15} />
      </Button>
    </section>
  );
}

function ResultCard({
  result,
  lang,
  onTrack,
  onAnother,
}: {
  result: SubmitOut;
  lang: Lang;
  onTrack: () => void;
  onAnother: () => void;
}) {
  const t = T[lang];
  const g = result.grievance;
  const human = result.policy.decision === "HUMAN_REVIEW";
  return (
    <section className="card rise p-6 sm:p-8" aria-label={t.registered}>
      <p className="inline-flex items-center gap-2 rounded-full bg-moss-bg px-3 py-1.5 text-[13px] font-semibold text-moss">
        <Check size={15} /> {t.registered}
      </p>
      <p className="label mt-8">{t.refNo}</p>
      <p className="figure fade mt-2 text-[clamp(2.2rem,7vw,4rem)]" style={delay(300)}>
        {g.ref_no}
      </p>
      <div className="mt-8 rounded-2xl bg-brand-50 px-5 py-4">
        <p className="label">{t.accessCode}</p>
        <div className="mt-1 flex flex-wrap items-center gap-x-6 gap-y-2">
          <p className="mono text-[28px] font-medium tracking-[0.25em]">{result.access_code}</p>
          <CopyButton text={`${g.ref_no} ${result.access_code}`} label={t.copy} done={t.copied} />
        </div>
        <p className="mt-2 max-w-[60ch] text-[13px] text-muted">{t.accessCodeKeep}</p>
      </div>
      <dl className="mt-8 grid gap-x-8 gap-y-5 border-t border-line pt-6 sm:grid-cols-2">
        <div>
          <dt className="label">{t.category}</dt>
          <dd className="mt-1 text-[16px]">{result.suggestion.subcategory}</dd>
        </div>
        <div>
          <dt className="label">{t.expected}</dt>
          <dd className="mt-1 text-[16px]">{fmtDate(g.sla_due_at)}</dd>
        </div>
      </dl>
      <p className={`mt-8 rounded-xl px-4 py-3 text-[15px] font-medium ${human ? "bg-ochre-bg text-ochre" : "bg-moss-bg text-moss"}`}>
        {human ? t.humanReview : t.routed}
      </p>
      <CitizenPhotos lang={lang} refNo={g.ref_no} code={result.access_code} />
      <div className="mt-8">
        <p className="label">{t.simulated}</p>
        <p className="mt-2 max-w-[56ch] rounded-xl bg-canvas px-4 py-3 text-[15px] leading-snug text-ink/85">{result.notification}</p>
      </div>
      <div className="mt-10 flex flex-wrap gap-3">
        <Button onClick={onTrack}>
          {t.trackThis} <Arrow size={15} />
        </Button>
        <Button variant="secondary" onClick={onAnother}>
          {t.another}
        </Button>
      </div>
    </section>
  );
}

function CopyButton({ text, label, done }: { text: string; label: string; done: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={() => {
        void navigator.clipboard?.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 2400);
      }}
      className="rounded-lg px-2 py-1 text-[12px] font-semibold text-brand-600 hover:bg-brand-100"
    >
      {copied ? done : label}
    </button>
  );
}

export { LANG_LABEL };
