"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Arrow } from "@/components/icons";
import { Lockup } from "@/components/Brand";
import { Button, ErrorNote, inputCls } from "@/components/ui";
import { OfficerDemoPanel, SupervisorDemoPanel, useDemoAccounts } from "@/components/DemoSignIn";
import { useAuth } from "@/lib/auth";

const COPY = {
  officer: {
    eyebrow: "Officer portal",
    title: "Your department's queue.",
    body: "For department officers. Cases are ordered by what matters most, with the AI's reasoning laid open.",
    home: "/officer",
    other: { href: "/supervisor/login", label: "Supervisor or administrator? Use the supervisor portal" },
  },
  supervisor: {
    eyebrow: "Supervisor portal",
    title: "The district at a glance.",
    body: "For district supervisors and administrators: deadline warnings, bottlenecks and every case across departments.",
    home: "/supervisor",
    other: { href: "/officer/login", label: "Department officer? Use the officer portal" },
  },
} as const;

/** Username-and-password sign-in for one staff portal. The server refuses roles that belong elsewhere. */
export function StaffLogin({ portal }: { portal: "officer" | "supervisor" }) {
  const c = COPY[portal];
  const { login, demoLogin, user, ready } = useAuth();
  const demo = useDemoAccounts();
  const demoList = demo ? (portal === "officer" ? demo.officers : demo.supervisors) : [];
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const next = () => {
    const n = new URLSearchParams(window.location.search).get("next");
    // Only return to a page inside this same portal.
    return n && n.startsWith(`/${portal}`) && !n.startsWith("//") ? n : c.home;
  };

  // Already signed in to this portal: go straight in.
  useEffect(() => {
    if (ready && user) router.replace(next());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, user]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
      router.replace(next());
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const enterDemo = async (username: string) => {
    await demoLogin(username);
    router.replace(next());
  };
  const hasDemo = demoList.length > 0;

  return (
    <div
      className={
        hasDemo
          ? "mx-auto grid max-w-[1040px] grid-cols-1 items-start gap-6 px-6 pb-10 pt-12 sm:px-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] lg:pt-16"
          : "mx-auto max-w-md px-6 pb-8 pt-16 sm:px-10"
      }
    >
      <div className="card rise p-8 sm:p-10">
        <Lockup size={52} tagline="Staff entrance · कर्मचारी प्रवेश" />
        <p className="label mt-6">{c.eyebrow}</p>
        <h1 className="display mt-1 text-[clamp(2rem,6vw,2.6rem)]">{c.title}</h1>
        <p className="mt-3 text-[14px] text-muted">{c.body}</p>

        <form onSubmit={submit} className="mt-8 space-y-6">
          <div>
            <label className="label block" htmlFor="username">
              Username
            </label>
            <input
              id="username"
              className={inputCls}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
            />
          </div>
          <div>
            <label className="label block" htmlFor="password">
              Password
            </label>
            <input
              id="password"
              type="password"
              className={inputCls}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
          </div>
          <ErrorNote message={error} />
          <Button type="submit" disabled={busy || !username.trim() || !password} className="w-full py-3.5 text-[14px]">
            {busy ? "Signing in…" : "Sign in"} <Arrow size={15} />
          </Button>
        </form>
        <div className="mt-6 space-y-2 text-[13px]">
          <Link href={c.other.href} className="block font-semibold text-brand-600 hover:underline">
            {c.other.label}
          </Link>
          <Link href="/citizen" className="block text-muted hover:text-ink">
            Citizen? File or track a complaint
          </Link>
        </div>
      </div>
      {hasDemo &&
        (portal === "officer" ? (
          <OfficerDemoPanel officers={demoList} onPick={enterDemo} />
        ) : (
          <SupervisorDemoPanel accounts={demoList} onPick={enterDemo} />
        ))}
    </div>
  );
}
