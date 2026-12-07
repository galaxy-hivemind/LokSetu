import Link from "next/link";
import { Arrow, Check, Phone } from "@/components/icons";

/** The helpline number is public information, set at build time. Hidden until one is configured. */
export const HELPLINE = process.env.NEXT_PUBLIC_HELPLINE_NUMBER;

const tel = (n: string) => n.replace(/[^+\d]/g, "");

/** A one-line reminder for pages where the full phone block would be too much (the sign-in page). */
export function Helpline({ compact = false }: { compact?: boolean }) {
  if (!compact) return <PhoneLine />;
  return (
    <p className="flex items-start gap-2 rounded-md border border-dashed border-brand-600/40 bg-paper px-4 py-3 text-[14px] text-ink/80">
      <Phone size={16} />
      {HELPLINE ? (
        <span>
          No smartphone? Call <a href={`tel:${tel(HELPLINE)}`} className="font-bold text-brand-600 underline">{HELPLINE}</a> and speak in Marathi, Hindi or English.
        </span>
      ) : (
        <span>
          No smartphone? The same service works over a plain phone call.{" "}
          <Link href="/phone-demo" className="font-semibold text-brand-600 underline">Try the phone line</Link>
        </span>
      )}
    </p>
  );
}

const KEYS: [string, string, string][] = [
  ["1", "मराठी", "Marathi"],
  ["2", "हिंदी", "Hindi"],
  ["3", "English", "English"],
];

