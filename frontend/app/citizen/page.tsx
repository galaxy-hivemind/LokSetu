"use client";

import { useState } from "react";
import { Chat } from "@/components/citizen/Chat";
import { Track } from "@/components/citizen/Track";
import { LANG_LABEL, T } from "@/lib/i18n";
import type { Lang } from "@/lib/types";

export default function CitizenPage() {
  const [lang, setLang] = useState<Lang>("en");
  const [tab, setTab] = useState<"new" | "track">("new");
  const [trackRef, setTrackRef] = useState<string | undefined>();
  const [trackCode, setTrackCode] = useState<string | undefined>();
  const t = T[lang];

  return (
    <div className="mx-auto max-w-3xl px-6 pb-4 pt-12 sm:px-10">
      <div className="rise flex flex-wrap items-end justify-between gap-x-8 gap-y-4 border-b border-line pb-4">
        <div role="tablist" aria-label="Citizen portal" className="flex gap-8 text-[14px]">
          {(
            [
              ["new", t.newComplaint],
              ["track", t.track],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              role="tab"
              aria-selected={tab === id}
              onClick={() => setTab(id)}
              className={`u-link pb-1.5 ${tab === id ? "text-ink" : "text-muted hover:text-ink"}`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="flex gap-5 text-[13px]" role="group" aria-label="Language">
          {(Object.keys(LANG_LABEL) as Lang[]).map((l) => (
            <button
              key={l}
              onClick={() => setLang(l)}
              aria-pressed={lang === l}
              className={`u-link pb-1 ${lang === l ? "text-ink" : "text-muted hover:text-ink"}`}
            >
              {LANG_LABEL[l]}
            </button>
          ))}
        </div>
      </div>

      <div className="pt-10" hidden={tab !== "new"}>
        <Chat
          lang={lang}
          onLangDetected={setLang}
          onTrack={(ref, code) => {
            setTrackRef(ref);
            setTrackCode(code);
            setTab("track");
          }}
        />
      </div>
      {tab === "track" && (
        <div className="pt-10">
          <Track key={trackRef ?? "blank"} lang={lang} initialRef={trackRef} initialCode={trackCode} />
        </div>
      )}
    </div>
  );
}
