import Link from "next/link";
import { Arrow } from "@/components/icons";

const PATHS = [
  {
    n: "01",
    href: "/citizen",
    title: "File or follow a complaint",
    body: "Speak or type in Marathi, Hindi or English. LokSetu writes the complaint, you check it, and you see every step after.",
  },
  {
    n: "02",
    href: "/officer",
    title: "Handle complaints for a department",
    body: "A queue ordered by what matters, with the AI's reasoning, the rule it applied and similar past cases laid open.",
  },
  {
    n: "03",
    href: "/supervisor",
    title: "Oversee the district",
    body: "Warnings arrive before a deadline is missed. Bottlenecks and repeated problems are visible at a glance.",
  },
];

const PRINCIPLES = [
  ["A person decides", "The AI never closes or rejects a sensitive case."],
  ["Nothing is hidden", "Every AI action is recorded with its model, confidence and reasoning."],
  ["Nobody is merged away", "Duplicate reports are grouped, yet each keeps its own reference number."],
  ["Honest about doubt", "Estimates are labelled as estimates, and low confidence goes to a person."],
];

export default function Home() {
  return (
    <div className="mx-auto max-w-[1400px] px-6 pb-8 pt-16 sm:px-10 sm:pt-24">
      <p className="label rise">Nanded district · grievance redressal</p>
      <h1 className="display rise mt-6 max-w-[16ch] text-[clamp(3rem,8.4vw,7.5rem)]" style={{ "--d": "150ms" } as React.CSSProperties}>
        Complaints that <em className="text-verm">move</em>, with a person <em>in charge</em>.
      </h1>
      <p className="rise mt-8 max-w-xl text-[17px] leading-relaxed text-muted" style={{ "--d": "450ms" } as React.CSSProperties}>
        LokSetu listens in your language, finds similar past cases, applies the department&apos;s own rules, groups duplicate
        reports and warns supervisors before a deadline is missed.
      </p>

      <ol className="mt-20 border-t border-line">
        {PATHS.map((p, i) => (
          <li key={p.href} className="rise border-b border-line" style={{ "--d": `${700 + i * 220}ms` } as React.CSSProperties}>
            <Link href={p.href} className="group grid items-baseline gap-x-8 gap-y-2 py-8 sm:grid-cols-[4rem_1.2fr_1fr_2rem]">
              <span className="mono text-muted">{p.n}</span>
              <span className="display slow text-[clamp(1.6rem,3vw,2.6rem)] group-hover:translate-x-2">{p.title}</span>
              <span className="text-[14px] text-muted">{p.body}</span>
              <span className="slow justify-self-end text-muted group-hover:translate-x-2 group-hover:text-ink">
                <Arrow size={22} />
              </span>
            </Link>
          </li>
        ))}
      </ol>

      <dl className="mt-24 grid gap-x-10 gap-y-8 sm:grid-cols-2 lg:grid-cols-4">
        {PRINCIPLES.map(([t, d], i) => (
          <div key={t} className="rise border-t border-line-strong pt-4" style={{ "--d": `${1500 + i * 180}ms` } as React.CSSProperties}>
            <dt className="display text-[22px]">{t}</dt>
            <dd className="mt-2 text-[13px] text-muted">{d}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