/** A basic keypad phone, the kind most of the district still carries. Decorative. */
function FeaturePhone() {
  const pad = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"];
  return (
    <svg viewBox="0 0 220 400" className="h-full w-full" aria-hidden>
      <defs>
        <linearGradient id="fp-body" x1="0" x2="1">
          <stop offset="0" stopColor="#2b2724" />
          <stop offset="1" stopColor="#14110f" />
        </linearGradient>
      </defs>
      <rect x="14" y="8" width="192" height="384" rx="34" fill="url(#fp-body)" />
      <rect x="20" y="14" width="180" height="372" rx="29" fill="none" stroke="#fff" strokeOpacity="0.08" />
      <rect x="86" y="26" width="48" height="5" rx="2.5" fill="#000" opacity="0.6" />
      {/* screen */}
      <rect x="34" y="44" width="152" height="118" rx="8" fill="#c9d8a6" />
      <rect x="34" y="44" width="152" height="118" rx="8" fill="none" stroke="#000" strokeOpacity="0.35" />
      <text x="46" y="68" fontFamily="var(--font-plex-mono)" fontSize="10" fill="#2a3317">LOKSETU  00:42</text>
      <text x="46" y="98" fontFamily="var(--font-tiro)" fontSize="19" fill="#1b2210">लोकसेतू</text>
      <text x="46" y="122" fontFamily="var(--font-plex-mono)" fontSize="10.5" fill="#2a3317">1 मराठी  2 हिंदी</text>
      <text x="46" y="140" fontFamily="var(--font-plex-mono)" fontSize="10.5" fill="#2a3317">3 English</text>
      <rect x="46" y="148" width="40" height="3" fill="#2a3317" opacity="0.5" />
      {/* call keys */}
      <rect x="34" y="176" width="52" height="22" rx="11" fill="#2f6b45" />
      <rect x="134" y="176" width="52" height="22" rx="11" fill="#b8391f" />
      <rect x="94" y="174" width="32" height="26" rx="8" fill="#3a3531" />
      {pad.map((k, i) => {
        const x = 34 + (i % 3) * 52;
        const y = 212 + Math.floor(i / 3) * 40;
        const lit = k === "1";
        return (
          <g key={k}>
            <rect x={x} y={y} width="48" height="32" rx="9" fill={lit ? "#e0a21b" : "#3a3531"} />
            <text x={x + 24} y={y + 21} textAnchor="middle" fontFamily="var(--font-mukta)" fontWeight="600" fontSize="15" fill={lit ? "#1f1b16" : "#f4eee2"}>
              {k}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/** For people without a smartphone or data: a plain call in their own language. Its own block on the home page. */
export function PhoneLine() {
  return (
    <section
      id="phone-line"
      aria-labelledby="phone-line-title"
      className="relative mt-16 overflow-hidden rounded-2xl bg-navy text-canvas"
    >
      {/* ruled lines, like a register page, very faint */}
      <div aria-hidden className="pointer-events-none absolute inset-0 opacity-[0.07] [background-image:repeating-linear-gradient(0deg,#fff_0,#fff_1px,transparent_1px,transparent_34px)]" />
      <div className="relative grid gap-10 px-6 py-10 sm:px-12 sm:py-14 lg:grid-cols-[1.35fr_0.65fr] lg:items-center">
        <div>
          <p className="label !text-haldi">Phone line · फोन सेवा</p>
          <h2 id="phone-line-title" className="display mt-4 max-w-[18ch] text-[clamp(2.1rem,4.2vw,3.3rem)] text-white">
            No smartphone? Your voice still counts.
          </h2>
          <p className="display mt-3 text-[22px] text-canvas/70">स्मार्टफोन नसला तरी, तुमचा आवाज महत्त्वाचा आहे.</p>
          <p className="mt-5 max-w-[58ch] text-[17px] leading-relaxed text-canvas/80">
            Many people who care most about their village do not carry a smartphone, or never learned to read and type on one. They should not be left out. With any ordinary phone, even an old keypad one, call and simply <span className="text-white">speak</span> about the problem in Marathi, Hindi or English.
          </p>
          <p className="mt-3 max-w-[58ch] text-[17px] leading-relaxed text-canvas/80">
            The assistant listens, reads back what it understood, files the complaint and tells you a number to check on it. When the work is done, LokSetu calls you back.
          </p>

          <ul className="mt-6 flex max-w-[620px] flex-wrap gap-2 text-[13.5px]">
            {["No reading or typing", "No internet, no app", "Any keypad phone", "We call you back"].map((t) => (
              <li key={t} className="flex items-center gap-1.5 rounded-full border border-haldi/50 px-3 py-1 text-haldi">
                <Check size={14} />
                {t}
              </li>
            ))}
          </ul>

          <p className="label mt-8 !text-canvas/60">Press a key for your language</p>
          <ol className="mt-3 grid max-w-[560px] gap-3 sm:grid-cols-3">
            {KEYS.map(([k, deva, en]) => (
              <li key={k} className="flex items-center gap-3 rounded-md border border-white/15 px-3 py-2.5">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-md bg-haldi text-[17px] font-bold text-ink">{k}</span>
                <span className="leading-tight">
                  <span className="display block text-[17px] text-white">{deva}</span>
                  {deva !== en && <span className="block text-[12px] text-canvas/60">{en}</span>}
                </span>
              </li>
            ))}
          </ol>

          <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-4">
            {HELPLINE ? (
              <a
                href={`tel:${tel(HELPLINE)}`}
                className="slow inline-flex items-center gap-3 rounded-md bg-haldi px-6 py-3.5 text-ink shadow-[0_2px_0_#8a5f08] hover:bg-[#ebb02c]"
              >
                <Phone size={20} />
                <span className="mono !text-[20px] !font-semibold">{HELPLINE}</span>
              </a>
            ) : null}
            <Link
              href="/phone-demo"
              className={`slow inline-flex items-center gap-2 rounded-md px-6 py-3.5 text-[16px] font-semibold ${
                HELPLINE ? "border border-white/30 text-white hover:border-white" : "bg-haldi text-ink shadow-[0_2px_0_#8a5f08] hover:bg-[#ebb02c]"
              }`}
            >
              {HELPLINE ? "Or try it in your browser" : "Try the phone line in your browser"} <Arrow size={16} />
            </Link>
          </div>
          <p className="mt-4 text-[13px] text-canvas/55">Works on any phone, for anyone who can speak. The recording is deleted once it is transcribed; only the text is kept.</p>
        </div>

        <div className="mx-auto hidden h-[400px] w-[220px] rotate-[4deg] drop-shadow-[0_30px_40px_rgba(0,0,0,0.45)] lg:block">
          <FeaturePhone />
        </div>
      </div>
    </section>
  );
}
