import Link from "next/link";
import { Helpline } from "@/components/home/Helpline";
import { TrackCard } from "@/components/home/TrackCard";
import { Arrow, Check, Clock, Eye, Grid, Layers, List, Shield, Sparkle, Users } from "@/components/icons";
import { Tile } from "@/components/ui";

const delay = (ms: number) => ({ "--d": `${ms}ms` }) as React.CSSProperties;

const STEPS = [
  { icon: <Check size={18} />, title: "You file", body: "By voice or text, in Marathi, Hindi or English. You confirm the draft first." },
  { icon: <Sparkle size={18} />, title: "AI reviews", body: "It finds similar cases and applies the department's own rules." },
  { icon: <Users size={18} />, title: "Department acts", body: "Routed to the right team. Sensitive cases go straight to a person." },
  { icon: <Check size={18} />, title: "You confirm", body: "A case closes only when you say it is solved, or you can dispute it." },
];

const PATHS = [
  { href: "/citizen", icon: <List />, tone: "brand" as const, title: "Citizen portal", body: "Sign in with Google. Speak or type a complaint, then see every step and who did it." },
  { href: "/officer/login", icon: <Grid />, tone: "info" as const, title: "Officer portal", body: "Your department's queue, ordered by what matters, with the AI's reasoning laid open." },
  { href: "/supervisor/login", icon: <Layers />, tone: "ok" as const, title: "Supervisor portal", body: "Warnings before a deadline is missed. Bottlenecks at a glance." },
];

const PRINCIPLES = [
  { icon: <Shield />, tone: "ok" as const, t: "A person decides", d: "The AI never closes or rejects a sensitive case." },
  { icon: <Eye />, tone: "brand" as const, t: "Nothing is hidden", d: "Every AI action is recorded with its model, confidence and reasoning." },
  { icon: <Users />, tone: "info" as const, t: "Nobody is merged away", d: "Duplicate reports are grouped, yet each keeps its own reference number." },
  { icon: <Clock />, tone: "warn" as const, t: "Honest about doubt", d: "Estimates are labelled as estimates, and low confidence goes to a person." },
];

/** A bridge over water: the meaning of "setu". Decorative. */
function BridgeArt() {
  return (
    <svg viewBox="0 0 520 300" className="h-full w-full" aria-hidden>
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#dfe7ff" />
          <stop offset="1" stopColor="#f3f6ff" />
        </linearGradient>
        <linearGradient id="water" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#b9c9fb" />
          <stop offset="1" stopColor="#e6ecff" />
        </linearGradient>
      </defs>
      <circle cx="400" cy="90" r="150" fill="url(#sky)" />
      <path d="M0 215c60-16 120-16 180 0s120 16 180 0 120-16 160 0V300H0Z" fill="url(#water)" />
      <path d="M40 200c0-60 52-104 112-104s112 44 112 104" fill="none" stroke="#2447c9" strokeWidth="9" strokeLinecap="round" />
      <path d="M264 200c0-60 52-104 112-104s112 44 112 104" fill="none" stroke="#5b7bf0" strokeWidth="9" strokeLinecap="round" />
      <rect x="30" y="196" width="470" height="12" rx="6" fill="#0f1d4a" />
      {[70, 110, 152, 194, 236, 296, 336, 376, 418, 460].map((x) => (
        <rect key={x} x={x} y="120" width="3" height="76" rx="1.5" fill="#8fa6f7" opacity="0.7" />
      ))}
      <g fill="#2447c9">
        <circle cx="256" cy="62" r="8" />
        <circle cx="228" cy="74" r="6.5" fill="#5b7bf0" />
        <circle cx="284" cy="74" r="6.5" fill="#5b7bf0" />
      </g>
      <g stroke="#ffffff" strokeWidth="2" opacity="0.8" fill="none">
        <path d="M60 240h60M170 252h80M300 238h70M410 250h60" strokeLinecap="round" />
      </g>
    </svg>
  );
}

