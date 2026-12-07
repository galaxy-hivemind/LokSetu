"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, API_URL } from "@/lib/api";
import { Logo, Phone } from "@/components/icons";
import { ErrorNote } from "@/components/ui";

/** What the phone line tells the page to do next (the server turns its call script into this). */
type Item =
  | { type: "play"; url: string }
  | { type: "say"; text: string }
  | { type: "gather"; action: string; digits: number; timeout: number; items: Item[] }
  | { type: "record"; action: string; max_seconds: number }
  | { type: "redirect"; action: string }
  | { type: "hangup" };
interface StepOut {
  call_sid?: string | null;
  items: Item[];
}
/** LokSetu calling this phone back, e.g. to say the work on a complaint is finished. */
interface IncomingCall {
  id: number;
  ref_no: string;
  department: string;
  /** WORK_DONE: the department says the work is finished. CLOSED: an officer closed the case. */
  purpose: "WORK_DONE" | "CLOSED";
}

type Phase = "idle" | "dialling" | "listening" | "keys" | "recording" | "working" | "ended";

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"];
const SUB: Record<string, string> = { "2": "ABC", "3": "DEF", "4": "GHI", "5": "JKL", "6": "MNO", "7": "PQRS", "8": "TUV", "9": "WXYZ" };

/** The words a prompt speaks are in its link, so the screen can show them as captions. */
function captionOf(url: string): string {
  try {
    return new URL(url, API_URL).searchParams.get("t") ?? "";
  } catch {
    return "";
  }
}

function beep() {
  try {
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    osc.frequency.value = 880;
    osc.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.25);
    osc.onended = () => void ctx.close();
  } catch {
    /* a missing beep does not matter */
  }
}

/** Like the phone line: stop once the caller has spoken and then been quiet for a few seconds. */
function stopOnSilence(stream: MediaStream, stop: () => void): () => void {
  let ctx: AudioContext | null = null;
  let timer: ReturnType<typeof setInterval> | undefined;
  try {
    ctx = new AudioContext();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const data = new Uint8Array(analyser.fftSize);
    let spoke = false;
    let quietSince = Date.now();
    timer = setInterval(() => {
      analyser.getByteTimeDomainData(data);
      const level = Math.max(...data.map((v) => Math.abs(v - 128))) / 128;
      if (level > 0.08) {
        spoke = true;
        quietSince = Date.now();
      } else if (spoke && Date.now() - quietSince > 3500) stop();
    }, 200);
  } catch {
    /* no silence detection: the # key and the Done button still work */
  }
  return () => {
    clearInterval(timer);
    void ctx?.close();
  };
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** This browser's stand-in for a phone number, so LokSetu can call the same phone back. */
function deviceId(): string {
  const key = "loksetu-phone-device";
  try {
    let id = localStorage.getItem(key);
    if (!id || !/^[a-f0-9]{32}$/.test(id)) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
      localStorage.setItem(key, id);
    }
    return id;
  } catch {
    return "";
  }
}

function form(fields: Record<string, string>): FormData {
  const f = new FormData();
  for (const [k, v] of Object.entries(fields)) if (v) f.append(k, v);
  return f;
}

/** A two-tone ring, repeated until stopped. */
function ringTone(): () => void {
  let ctx: AudioContext | null = null;
  let timer: ReturnType<typeof setInterval> | undefined;
  try {
    ctx = new AudioContext();
    const c = ctx;
    const burst = () => {
      for (const [at, f] of [[0, 440], [0.4, 480]] as const) {
        const osc = c.createOscillator();
        const gain = c.createGain();
        gain.gain.value = 0.08;
        osc.frequency.value = f;
        osc.connect(gain).connect(c.destination);
        osc.start(c.currentTime + at);
        osc.stop(c.currentTime + at + 0.35);
      }
    };
    burst();
    timer = setInterval(burst, 2000);
  } catch {
    /* no sound: the screen still shows the call */
  }
  return () => {
    clearInterval(timer);
    void ctx?.close();
  };
}

/**
 * A phone in the browser that calls the same phone line a real number would: same menu, same
 * Marathi/Hindi/English voice, same intake and safety rules. For people who have no number to dial.
 */
