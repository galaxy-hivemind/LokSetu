"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Chat } from "@/components/citizen/Chat";
import { MyComplaints } from "@/components/citizen/MyComplaints";
import { CitizenSignIn } from "@/components/citizen/SignIn";
import { Track } from "@/components/citizen/Track";
import { Globe } from "@/components/icons";
import { useAuth } from "@/lib/auth";
import { LANG_LABEL, T } from "@/lib/i18n";
import type { Lang } from "@/lib/types";

type Tab = "new" | "mine" | "track";

/**
 * The citizen portal. Signed in with Google: file a complaint, see "My complaints", or track one.
 * Not signed in: the sign-in screen, except on /track where anyone with a reference and access
 * code can follow a complaint.
 */
export function CitizenPortal({ initialTab = "new" }: { initialTab?: "new" | "track" }) {
  const { citizen, ready } = useAuth();
  const params = useSearchParams();
  const [lang, setLang] = useState<Lang>("en");
  // /track?ref=LS-2026-000001 opens tracking with the reference filled in.
  const [tab, setTab] = useState<Tab>(initialTab);
  const [trackRef, setTrackRef] = useState<string | undefined>(params.get("ref") ?? undefined);
  const [trackCode, setTrackCode] = useState<string | undefined>();
  const t = T[lang];

  if (!ready) return <p className="fade px-6 py-24 text-center text-[14px] text-muted">Checking your sign-in…</p>;
  if (!citizen && initialTab !== "track") return <CitizenSignIn />;

  return (
    <div className="mx-auto max-w-3xl px-6 pb-4 pt-8 sm:px-10 sm:pt-12">
      <div className="rise flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
        <div role="tablist" aria-label="Citizen portal" className="inline-flex gap-1 rounded-full bg-white p-1.5 text-[14px] font-semibold shadow-card">
          {(
            [
              ...(citizen ? ([["new", t.newComplaint], ["mine", t.myComplaints]] as const) : []),
              ["track", t.track],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              role="tab"
              aria-selected={tab === id}
              onClick={() => setTab(id)}
              className={`slow rounded-full px-5 py-2 ${tab === id ? "bg-brand-600 text-white shadow-[0_8px_18px_-8px_rgba(36,71,201,0.9)]" : "text-muted hover:text-ink"}`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1 rounded-full bg-white p-1.5 text-[13px] font-semibold shadow-card" role="group" aria-label="Language">
          <Globe size={16} />
          {(Object.keys(LANG_LABEL) as Lang[]).map((l) => (
            <button
              key={l}
              onClick={() => setLang(l)}
              aria-pressed={lang === l}
              className={`slow rounded-full px-3 py-1.5 ${lang === l ? "bg-brand-100 text-brand-700" : "text-muted hover:text-ink"}`}
            >
              {LANG_LABEL[l]}
            </button>
          ))}
        </div>
      </div>

      {!citizen && (
        <p className="rise mt-5 rounded-xl bg-brand-50 px-4 py-3 text-[13px] text-brand-700">
          Anyone can follow a complaint with its reference and access code.{" "}
          <Link href="/citizen" className="font-semibold underline">
            Sign in with Google
          </Link>{" "}
          to file a new one.
        </p>
      )}

      {citizen && tab === "mine" && (
        <div className="pt-8">
          <MyComplaints
            onOpen={(ref, code) => {
              setTrackRef(ref);
              setTrackCode(code);
              setTab("track");
            }}
          />
        </div>
      )}
      <div className="pt-8" hidden={tab !== "new" || !citizen}>
        {citizen && <Chat
          lang={lang}
          onLangDetected={setLang}
          onTrack={(ref, code) => {
            setTrackRef(ref);
            setTrackCode(code);
            setTab("track");
          }}
        />}
      </div>
      {tab === "track" && (
        <div className="pt-8">
          <Track key={trackRef ?? "blank"} lang={lang} initialRef={trackRef} initialCode={trackCode} />
        </div>
      )}
    </div>
  );
}
