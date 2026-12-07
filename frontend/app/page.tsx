import Link from "next/link";
import { PhoneLine } from "@/components/home/Helpline";
import { TrackCard } from "@/components/home/TrackCard";
import { Arrow, Phone } from "@/components/icons";

const delay = (ms: number) => ({ "--d": `${ms}ms` }) as React.CSSProperties;

/** Devanagari numerals, as on a printed Marathi form. */
const DEVA = ["१", "२", "३", "४"];

const JOURNEY = [
  {
    title: "You tell us",
    who: "You",
    body: "Type it, say it, or call. In Marathi, Hindi or English, in your own words. You read the summary and confirm before anything is filed.",
  },
  {
    title: "LokSetu reads it",
    who: "AI assistant",
    body: "It finds the category, the taluka and how urgent it is, and checks 800 past cases for how similar ones were solved.",
  },
  {
    title: "The right office acts",
    who: "Department",
    body: "Routed by the district's own rules. Anything sensitive goes straight to an officer. Deadlines are watched, and a supervisor is warned before one slips.",
  },
  {
    title: "You say if it's fixed",
    who: "You",
    body: "A case closes only when you confirm it is solved. If it isn't, one tap reopens it and sends it up the line.",
  },
];

const DOORS = [
  {
    href: "/citizen",
    deva: "नागरिक",
    title: "Citizens",
    body: "Sign in with Google, file a complaint by voice or text, and follow every step and who took it.",
    cta: "File a complaint",
    accent: "border-t-haldi",
  },
  {
    href: "/officer/login",
    deva: "अधिकारी",
    title: "Department officers",
    body: "Your department's queue, most urgent first, with the AI's reasoning, the rule it applied and the past cases it leaned on.",
    cta: "Officer sign-in",
    accent: "border-t-brand-600",
  },
  {
    href: "/supervisor/login",
    deva: "पर्यवेक्षक",
    title: "District supervisors",
    body: "A taluka map of where complaints gather, which offices are falling behind, and warnings before a deadline is missed.",
    cta: "Supervisor sign-in",
    accent: "border-t-moss",
  },
];

const CHARTER = [
  {
    t: "A person decides what matters most.",
    d: "Harassment, child safety, threats and exposed live wires go to an officer. The AI is never allowed to close or reject them, and the server enforces it.",
  },
  {
    t: "Nothing happens off the record.",
    d: "Every action the AI takes is written down with the model, its confidence and its reason, next to every action a person takes.",
  },
  {
    t: "Nobody gets merged away.",
    d: "When ten people report the same broken pipe, it is fixed once, but each person keeps their own complaint number and gets their own updates.",
  },
  {
    t: "A guess is called a guess.",
    d: "Deadline warnings and AI summaries are labelled as estimates. When the AI is unsure, a person looks at it.",
  },
];

/** The hero's paper slip: a sample complaint and its stamps, then the tracking form below a tear line. */
function Slip() {
  return (
    <div className="rise relative mx-auto w-full max-w-[440px] rotate-[1.2deg]" style={delay(220)}>
      <div className="rounded-t-[10px] border border-b-0 border-line-strong bg-paper px-7 pb-6 pt-6 shadow-[0_24px_40px_-30px_rgba(31,27,22,0.6)]">
        <div className="flex items-baseline justify-between gap-4">
          <p className="display text-[20px]">तक्रार पावती</p>
          <p className="label">Sample slip</p>
        </div>
        <p className="mono mt-1 text-muted">LS-2026-000042 · Ardhapur</p>

        <p className="mt-5 border-l-2 border-haldi pl-3 text-[15px] italic leading-snug text-ink/85">
          “मुख्य रस्त्यावर बस स्टँडजवळ मोठा खड्डा पडला आहे, रोज गाड्या घसरतात.”
        </p>
        <p className="mt-1.5 pl-3.5 text-[13px] text-muted">A big pothole near the bus stand on the main road.</p>

        <ol className="mt-6 space-y-3 text-[14px]">
          {[
            ["Filed by voice", "You", "12 Nov, 09:14"],
            ["Sent to Public Works", "AI assistant", "12 Nov, 09:14"],
            ["Pothole filled", "Department", "15 Nov, 17:40"],
          ].map(([what, who, when]) => (
            <li key={what} className="flex items-baseline gap-3">
              <span aria-hidden className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-brand-600" />
              <span className="flex-1">
                <span className="font-semibold">{what}</span> <span className="text-muted">· {who}</span>
              </span>
              <span className="mono text-muted">{when}</span>
            </li>
          ))}
        </ol>

        <div className="relative mt-4 h-14">
          <span className="stamp absolute right-1 top-1 rotate-[-8deg] !border-2 !px-3 !py-1 !text-[13px] text-moss opacity-90">
            Confirmed solved
          </span>
        </div>
      </div>
      <div aria-hidden className="perforated border-x border-line-strong bg-paper" />
      <div className="rounded-b-[10px] border border-t-0 border-line-strong bg-paper px-7 pb-7 pt-4 shadow-[0_24px_40px_-30px_rgba(31,27,22,0.6)]">
        <TrackCard />
      </div>
    </div>
  );
}