export default function Home() {
  return (
    <div className="mx-auto max-w-[1280px] px-6 pb-4 pt-8 sm:px-10 sm:pt-12">
      <section className="grid items-center gap-8 xl:grid-cols-[1.25fr_1fr]">
        <div className="relative">
          <div className="pointer-events-none absolute -right-6 top-0 hidden h-[300px] w-[520px] opacity-90 2xl:block">
            <BridgeArt />
          </div>
          <p className="rise inline-flex items-center gap-2 rounded-full bg-brand-100 px-4 py-2 text-[13px] font-semibold text-brand-600">
            <Sparkle size={16} /> AI-powered grievance redressal · Nanded district
          </p>
          <h1 className="display rise relative mt-6 max-w-[14ch] text-[clamp(2.8rem,6.4vw,4.6rem)]" style={delay(120)}>
            Your concern, <span className="text-brand-600">our priority</span>.
          </h1>
          <p className="rise relative mt-5 max-w-[46ch] text-[18px] leading-relaxed text-muted" style={delay(260)}>
            File complaints in your language, track progress and get resolutions, with a person always in charge of sensitive cases.
          </p>
          <div className="rise relative mt-8 flex flex-wrap items-center gap-3" style={delay(380)}>
            <Link
              href="/citizen"
              className="slow inline-flex items-center gap-2 rounded-full bg-brand-600 px-7 py-3.5 text-[15px] font-semibold text-white shadow-[0_14px_28px_-12px_rgba(36,71,201,0.85)] hover:bg-brand-700"
            >
              Sign in to file a complaint <Arrow size={16} />
            </Link>
            <Link href="/track" className="slow rounded-full px-5 py-3.5 text-[15px] font-semibold text-brand-600 hover:bg-brand-50">
              Track a complaint
            </Link>
          </div>
        </div>
        <TrackCard />
      </section>

      <Helpline />

      <section className="card rise mt-10 p-6 sm:p-8" style={delay(450)} aria-label="How a complaint moves">
        <ol className="grid gap-6 md:grid-cols-4">
          {STEPS.map((s, i) => (
            <li key={s.title} className="relative flex gap-4 md:flex-col md:gap-3">
              <div className="flex items-center gap-3 md:w-full">
                <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-full ${i === 0 ? "bg-brand-600 text-white" : "bg-brand-50 text-brand-600"}`}>{s.icon}</span>
                {i < STEPS.length - 1 && <span aria-hidden className="hidden h-px flex-1 bg-line-strong md:block" />}
              </div>
              <div>
                <p className="text-[15px] font-bold">{s.title}</p>
                <p className="mt-1 text-[13px] text-muted">{s.body}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-12">
        <h2 className="display rise text-[24px]" style={delay(500)}>Choose your portal</h2>
        <ul className="mt-5 grid gap-5 md:grid-cols-3">
          {PATHS.map((p, i) => (
            <li key={p.href} className="rise" style={delay(560 + i * 120)}>
              <Link href={p.href} className="card group slow flex h-full items-start gap-4 p-6 hover:-translate-y-1">
                <Tile tone={p.tone}>{p.icon}</Tile>
                <span className="min-w-0 flex-1">
                  <span className="block text-[16px] font-bold">{p.title}</span>
                  <span className="mt-1 block text-[13px] text-muted">{p.body}</span>
                </span>
                <span className="slow mt-1 text-muted group-hover:translate-x-1 group-hover:text-brand-600">
                  <Arrow size={18} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-12">
        <h2 className="display rise text-[24px]" style={delay(700)}>Our promise</h2>
        <dl className="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {PRINCIPLES.map((p, i) => (
            <div key={p.t} className="card rise flex flex-col items-start gap-4 p-6" style={delay(760 + i * 110)}>
              <Tile tone={p.tone}>{p.icon}</Tile>
              <div>
                <dt className="text-[16px] font-bold">{p.t}</dt>
                <dd className="mt-1.5 text-[13px] text-muted">{p.d}</dd>
              </div>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}
