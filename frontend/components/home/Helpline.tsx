import Link from "next/link";
import { Phone } from "@/components/icons";
import { Tile } from "@/components/ui";

/** The helpline number is public information, set at build time. Hidden until one is configured. */
export const HELPLINE = process.env.NEXT_PUBLIC_HELPLINE_NUMBER;

/** For people without a smartphone or data: a plain phone call in their own language. */
export function Helpline({ compact = false }: { compact?: boolean }) {
  if (!HELPLINE) {
    if (compact) return null;
    return (
      <section className="card rise mt-10 flex flex-col gap-5 p-6 sm:flex-row sm:items-center sm:p-8" aria-label="Phone helpline">
        <Tile tone="ok">
          <Phone />
        </Tile>
        <div className="min-w-0 flex-1">
          <h2 className="display text-[24px]">No smartphone? Just call.</h2>
          <p className="mt-1.5 max-w-[60ch] text-[14px] text-muted">
            Villagers with any basic phone can dial LokSetu and speak to a voice assistant in Marathi, Hindi or English. Try the same phone line right here in your browser.
          </p>
        </div>
        <Link
          href="/phone-demo"
          className="slow rounded-full bg-brand-600 px-7 py-3.5 text-center text-[16px] font-bold text-white shadow-[0_14px_28px_-12px_rgba(36,71,201,0.85)] hover:bg-brand-700"
        >
          Try the phone line
        </Link>
      </section>
    );
  }
  const tel = HELPLINE.replace(/[^+\d]/g, "");
  if (compact) {
    return (
      <p className="flex items-start gap-2 rounded-xl bg-brand-50 px-4 py-3 text-[13px] text-brand-700">
        <Phone size={16} />
        <span>
          No smartphone? Call <a href={`tel:${tel}`} className="font-bold underline">{HELPLINE}</a> and speak in Marathi, Hindi or English.
        </span>
      </p>
    );
  }
  return (
    <section className="card rise mt-10 flex flex-col gap-5 p-6 sm:flex-row sm:items-center sm:p-8" aria-label="Phone helpline">
      <Tile tone="ok">
        <Phone />
      </Tile>
      <div className="min-w-0 flex-1">
        <h2 className="display text-[24px]">No smartphone? Just call.</h2>
        <p className="mt-1.5 max-w-[60ch] text-[14px] text-muted">
          Any phone works, with no internet. Press 1, 2 or 3 to pick Marathi, Hindi or English, then tell our voice assistant your problem. You get a complaint number and a secret code to check on it later.
        </p>
      </div>
      <a
        href={`tel:${tel}`}
        className="slow rounded-full bg-brand-600 px-7 py-3.5 text-center text-[18px] font-bold text-white shadow-[0_14px_28px_-12px_rgba(36,71,201,0.85)] hover:bg-brand-700"
      >
        {HELPLINE}
      </a>
    </section>
  );
}