export default function Home() {
  return (
    <div className="mx-auto max-w-[1240px] px-6 pb-6 pt-10 sm:px-10 sm:pt-14">
      {/* ---------------------------------------------------------------- hero */}
      <section className="grid items-center gap-14 xl:grid-cols-[1.25fr_0.9fr]">
        <div>
          <p className="rise label flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="text-brand-600">नांदेड जिल्हा</span>
            <span aria-hidden className="h-px w-6 bg-line-strong" />
            <span>16 talukas</span>
            <span aria-hidden className="h-px w-6 bg-line-strong" />
            <span>Marathi · हिंदी · English</span>
          </p>
          <h1 className="display rise mt-6 max-w-[15ch] text-[clamp(2.9rem,6vw,4.8rem)]" style={delay(100)}>
            Every complaint deserves an <span className="marker">answer</span>.
          </h1>
          <p className="display rise mt-4 text-[clamp(1.3rem,2.2vw,1.75rem)] text-ink/60" style={delay(180)}>
            प्रत्येक तक्रारीला उत्तर मिळायलाच हवं.
          </p>
          <p className="rise mt-7 max-w-[54ch] text-[18px] leading-relaxed text-ink/80" style={delay(260)}>
            Tell us what&apos;s wrong in your own words, typed, spoken or over an ordinary phone call. LokSetu takes it to the right office, keeps it moving, and never lets a machine decide a sensitive case.
          </p>
          <div className="rise mt-9 flex flex-wrap items-center gap-3" style={delay(340)}>
            <Link
              href="/citizen"
              className="slow inline-flex items-center gap-2 rounded-md bg-brand-600 px-7 py-3.5 text-[16px] font-semibold text-paper shadow-[0_2px_0_var(--color-brand-900)] hover:bg-brand-700"
            >
              File a complaint <Arrow size={16} />
            </Link>
            <Link href="/track" className="slow rounded-md border border-ink/25 px-6 py-3.5 text-[16px] font-semibold hover:border-brand-600 hover:text-brand-600">
              Track a complaint
            </Link>
            <a href="#phone-line" className="u-link ml-2 inline-flex items-center gap-2 pb-0.5 text-[15px] font-semibold text-ink/70 hover:text-ink">
              <Phone size={16} /> No smartphone? Call instead
            </a>
          </div>
        </div>
        <Slip />
      </section>

      {/* ---------------------------------------------------------------- phone line, its own block */}
      <PhoneLine />

      {/* ---------------------------------------------------------------- the journey */}
      <section className="mt-20" aria-labelledby="journey-title">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="label">प्रवास · The journey</p>
            <h2 id="journey-title" className="display mt-3 text-[clamp(1.9rem,3.4vw,2.6rem)]">
              How a complaint travels
            </h2>
          </div>
          <p className="max-w-[40ch] text-[15px] text-muted">Four stops. You are at the first and the last one.</p>
        </div>
        <ol className="relative mt-10 grid gap-10 md:grid-cols-4 md:gap-6">
          <span aria-hidden className="absolute left-[22px] right-[22px] top-[22px] hidden border-t-2 border-dashed border-line-strong md:block" />
          {JOURNEY.map((s, i) => (
            <li key={s.title} className="rise relative" style={delay(120 * i)}>
              <span
                className={`display relative grid h-11 w-11 place-items-center rounded-full border-2 pt-1 text-[22px] leading-none ${
                  s.who === "You" ? "border-haldi bg-haldi text-ink" : "border-brand-600 bg-paper text-brand-600"
                }`}
              >
                {DEVA[i]}
              </span>
              <p className="mono mt-5 text-muted">{s.who}</p>
              <p className="display mt-1 text-[22px]">{s.title}</p>
              <p className="mt-2 text-[15px] leading-relaxed text-ink/75">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* ---------------------------------------------------------------- three doors */}
      <section className="mt-20" aria-labelledby="doors-title">
        <p className="label">प्रवेश · Ways in</p>
        <h2 id="doors-title" className="display mt-3 text-[clamp(1.9rem,3.4vw,2.6rem)]">
          One desk, three doors
        </h2>
        <ul className="mt-8 grid gap-5 md:grid-cols-3">
          {DOORS.map((d, i) => (
            <li key={d.href} className="rise" style={delay(100 * i)}>
              <Link
                href={d.href}
                className={`group slow flex h-full flex-col rounded-[10px] border border-line-strong border-t-4 bg-paper p-6 shadow-card hover:-translate-y-0.5 ${d.accent}`}
              >
                <span className="display text-[30px] leading-none text-ink/85">{d.deva}</span>
                <span className="mt-2 text-[17px] font-bold">{d.title}</span>
                <span className="mt-2 flex-1 text-[15px] leading-relaxed text-ink/70">{d.body}</span>
                <span className="mt-6 inline-flex items-center gap-2 text-[15px] font-semibold text-brand-600">
                  {d.cta}
                  <span className="slow group-hover:translate-x-1">
                    <Arrow size={16} />
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {/* ---------------------------------------------------------------- the charter */}
      <section className="mt-20 grid gap-10 rounded-2xl border border-line-strong bg-paper/60 p-7 sm:p-10 lg:grid-cols-[0.8fr_1.2fr]" aria-labelledby="charter-title">
        <div>
          <p className="label">आमची हमी · Our promise</p>
          <h2 id="charter-title" className="display mt-3 text-[clamp(1.9rem,3.4vw,2.6rem)]">
            A citizen&apos;s charter, in four lines
          </h2>
          <div className="mt-8 inline-flex rotate-[-6deg] flex-col items-center rounded-full border-[3px] border-double border-verm/70 px-7 py-5 text-verm/85">
            <span className="display text-[22px] leading-none">जनतेची सनद</span>
            <span className="mt-1.5 text-[10.5px] font-bold uppercase tracking-[0.2em]">LokSetu · Nanded</span>
          </div>
        </div>
        <ol className="divide-y divide-line-strong border-y border-line-strong">
          {CHARTER.map((c, i) => (
            <li key={c.t} className="flex gap-5 py-5">
              <span className="display w-8 shrink-0 text-[30px] leading-none text-brand-600">{DEVA[i]}</span>
              <span>
                <span className="block text-[17px] font-bold">{c.t}</span>
                <span className="mt-1 block text-[15px] leading-relaxed text-ink/70">{c.d}</span>
              </span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