export function PhoneSim() {
  const [phase, setPhase] = useState<Phase>("idle");
  const [caption, setCaption] = useState("");
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [ringing, setRinging] = useState<IncomingCall | null>(null);

  const gen = useRef(0); // bumped on hang up, so old steps stop
  const sid = useRef("");
  const audio = useRef<HTMLAudioElement | null>(null);
  const stopAudio = useRef<(() => void) | null>(null);
  const gather = useRef<{ need: number; buf: string; onKey: () => void } | null>(null);
  const stopRecording = useRef<(() => void) | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);

  const hangUp = useCallback((end: Phase = "idle") => {
    gen.current += 1;
    stopAudio.current?.();
    gather.current = null;
    stopRecording.current?.();
    recorder.current?.stream.getTracks().forEach((t) => t.stop());
    recorder.current = null;
    setPhase(end);
  }, []);

  useEffect(() => () => hangUp(), [hangUp]);

  useEffect(() => {
    if (phase === "idle" || phase === "ended") return;
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [phase]);

  /** Plays one prompt; resolves when it ends, fails, or is cut short by a key press or hang up. */
  const play = useCallback(
    (url: string, g: number) =>
      new Promise<void>((resolve) => {
        if (g !== gen.current) return resolve();
        setCaption(captionOf(url));
        const el = new Audio(`${API_URL}${url}`);
        audio.current = el;
        const done = () => {
          stopAudio.current = null;
          resolve();
        };
        stopAudio.current = () => {
          el.pause();
          done();
        };
        el.onended = done;
        el.onerror = done; // no sound (for example the speech service is busy): the caption remains
        el.play().catch(done);
      }),
    [],
  );

  const post = useCallback(async (action: string, fields: Record<string, string | Blob> = {}): Promise<StepOut> => {
    const body = new FormData();
    body.append("call_sid", sid.current);
    body.append("action", action);
    const device = deviceId();
    if (device) body.append("device", device);
    for (const [k, v] of Object.entries(fields)) {
      if (typeof v === "string") body.append(k, v);
      else body.append(k, v, "call.webm");
    }
    return api<StepOut>("/telephony/sim/step", { method: "POST", form: body });
  }, []);

  const record = useCallback(
    async (maxSeconds: number, g: number): Promise<{ blob: Blob; seconds: number } | null> => {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (g !== gen.current) {
        stream.getTracks().forEach((t) => t.stop());
        return null;
      }
      const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported(m));
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      recorder.current = rec;
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      const started = Date.now();
      const stopped = new Promise<void>((res) => {
        rec.onstop = () => res();
      });
      beep();
      await sleep(300);
      rec.start();
      setPhase("recording");
      const timer = setTimeout(() => rec.state === "recording" && rec.stop(), maxSeconds * 1000);
      stopRecording.current = () => rec.state === "recording" && rec.stop();
      const quiet = stopOnSilence(stream, () => rec.state === "recording" && rec.stop());
      await stopped;
      quiet();
      clearTimeout(timer);
      stopRecording.current = null;
      stream.getTracks().forEach((t) => t.stop());
      recorder.current = null;
      if (g !== gen.current) return null;
      return { blob: new Blob(chunks, { type: rec.mimeType || "audio/webm" }), seconds: Math.max(1, Math.round((Date.now() - started) / 1000)) };
    },
    [],
  );

  /** Follows the line's script one instruction at a time, like a phone would. */
  const exec = useCallback(
    async (items: Item[], g: number): Promise<Item[] | null> => {
      for (const it of items) {
        if (g !== gen.current) return null;
        if (it.type === "play") {
          setPhase("listening");
          await play(it.url, g);
        } else if (it.type === "say") {
          setCaption(it.text);
        } else if (it.type === "hangup") {
          if (g === gen.current) hangUp("ended");
          return null;
        } else if (it.type === "redirect") {
          setPhase("working");
          return (await post(it.action)).items;
        } else if (it.type === "gather") {
          const digits = await new Promise<string>((resolve) => {
            let timer: ReturnType<typeof setTimeout> | undefined;
            const arm = () => {
              clearTimeout(timer);
              timer = setTimeout(() => resolve(gather.current?.buf ?? ""), it.timeout * 1000);
            };
            gather.current = {
              need: it.digits,
              buf: "",
              onKey: () => {
                const cur = gather.current;
                if (!cur) return;
                stopAudio.current?.(); // pressing a key cuts the prompt short, as on a phone
                if (cur.buf.length >= cur.need) {
                  clearTimeout(timer);
                  resolve(cur.buf);
                } else arm();
              },
            };
            setPhase("keys");
            void (async () => {
              for (const sub of it.items) if (sub.type === "play" && gather.current?.buf === "") await play(sub.url, g);
              if (g === gen.current && gather.current) arm();
            })();
          });
          gather.current = null;
          setTyped("");
          if (g !== gen.current) return null;
          if (digits) {
            setPhase("working");
            return (await post(it.action, { digits })).items;
          }
        } else if (it.type === "record") {
          const got = await record(it.max_seconds, g);
          if (!got) return null;
          setPhase("working");
          return (await post(it.action, { audio: got.blob, duration: String(got.seconds) })).items;
        }
      }
      return null;
    },
    [play, post, record, hangUp],
  );

  const run = useCallback(
    async (items: Item[], g: number) => {
      let next: Item[] | null = items;
      while (next && g === gen.current) next = await exec(next, g);
    },
    [exec],
  );

  // While the phone is not in a call, check now and then whether LokSetu is calling it.
  const idle = phase === "idle" || phase === "ended";
  useEffect(() => {
    if (!idle || ringing) return;
    const device = deviceId();
    if (!device) return;
    let stop = false;
    const check = () =>
      api<{ call: IncomingCall | null }>("/telephony/sim/incoming", { method: "POST", form: form({ device }) })
        .then((r) => !stop && r.call && setRinging(r.call))
        .catch(() => undefined);
    void check();
    const t = setInterval(check, 6000);
    return () => {
      stop = true;
      clearInterval(t);
    };
  }, [idle, ringing]);

  useEffect(() => (ringing ? ringTone() : undefined), [ringing]);

  /** Starts a call: dialling the helpline, or picking up LokSetu's call. */
  async function connect(path: string, fields: Record<string, string>) {
    setError(null);
    setCaption("");
    setTyped("");
    setSeconds(0);
    setPhase("dialling");
    const g = ++gen.current;
    try {
      const out = await api<StepOut>(path, { method: "POST", form: form({ device: deviceId(), ...fields }) });
      sid.current = out.call_sid ?? "";
      await run(out.items, g);
    } catch (e) {
      if (g !== gen.current) return;
      const m = e instanceof DOMException && e.name === "NotAllowedError" ? "The microphone is blocked. Allow it for this site, then call again." : (e as Error).message;
      hangUp("idle");
      setError(m);
    }
  }

  const dial = () => connect("/telephony/sim/start", {});

  function pickUp() {
    if (!ringing) return;
    const id = String(ringing.id);
    setRinging(null);
    void connect("/telephony/sim/answer", { call_id: id });
  }

  function decline() {
    if (!ringing) return;
    const id = String(ringing.id);
    setRinging(null);
    void api("/telephony/sim/answer", { method: "POST", form: form({ call_id: id, device: deviceId(), decline: "true" }) }).catch(() => undefined);
  }

  function press(key: string) {
    if (phase === "recording" && key === "#") return stopRecording.current?.();
    const cur = gather.current;
    if (!cur || !/^[0-9]$/.test(key)) return;
    if (cur.buf.length >= cur.need) return;
    cur.buf += key;
    setTyped(cur.buf);
    cur.onKey();
  }

  // Number keys and # on a computer keyboard work too.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
      if (/^[0-9#]$/.test(e.key)) press(e.key);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const live = phase !== "idle" && phase !== "ended";
  const status: Record<Phase, string> = {
    idle: "Ready to call",
    dialling: "Calling…",
    listening: "Listen to the assistant",
    keys: "Press a number key",
    recording: "Speak now. Press # when you are done",
    working: "One moment…",
    ended: "Call ended",
  };
  const mm = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

  return (
    <div className="mx-auto grid max-w-[1100px] gap-10 px-6 pb-10 pt-8 sm:px-10 sm:pt-12 lg:grid-cols-[1fr_360px]">
      <div>
        <p className="inline-flex items-center gap-2 rounded-full bg-brand-100 px-4 py-2 text-[13px] font-semibold text-brand-600">
          <Phone size={16} /> Phone line · browser demo
        </p>
        <h1 className="display mt-5 text-[clamp(2.2rem,5vw,3.4rem)]">Call LokSetu, without a phone number.</h1>
        <p className="mt-4 max-w-[52ch] text-[17px] leading-relaxed text-muted">
          Villagers with an ordinary phone dial a number and talk to a voice assistant. This page is that same phone line, opened in your browser so you can try it right now.
        </p>
        <ol className="mt-6 max-w-[56ch] space-y-3 text-[15px]">
          {[
            "Press the green button to call. Allow the microphone when asked.",
            "Press 1 for Marathi, 2 for Hindi or 3 for English.",
            "Press 1 to file a complaint, then describe the problem in your language. Press # when you finish, or just stop talking.",
            "Listen to what the assistant understood. Press 1 to submit, or 2 to say it again.",
            "Write down the complaint number and secret code it reads out. Press 2 at the first menu to check on a complaint later.",
            "Keep this page open. When an officer marks the work finished or closes the case, LokSetu calls this phone back: answer, then press 1 if the problem is solved or 2 if it is not.",
          ].map((t, i) => (
            <li key={i} className="flex gap-3">
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-brand-600 text-[12px] font-bold text-white">{i + 1}</span>
              <span>{t}</span>
            </li>
          ))}
        </ol>
        <p className="mt-6 max-w-[56ch] rounded-xl bg-ochre-bg px-4 py-3 text-[13px] text-ochre">
          Demo only: no real phone network is involved, and the case goes to the live department queue like any other. A sensitive complaint is still held for a person. Do not share real personal details.
        </p>
      </div>

      <div className="mx-auto w-full max-w-[340px]">
        <div className="rounded-[40px] border-[6px] border-ink bg-ink p-4 shadow-[0_30px_60px_-30px_rgba(31,27,22,0.6)]">
          <div className="rounded-[26px] bg-canvas p-4" aria-live="polite">
            <div className="flex items-baseline justify-between text-[12px] text-muted">
              <span className="flex items-center gap-1.5">
                <Logo size={15} /> LokSetu helpline
              </span>
              <span>{live ? mm : ""}</span>
            </div>
            {ringing && !live ? (
              <div data-testid="incoming">
                <p className="mt-3 text-[15px] font-bold">Incoming call · LokSetu</p>
                <p className="mt-2 min-h-[96px] text-[14px] leading-snug text-muted">
                  About your complaint <span className="mono font-semibold text-ink">{ringing.ref_no}</span>
                  {ringing.department ? ` with ${ringing.department}` : ""}.{" "}
                  {ringing.purpose === "CLOSED" ? "The officer has closed it as resolved." : "The department says the work is finished."}
                </p>
              </div>
            ) : (
              <>
                <p className="mt-3 text-[15px] font-bold">{status[phase]}</p>
                <p className="mt-2 min-h-[96px] text-[14px] leading-snug text-muted" data-testid="caption">
                  {caption || (phase === "idle" ? "Captions of what the assistant says appear here." : "")}
                </p>
              </>
            )}
            <p className="mt-1 h-7 text-[22px] font-bold tracking-[0.25em]" aria-label="Keys you pressed">
              {typed}
            </p>
          </div>

          <div className="mt-4 grid grid-cols-3 gap-2.5">
            {KEYS.map((k) => (
              <button
                key={k}
                type="button"
                disabled={!live}
                onClick={() => press(k)}
                aria-label={`Key ${k}`}
                className="slow rounded-2xl bg-white/10 py-2.5 text-white enabled:hover:bg-white/20 disabled:opacity-40"
              >
                <span className="block text-[20px] font-bold leading-none">{k}</span>
                <span className="block h-3 text-[9px] tracking-widest text-white/60">{SUB[k] ?? ""}</span>
              </button>
            ))}
          </div>

          <div className="mt-4 flex justify-center">
            {live ? (
              <button
                type="button"
                onClick={() => hangUp("ended")}
                aria-label="Hang up"
                className="slow grid h-16 w-16 place-items-center rounded-full bg-[#b8391f] text-white hover:bg-[#962e18]"
              >
                <span className="rotate-[135deg]">
                  <Phone size={26} />
                </span>
              </button>
            ) : ringing ? (
              <div className="flex gap-10">
                <button
                  type="button"
                  onClick={decline}
                  aria-label="Decline the call"
                  className="slow grid h-16 w-16 place-items-center rounded-full bg-verm text-white hover:brightness-90"
                >
                  <span className="rotate-[135deg]">
                    <Phone size={26} />
                  </span>
                </button>
                <button
                  type="button"
                  onClick={pickUp}
                  aria-label="Answer the call"
                  className="ring-pulse slow grid h-16 w-16 place-items-center rounded-full bg-moss text-white hover:brightness-90"
                >
                  <Phone size={26} />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => void dial()}
                aria-label="Call the helpline"
                className="slow grid h-16 w-16 place-items-center rounded-full bg-[#2f6b45] text-white hover:bg-[#24573a]"
              >
                <Phone size={26} />
              </button>
            )}
          </div>
        </div>
        {phase === "recording" && (
          <button type="button" onClick={() => stopRecording.current?.()} className="slow mt-4 w-full rounded-full bg-brand-600 py-3 font-bold text-white hover:bg-brand-700">
            Done speaking (#)
          </button>
        )}
        <div className="mt-3">
          <ErrorNote message={error} />
        </div>
      </div>
    </div>
  );
}
