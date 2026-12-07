"use client";

import Link from "next/link";
import { useState } from "react";
import { GoogleButton } from "@/components/GoogleButton";
import { Helpline } from "@/components/home/Helpline";
import { Shield } from "@/components/icons";
import { Lockup } from "@/components/Brand";
import { ErrorNote } from "@/components/ui";
import { CitizenDemoButton, useDemoAccounts } from "@/components/DemoSignIn";
import { useAuth } from "@/lib/auth";

/** The citizens' door: Google sign-in. Nothing here asks for a password. */
export function CitizenSignIn() {
  const { loginWithGoogle, demoCitizen } = useAuth();
  const demo = useDemoAccounts();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <div className="mx-auto max-w-md px-6 pb-8 pt-14 sm:px-10">
      <div className="card rise p-8 sm:p-10">
        <Lockup size={52} tagline="Nanded district grievance desk" />
        <p className="label mt-6">Citizen portal</p>
        <h1 className="display mt-1 text-[clamp(2rem,6vw,2.6rem)]">Sign in to file and follow your complaints.</h1>
        <p className="mt-3 text-[14px] text-muted">
          Use your Google account. LokSetu keeps your complaints together so you can follow every one in one place, in Marathi, Hindi or English.
        </p>

        <div className="mt-8 flex flex-col items-start gap-3">
          <GoogleButton
            onError={setError}
            onCredential={(cred) => {
              setBusy(true);
              setError(null);
              loginWithGoogle(cred)
                .catch((e: Error) => setError(e.message))
                .finally(() => setBusy(false));
            }}
          />
          {busy && <p className="text-[13px] text-muted">Signing you in…</p>}
          <ErrorNote message={error} />
        </div>

        {demo && (
          <div className="mt-6">
            <div className="flex items-center gap-3 text-muted">
              <span className="rule flex-1" />
              <span className="label">or try the demo</span>
              <span className="rule flex-1" />
            </div>
            <div className="mt-4">
              <CitizenDemoButton name={demo.citizen_name} onPick={demoCitizen} />
            </div>
          </div>
        )}

        <p className="mt-6 flex items-start gap-2 rounded-xl bg-brand-50 px-4 py-3 text-[12px] text-brand-700">
          <Shield size={16} />
          <span>We only read your name and email from Google. Your Google password never reaches LokSetu.</span>
        </p>
        <div className="mt-4">
          <Helpline compact />
        </div>
        <div className="mt-5 space-y-2 text-[13px]">
          <Link href="/track" className="block font-semibold text-brand-600 hover:underline">
            Just checking a complaint? Track it with your reference and access code
          </Link>
          <Link href="/officer/login" className="block text-muted hover:text-ink">
            Officer or supervisor? Use your own portal
          </Link>
        </div>
      </div>
    </div>
  );
}
