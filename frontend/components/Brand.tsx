import { Logo } from "@/components/icons";

/**
 * The LokSetu wordmark: "Lok" (the people) in ink, "Setu" (the bridge) in indigo, and the
 * Devanagari name beside it. On navy the two halves become paper and haldi.
 */
export function Wordmark({ size = 24, dark = false, devanagari = true }: { size?: number; dark?: boolean; devanagari?: boolean }) {
  return (
    <span className="display whitespace-nowrap leading-none" style={{ fontSize: size }}>
      <span className={dark ? "text-white" : "text-ink"}>Lok</span>
      <span className={dark ? "text-haldi" : "text-brand-600"}>Setu</span>
      {devanagari && (
        <span className={`ml-2 hidden sm:inline ${dark ? "text-white/50" : "text-muted"}`} style={{ fontSize: size * 0.7 }}>
          लोकसेतू
        </span>
      )}
    </span>
  );
}

/** The mark and wordmark together, for the top of sign-in cards and other front doors. */
export function Lockup({ size = 52, dark = false, tagline }: { size?: number; dark?: boolean; tagline?: string }) {
  return (
    <div className="flex items-center gap-3.5">
      <Logo size={size} onDark={dark} title="LokSetu" />
      <div>
        <Wordmark size={size * 0.52} dark={dark} />
        {tagline && <p className={`mt-1.5 text-[12.5px] font-medium ${dark ? "text-white/55" : "text-muted"}`}>{tagline}</p>}
      </div>
    </div>
  );
}
